"""Clean Toz TCP session handler: RSA/AES handshake + general frame loop."""
import os
import secrets
import socket
import struct
import threading
import time
import uuid
from typing import Any, Callable

from vd_server.errors import AmbiguousGameplayEvent, BusinessRejected, SessionPhaseError
from vd_server.goal_events import decode_known_goal_events
from vd_server.router import CleanWorldRouter, emit_rpc_capture
from vd_server.state import GameStateStore
from vd_server.wire import (
    ACCOUNT_LEVEL_QUERY,
    ACCOUNT_LEVEL_QUERY_RESULT,
    ACCOUNT_OPTION_SET,
    ACCOUNT_OPTION_SET_RESULT,
    CAP,
    CLIENT_STATE_RESULT,
    CLIENT_STATE_UPDATE,
    CONTROL_KEY_SET,
    CONTROL_KEY_SET_RESULT,
    DIFFICULTY_CHANGE,
    DIFFICULTY_CHANGE_RESULT,
    FELLOW_CHANGE,
    FELLOW_CHANGE_RESULT,
    FELLOW_CLEAR,
    FELLOW_CLEAR_RESULT,
    GAME_CIPHER_IDS,
    GENERAL_HEADER,
    GOAL_EVENT_ACK,
    GOAL_EVENT_UPDATE,
    INFO_AUTHENTICATE,
    INFO_AUTHENTICATE_COMPLETE,
    ITEM_QUERY,
    ITEM_QUERY_RESULT,
    MAGIC,
    MATCH_MMO,
    MATCH_MMO_RESULT,
    MONSTER_KILLED,
    MONSTER_KILLED_RESULT,
    NAME_CANCEL,
    NAME_CANCEL_RESULT,
    NAME_RESERVE,
    NAME_RESERVE_RESULT,
    NGS_TO_SERVER_MESSAGE,
    QUICK_SLOT_UPDATE,
    QUICK_SLOT_UPDATE_RESULT,
    RED_DOT_OFF,
    RED_DOT_OFF_RESULT,
    ROLE_QUERY,
    ROLE_QUERY_RESULT,
    STORY_AUTO_PROGRESS_CHANGE,
    STORY_AUTO_PROGRESS_CHANGE_RESULT,
    USER_SLOT_CREATE,
    USER_SLOT_CREATE_RESULT,
    USER_SLOT_DELETE,
    USER_SLOT_DELETE_RESULT,
    FrameDecoder,
    PerMessageCipher,
    RsaSession,
    client_state_metadata,
    decode_bool_request,
    decode_empty_request,
    decode_initial_hello_data,
    decode_ngs_to_server_message,
    decode_account_option_set,
    decode_payload,
    decode_quick_slot_update,
    decode_string_request,
    decode_u32_request,
    decode_u32_u32_request,
    decode_u64_request,
    derive_key_iv,
    encode_auth_complete,
    encode_client_state_result,
    encode_create_result,
    encode_fellow_change_result,
    encode_hello,
    encode_match_mmo_result,
    encode_name_reservation_result,
    encode_query_result,
    encode_quick_slot_update_result,
    encode_u32_bool_result,
    encode_u32_result,
    encode_u32_u32_result,
    encode_u32_u64_result,
    encode_welcome_engine_data,
    guarded_gameplay_metadata,
    initial_auth_metadata,
    inspect_name_reservation,
    parse_item_query,
    wrap_general,
)


def _recv_exact(
    conn: socket.socket,
    size: int,
    stop_event: threading.Event,
    *,
    timeout: float | None = None,
    partial_timeout: float | None = None,
) -> bytes:
    out = bytearray()
    deadline = (time.monotonic() + timeout) if timeout is not None else None
    while len(out) < size:
        if stop_event.is_set():
            raise ConnectionAbortedError("Server stopping")
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError("Socket read timed out")
        try:
            part = conn.recv(size - len(out))
        except socket.timeout:
            continue
        if not part:
            raise EOFError("Peer closed")
        out.extend(part)
        if deadline is None and partial_timeout is not None and len(out) < size:
            deadline = time.monotonic() + partial_timeout
    return bytes(out)


def _recv_hello(conn: socket.socket, stop_event: threading.Event, *, timeout: float = 15.0):
    deadline = time.monotonic() + timeout
    first = _recv_exact(conn, 8, stop_event, timeout=timeout)
    if first[:4] != MAGIC:
        raise ValueError("Unexpected greeting magic")
    size = int.from_bytes(first[4:], "little")
    if not 16 <= size <= CAP:
        raise ValueError("Greeting size outside bounds")
    rem = max(0.5, deadline - time.monotonic())
    wire = first + _recv_exact(conn, size - 8, stop_event, timeout=rem)
    decoder = FrameDecoder("hello", max_frame_bytes=CAP)
    frames = decoder.feed(wire)
    decoder.finish()
    if len(frames) != 1:
        raise ValueError("Expected single greeting frame")
    return frames[0]


def serve_connection(
    conn: socket.socket,
    *,
    store: GameStateStore,
    router: CleanWorldRouter,
    query_profile: dict[str, str],
    emit: Callable[..., None],
    stop_event: threading.Event,
) -> None:
    """Run one complete Toz encrypted session until client EOF or error."""
    conn.settimeout(0.25)

    # 1. Initial Hello -> Welcome(RSA) -> RSA Reply -> Welcome(empty)
    first = _recv_hello(conn, stop_event)
    model = decode_initial_hello_data(
        first.engine_data, max_total_bytes=CAP, max_field_bytes=CAP
    )
    if first.user_data or model.nested_string != b"AES" or not 32 <= len(model.nested_blob) <= 128:
        raise ValueError("Unsupported initial Hello payload")

    rsa = RsaSession(key_size_bits=2048)
    e_wire, n_wire = rsa.public_wire_fields()
    server_nonce = secrets.token_bytes(32)
    engine = encode_welcome_engine_data(
        code_u32=0,
        additional_data=b"",
        negotiation_blobs=(server_nonce, e_wire, n_wire),
        client_negotiation_mode=1,
        max_blob_bytes=4096,
        max_total_bytes=8192,
    )
    conn.sendall(encode_hello(engine, b"", max_frame_bytes=CAP))

    reply = _recv_hello(conn, stop_event)
    data = reply.engine_data
    if reply.user_data or len(data) < 5 or data[0] != 0 or int.from_bytes(data[1:5], "little") != len(data) - 5:
        raise ValueError("Invalid RSA-response Hello")
    secret = rsa.decrypt_chunks(data[5:], max_plaintext_bytes=128)
    if not 32 <= len(secret) <= 128:
        raise ValueError("Client secret outside bounds")
    key, iv = derive_key_iv(secret, model.nested_blob, server_nonce)
    cipher = PerMessageCipher(key, iv, max_plaintext_bytes=CAP)
    conn.sendall(encode_hello(b"", b"", max_frame_bytes=CAP))

    ctx: dict[str, Any] = {
        "uid": None,
        "session": uuid.uuid4().hex,
        "sid": None,
        "level_id": None,
    }

    def update_settings(**changes: Any) -> bool:
        target_sid = ctx["sid"]
        if target_sid is None:
            owned = store.query_owned_character(ctx["uid"])
            target_sid = owned["sid"] if owned is not None else None
        return target_sid is not None and store.update_slot_settings(target_sid, uid=ctx["uid"], **changes)

    # 2. General frame dispatch loop
    try:
        while not stop_event.is_set():
            try:
                header = _recv_exact(
                    conn,
                    GENERAL_HEADER.size,
                    stop_event,
                    timeout=30.0 if ctx["uid"] is None else None,
                    partial_timeout=15.0,
                )
            except EOFError:
                break
            magic, size, _opaque, flags, original_size, type_id, _aux = GENERAL_HEADER.unpack(header)
            if magic != MAGIC or size > CAP or original_size > CAP:
                raise ValueError("General header outside bounds")
            payload = _recv_exact(conn, size, stop_event, timeout=15.0)
            plain, _encrypted = decode_payload(
                payload,
                outer_id=type_id,
                original_size=original_size,
                flags=flags,
                cipher=cipher,
                selected_ids=GAME_CIPHER_IDS,
                max_bytes=CAP,
            )

            try:
                routed = router.consume(conn, type_id=type_id, body=plain, ctx=ctx)
            except (BusinessRejected, SessionPhaseError, AmbiguousGameplayEvent) as exc:
                emit("recoverable_request_rejected", message_type_id=hex(type_id), reason=exc.reason, details=exc.details)
                continue
            if routed is not None:
                continue

            if type_id in (
                DIFFICULTY_CHANGE, STORY_AUTO_PROGRESS_CHANGE, CONTROL_KEY_SET, ACCOUNT_OPTION_SET,
                USER_SLOT_CREATE, USER_SLOT_DELETE, FELLOW_CHANGE, FELLOW_CLEAR,
            ) and ctx["uid"] is not None and os.environ.get("VD_CAPTURE_RPC") == "1":
                emit_rpc_capture(emit, type_id, ctx["sid"], plain)

            if type_id == INFO_AUTHENTICATE:
                initial_auth_metadata(plain, max_bytes=CAP)
                incoming_uid = struct.unpack_from("<Q", plain, 10)[0]
                if ctx["uid"] is not None and ctx["uid"] != incoming_uid:
                    raise ValueError("Authenticated UID cannot change on one socket")
                ctx["uid"] = incoming_uid
                session_key = secrets.token_hex(24).encode("ascii")
                resp = encode_auth_complete(
                    success=True,
                    session_key=session_key,
                    session_initialize_info=None,
                    failure_reason=0,
                    failure_reason_data=None,
                )
                conn.sendall(wrap_general(INFO_AUTHENTICATE_COMPLETE, resp))
                emit("auth_sent", body_bytes=len(resp))
            elif type_id == ROLE_QUERY:
                if ctx["uid"] is None:
                    raise ValueError("Role query requires auth")
                owned = store.query_owned_character(ctx["uid"])
                resp = encode_query_result(
                    None if owned is None else owned["slot"],
                    version=query_profile["version"],
                    region=query_profile["region"],
                )
                conn.sendall(wrap_general(ROLE_QUERY_RESULT, resp))
                emit("query_sent", body_bytes=len(resp))
            elif type_id == ITEM_QUERY:
                if ctx["uid"] is None:
                    raise ValueError("Item query requires auth")
                sid = parse_item_query(plain)
                inv = store.query_owned_inventory(
                    ctx["uid"], sid, item_catalog=router.item_catalog
                )
                conn.sendall(wrap_general(ITEM_QUERY_RESULT, inv["response"]))
                emit("item_query_sent", sid=sid, body_bytes=len(inv["response"]))
            elif type_id == CLIENT_STATE_UPDATE:
                client_state_metadata(plain, max_bytes=CAP)
                resp = encode_client_state_result(plain, result=0, max_bytes=CAP)
                conn.sendall(wrap_general(CLIENT_STATE_RESULT, resp))
            elif type_id == NAME_RESERVE:
                inspect_name_reservation(plain, max_bytes=CAP)
                name = plain[10:].decode("utf-8", errors="strict")
                res_code = 0 if 2 <= len(name) <= 10 and name.isalnum() else 1
                resp = encode_name_reservation_result(plain, result=res_code, max_bytes=CAP)
                conn.sendall(wrap_general(NAME_RESERVE_RESULT, resp))
            elif type_id == NAME_CANCEL:
                decode_empty_request(plain, NAME_CANCEL)
                resp = encode_u32_result(NAME_CANCEL_RESULT, 0)
                conn.sendall(wrap_general(NAME_CANCEL_RESULT, resp))
            elif type_id == USER_SLOT_CREATE:
                if ctx["uid"] is None:
                    raise ValueError("Character create requires auth")
                created = store.create_character(ctx["uid"], ctx["session"], plain)
                resp = encode_create_result(created["slot"])
                conn.sendall(wrap_general(USER_SLOT_CREATE_RESULT, resp))
                emit(
                    "character_created",
                    sid=created["sid"],
                    character_type=created["character_type"],
                    body_bytes=len(resp),
                )
            elif type_id == USER_SLOT_DELETE:
                if ctx["uid"] is None:
                    raise ValueError("Character delete requires auth")
                del_sid = decode_u64_request(plain, USER_SLOT_DELETE)
                ok = store.delete_character(ctx["uid"], del_sid)
                if ok:
                    router.release(conn)
                    ctx["sid"] = None
                    ctx["level_id"] = None
                resp = encode_u32_u64_result(USER_SLOT_DELETE_RESULT, 0 if ok else 1, del_sid)
                conn.sendall(wrap_general(USER_SLOT_DELETE_RESULT, resp))
                emit("character_deleted", sid=del_sid, ok=ok, body_bytes=len(resp))
            elif type_id == NGS_TO_SERVER_MESSAGE:
                decode_ngs_to_server_message(plain)
            elif type_id in (MONSTER_KILLED, GOAL_EVENT_UPDATE):
                if ctx["uid"] is None:
                    raise ValueError("Gameplay intake requires auth")
                guarded_gameplay_metadata(type_id, plain)
                if type_id == GOAL_EVENT_UPDATE:
                    if conn not in router.connections:
                        emit("pre_entry_goal_event_ignored", body_bytes=len(plain))
                        if os.environ.get("VD_CAPTURE_RPC") == "1":
                            emit_rpc_capture(emit, type_id, ctx["sid"], plain)
                        conn.sendall(wrap_general(GOAL_EVENT_ACK, encode_u32_result(GOAL_EVENT_ACK, 0)))
                        continue
                    state = router._require_state(conn, ctx)
                    try:
                        facts = decode_known_goal_events(plain, selector=1)
                    except ValueError as exc:
                        state.pending_kill_reports = 0
                        state.awaiting_interaction_name = False
                        emit("goal_schema_unsupported", message_type_id=hex(type_id), body_bytes=len(plain),
                             level_id=state.level_id, error_type=type(exc).__name__, outcome="rejected_before_intake")
                        conn.sendall(wrap_general(GOAL_EVENT_ACK, encode_u32_result(GOAL_EVENT_ACK, 1)))
                        continue
                jid = store.append_gameplay_intake(
                    uid=ctx["uid"],
                    session=ctx["session"],
                    outer_id=type_id,
                    body=plain,
                )
                if type_id == MONSTER_KILLED:
                    ack = router.handle_monster_killed(conn, jid=jid, body=plain, ctx=ctx)
                    conn.sendall(wrap_general(MONSTER_KILLED_RESULT, ack))
                else:
                    try:
                        router.handle_goal_events(conn, jid=jid, facts=facts, state=state)
                    except (AmbiguousGameplayEvent, BusinessRejected) as exc:
                        emit("recoverable_request_rejected", message_type_id=hex(type_id), jid=jid, reason=exc.reason)
                        conn.sendall(wrap_general(GOAL_EVENT_ACK, encode_u32_result(GOAL_EVENT_ACK, 1)))
            elif type_id in (
                RED_DOT_OFF,
                STORY_AUTO_PROGRESS_CHANGE,
                DIFFICULTY_CHANGE,
                CONTROL_KEY_SET,
                QUICK_SLOT_UPDATE,
                ACCOUNT_OPTION_SET,
                ACCOUNT_LEVEL_QUERY,
                MATCH_MMO,
                FELLOW_CHANGE,
                FELLOW_CLEAR,
            ):
                if ctx["uid"] is None:
                    raise ValueError("Authenticated session required")
                if type_id == RED_DOT_OFF:
                    ctype = decode_u32_request(plain, RED_DOT_OFF)
                    out_id, resp = RED_DOT_OFF_RESULT, encode_u32_u32_result(RED_DOT_OFF_RESULT, 0, ctype)
                elif type_id == STORY_AUTO_PROGRESS_CHANGE:
                    is_on = decode_bool_request(plain, STORY_AUTO_PROGRESS_CHANGE)
                    ok = update_settings(story_auto_progress=is_on)
                    out_id, resp = (
                        STORY_AUTO_PROGRESS_CHANGE_RESULT,
                        encode_u32_bool_result(STORY_AUTO_PROGRESS_CHANGE_RESULT, 0 if ok else 1, is_on),
                    )
                elif type_id == DIFFICULTY_CHANGE:
                    diff = decode_u32_request(plain, DIFFICULTY_CHANGE)
                    ok = update_settings(difficulty=diff)
                    out_id, resp = DIFFICULTY_CHANGE_RESULT, encode_u32_u32_result(DIFFICULTY_CHANGE_RESULT, 0 if ok else 1, diff)
                elif type_id == CONTROL_KEY_SET:
                    key_json = decode_string_request(plain, CONTROL_KEY_SET)
                    ok = update_settings(control_key_json=key_json)
                    out_id, resp = CONTROL_KEY_SET_RESULT, encode_u32_result(CONTROL_KEY_SET_RESULT, 0 if ok else 1)
                elif type_id == QUICK_SLOT_UPDATE:
                    if ctx["sid"] is None:
                        raise ValueError("QuickSlot update requires active Entry")
                    state = router._require_state(conn, ctx)
                    try:
                        delta = decode_quick_slot_update(plain)
                    except ValueError:
                        delta = None
                    try:
                        if delta is None or state.delivery_uncertain:
                            raise BusinessRejected("Invalid quick slot request")
                        merged = store.update_quick_slots(state.sid, delta)
                        result = 0
                    except BusinessRejected:
                        merged = store.get_quick_slots(state.sid)
                        result = 1
                    out_id = QUICK_SLOT_UPDATE_RESULT
                    resp = encode_quick_slot_update_result(result=result, slots=merged)
                elif type_id == ACCOUNT_OPTION_SET:
                    tail, opts = decode_account_option_set(plain, ACCOUNT_OPTION_SET)
                    ok = update_settings(account_options=opts)
                    out_id = ACCOUNT_OPTION_SET_RESULT
                    resp = b"\0" + struct.pack("<II", out_id, 0 if ok else 1) + tail
                elif type_id == ACCOUNT_LEVEL_QUERY:
                    decode_empty_request(plain, ACCOUNT_LEVEL_QUERY)
                    out_id = ACCOUNT_LEVEL_QUERY_RESULT
                    # The client also queries account level on the role screen.
                    owned = store.query_owned_character(ctx["uid"])
                    if ctx["sid"] is not None and (owned is None or owned["sid"] != ctx["sid"]):
                        raise ValueError("Account level Slot mismatch")
                    acct_lvl = store.get_account_level(owned["sid"]) if owned else 1
                    resp = encode_u32_u32_result(ACCOUNT_LEVEL_QUERY_RESULT, 0, acct_lvl)
                elif type_id == MATCH_MMO:
                    town_id = decode_u32_request(plain, MATCH_MMO)
                    out_id = MATCH_MMO_RESULT
                    resp = encode_match_mmo_result(result=1, town_data_id=town_id)
                elif type_id == FELLOW_CHANGE:
                    main_t, comp_t = decode_u32_u32_request(plain, FELLOW_CHANGE)
                    if ctx["sid"] is None:
                        out_id = FELLOW_CHANGE_RESULT
                        resp = encode_fellow_change_result(main_type=main_t, companion_type=comp_t, result=1)
                        emit("fellow_change", ok=False, reason="no_sid", main_type=main_t, companion_type=comp_t)
                    else:
                        state = router._require_state(conn, ctx)
                        ok = (state.phase == "level_sent" and not state.delivery_uncertain
                              and store.set_main_and_fellow(state.sid, main_t, comp_t))
                        out_id = FELLOW_CHANGE_RESULT
                        resp = encode_fellow_change_result(main_type=main_t, companion_type=comp_t, result=0 if ok else 1)
                        emit("fellow_change", ok=ok, sid=ctx["sid"], main_type=main_t, companion_type=comp_t)
                else:
                    decode_empty_request(plain, FELLOW_CLEAR)
                    if ctx["sid"] is None:
                        out_id, resp = FELLOW_CLEAR_RESULT, encode_u32_result(FELLOW_CLEAR_RESULT, 1)
                        emit("fellow_clear", ok=False, reason="no_sid")
                    else:
                        state = router._require_state(conn, ctx)
                        ok = (state.phase == "level_sent" and not state.delivery_uncertain
                              and store.set_fellow_companion(state.sid, None))
                        out_id, resp = FELLOW_CLEAR_RESULT, encode_u32_result(FELLOW_CLEAR_RESULT, 0 if ok else 1)
                        emit("fellow_clear", ok=ok, sid=ctx["sid"])
                conn.sendall(wrap_general(out_id, resp))
            else:
                emit(
                    "unhandled_frame",
                    message_type_id=hex(type_id),
                    body_bytes=len(plain),
                    level_id=ctx.get("level_id"),
                    outcome="unhandled_no_reply",
                )
    finally:
        router.release(conn)
