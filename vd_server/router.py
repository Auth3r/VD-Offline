"""Clean, bloat-free world and story router."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import socket
from typing import Any, Callable

from vd_server.goal_events import UnsupportedSchema, decode_known_goal_events
from vd_server.rules import PHASE_CLEAR_CONTENT_UNLOCKS, StoryRules, match_cause
from vd_server.state import GameStateStore
from vd_server.wire import (
    ABILITY_SLOT_OPEN,
    ABILITY_SLOT_OPEN_RESULT,
    BATTLE_ITEM_USE_SYNC,
    BATTLE_PASS_RECEIVE_ALL_REWARDS,
    BATTLE_PASS_RECEIVE_ALL_REWARDS_RESULT,
    BATTLE_PASS_RECEIVE_REWARD,
    BATTLE_PASS_RECEIVE_REWARD_RESULT,
    BATTLE_PASS_SEASON_INFO_QUERY,
    BATTLE_PASS_SEASON_INFO_QUERY_RESULT,
    BOSS_BATTLE_START,
    BOSS_BATTLE_START_RESULT,
    BOSS_RETRY_ENTER,
    BOSS_RETRY_ENTER_RESULT,
    BOSS_RETRY_LEAVE,
    BOSS_RETRY_LEAVE_RESULT,
    BOSS_RETRY_USE,
    BOSS_RETRY_USE_RESULT,
    CAMP_ACTIVATE,
    CAMP_ACTIVATE_RESULT,
    CAMP_ENTER,
    CAMP_ENTER_RESULT,
    CAMP_LEAVE,
    CAMP_LEAVE_RESULT,
    CAMP_LOCATIONS,
    CAMP_REST,
    CAMP_REST_RESULT,
    CHARACTER_BODY_SHAPE_CHANGE,
    CHARACTER_BODY_SHAPE_CHANGE_RESULT,
    CHARACTER_BODY_SHAPE_SLOT_ADD,
    CHARACTER_BODY_SHAPE_SLOT_ADD_RESULT,
    CHARACTER_BODY_SHAPE_SLOT_UPDATE,
    CHARACTER_BODY_SHAPE_SLOT_UPDATE_RESULT,
    CONTENTS_UNLOCKED_NOTICE,
    DEFAULT_SPAWNS,
    ENTITY_INTERACT,
    ENTITY_INTERACT_RESULT,
    ENTER,
    ENTER_RESULT,
    GESTURE_PRESET_UPDATE,
    GESTURE_PRESET_UPDATE_RESULT,
    GESTURE_USE,
    GESTURE_USE_RESULT,
    GOAL_PROGRESS_NOTICE,
    INSCRIPTION_ENHANCE,
    INSCRIPTION_ENHANCE_RESULT,
    INSCRIPTION_QUERY,
    INSCRIPTION_QUERY_RESULT,
    ITEM_ABILITY_POINT,
    ITEM_DELETE,
    ITEM_DELETE_RESULT,
    ITEM_MOVE,
    ITEM_MOVE_RESULT,
    ITEM_UPDATE,
    ITEM_USE,
    ITEM_USE_RESULT,
    LEVEL_ENTER,
    LEVEL_ENTER_RESULT,
    MAP_REQUEST,
    MAP_RESULT,
    MISSION_GAME_START,
    MISSION_LEAVE,
    MISSION_LEAVE_RESULT,
    MISSION_MATCHING_CANCEL,
    MISSION_MATCHING_CANCEL_RESULT,
    MISSION_MATCHING_START,
    MISSION_MATCHING_START_RESULT,
    MISSION_MATCHING_SYNC,
    NPC_GREETING,
    NPC_GREETING_RESULT,
    OUTFIT_COLOR_SLOT_ADD_SYNC,
    OUTFIT_COLOR_SLOT_BUY,
    OUTFIT_COLOR_SLOT_BUY_RESULT,
    OUTFIT_DYE,
    OUTFIT_DYE_RESULT,
    OUTFIT_OPTION_UPDATE,
    OUTFIT_OPTION_UPDATE_RESULT,
    OUTFIT_SHOP_BUY,
    OUTFIT_SHOP_BUY_RESULT,
    OUTFIT_UPDATE,
    OUTFIT_UPDATE_RESULT,
    PERK_SYNC,
    PLAYER_DEAD,
    PLAYER_DEAD_RESULT,
    POSITION_RESULT,
    POSITION_UPDATE,
    QUICK_SLOT_UPDATE_RESULT,
    SET_TRIGGER,
    SET_TRIGGER_RESULT,
    SKILL_SYNC,
    STAT_QUERY,
    STAT_QUERY_RESULT,
    STORAGE_INVENTORY,
    STORY_LINE_COMPLETE,
    STORY_LINE_OPEN,
    STORY_PHASE_CHANGE,
    USER_SLOT_EXIT,
    USER_SLOT_EXIT_RESULT,
    WEAPON_CRAFTING_CRAFT,
    WEAPON_CRAFTING_CRAFT_RESULT,
    WEAPON_CRAFTING_QUERY,
    WEAPON_CRAFTING_QUERY_RESULT,
    WEAPON_CRAFTING_RED_DOT_OFF,
    WEAPON_CRAFTING_RED_DOT_OFF_RESULT,
    WEAPON_CRAFTING_UPGRADE,
    WEAPON_CRAFTING_UPGRADE_RESULT,
    build_entry_bytes,
    decode_ability_slot_open,
    decode_campsite_activate,
    decode_character_body_shape_change,
    decode_character_body_shape_slot_add,
    decode_character_body_shape_slot_update,
    decode_empty_request,
    decode_entity_interact,
    decode_gesture_preset_update,
    decode_gesture_use,
    decode_item_delete,
    decode_item_move,
    decode_item_use,
    decode_map_request,
    decode_mission_matching_start,
    decode_outfit_color_slot_buy,
    decode_outfit_dye,
    decode_outfit_option_update,
    decode_outfit_shop_buy,
    decode_outfit_update,
    decode_player_dead,
    decode_set_trigger,
    decode_u32_request,
    decode_u64_request,
    decode_weapon_crafting_craft,
    decode_weapon_crafting_red_dot_off,
    decode_weapon_crafting_upgrade,
    encode_ability_slot_open_result,
    encode_battle_item_use_sync,
    encode_battle_pass_pack,
    encode_battle_pass_receive_all_rewards_result,
    encode_battle_pass_receive_reward_result,
    encode_battle_pass_season_info_query_result,
    encode_boss_retry_enter_result,
    encode_campsite_activate_result,
    encode_campsite_rest_result,
    encode_character_body_shape_change_result,
    encode_character_body_shape_slot_add_result,
    encode_character_body_shape_slot_update_result,
    encode_complete_guides,
    encode_contents_unlocked_body,
    encode_entity_interact_result,
    encode_fellow_info,
    encode_gesture_preset_update_result,
    encode_gesture_presets_array,
    encode_goal_notice_body,
    encode_inscription_enhance_result,
    encode_inscription_query_result,
    encode_item_delete_result,
    encode_item_move_result,
    encode_item_update,
    encode_item_use_result,
    encode_map_result,
    encode_mission_game_start,
    encode_mission_matching_sync,
    encode_monster_killed_result,
    encode_non_town_level_reply,
    encode_outfit_color_slot_add_sync,
    encode_outfit_color_slot_buy_result,
    encode_outfit_dye_result,
    encode_outfit_option_update_result,
    encode_outfit_shop_buy_result,
    encode_outfit_shop_info_pack,
    encode_outfit_update_result,
    encode_perk_pack,
    encode_perk_sync,
    encode_phase_notice_body,
    encode_playable_character_type_info,
    encode_player_dead_result,
    encode_position_result,
    encode_quick_slot_update_result,
    encode_quick_slots_map,
    encode_set_trigger_result,
    encode_skill_sync,
    encode_stat_pack,
    encode_stat_query_result,
    encode_terminal_complete_body,
    encode_terminal_open_body,
    encode_town_level_reply,
    encode_u32_result,
    encode_u32_u32_result,
    encode_u32_u64_result,
    encode_utility_stat_pack,
    encode_weapon_crafting_craft_result,
    encode_weapon_crafting_pack,
    encode_weapon_crafting_query_result,
    encode_weapon_crafting_red_dot_off_result,
    encode_weapon_crafting_upgrade_result,
    map_point_target_level,
    parse_enter,
    parse_level_enter,
    parse_position_update,
    wrap_general,
)

_U32_NETID_RPCS = {
    CAMP_ENTER: (CAMP_ENTER_RESULT, "campsite_entered"),
    BOSS_BATTLE_START: (BOSS_BATTLE_START_RESULT, "boss_battle_started"),
    BOSS_RETRY_LEAVE: (BOSS_RETRY_LEAVE_RESULT, "boss_retry_left"),
    BOSS_RETRY_USE: (BOSS_RETRY_USE_RESULT, "boss_retry_used"),
}

WORLD_OUTER_IDS = frozenset(
    (
        ENTER,
        LEVEL_ENTER,
        POSITION_UPDATE,
        MAP_REQUEST,
        CAMP_ACTIVATE,
        CAMP_ENTER,
        CAMP_REST,
        CAMP_LEAVE,
        BOSS_BATTLE_START,
        BOSS_RETRY_ENTER,
        BOSS_RETRY_LEAVE,
        BOSS_RETRY_USE,
        PLAYER_DEAD,
        ENTITY_INTERACT,
        SET_TRIGGER,
        NPC_GREETING,
        ITEM_USE,
        ITEM_MOVE,
        ITEM_DELETE,
        ABILITY_SLOT_OPEN,
        GESTURE_USE,
        USER_SLOT_EXIT,
        STAT_QUERY,
        WEAPON_CRAFTING_QUERY,
        WEAPON_CRAFTING_CRAFT,
        WEAPON_CRAFTING_UPGRADE,
        WEAPON_CRAFTING_RED_DOT_OFF,
        OUTFIT_UPDATE,
        OUTFIT_OPTION_UPDATE,
        OUTFIT_DYE,
        OUTFIT_COLOR_SLOT_BUY,
        OUTFIT_SHOP_BUY,
        GESTURE_PRESET_UPDATE,
        CHARACTER_BODY_SHAPE_CHANGE,
        CHARACTER_BODY_SHAPE_SLOT_ADD,
        CHARACTER_BODY_SHAPE_SLOT_UPDATE,
        INSCRIPTION_QUERY,
        INSCRIPTION_ENHANCE,
        BATTLE_PASS_SEASON_INFO_QUERY,
        BATTLE_PASS_RECEIVE_REWARD,
        BATTLE_PASS_RECEIVE_ALL_REWARDS,
        MISSION_MATCHING_START,
        MISSION_MATCHING_CANCEL,
        MISSION_LEAVE,
    )
)

ITEM_ACCOUNT_EXP = 50101001

MONSTER_LOOT_ROTATION: tuple[tuple[tuple[int, int], ...], ...] = (
    # Official DT_RewardData 40001000/41001000/42001000 (normal) & 50001000/51001000 (elite)
    ((30101001, 10), (ITEM_ACCOUNT_EXP, 83), (40202008, 1)),
    ((30101001, 11), (ITEM_ACCOUNT_EXP, 83), (20101003, 1)),
    ((30101001, 45), (ITEM_ACCOUNT_EXP, 166), (40202002, 1)),
    ((30101001, 52), (ITEM_ACCOUNT_EXP, 166), (40202008, 1), (ITEM_ABILITY_POINT, 1)),
)

RUINS_LOOT_ROTATION: tuple[tuple[tuple[int, int], ...], ...] = (
    # Official DT_RewardData 205001000/305020000 chests (removed test potion 20101002)
    ((40202008, 2), (30301001, 2), (ITEM_ABILITY_POINT, 1)),
    ((40202002, 2), (20101003, 1), (30301001, 1)),
    ((40202008, 2), (40202009, 1), (ITEM_ABILITY_POINT, 1)),
    ((40202002, 1), (40202008, 1), (30301001, 2)),
)


@dataclass
class ConnState:
    uid: int
    sid: int
    session: str
    phase: str = "init"  # init -> entry_sent -> level_sent <-> return_map_sent
    level_id: int | None = None
    epoch: int = 0
    arrived_level: int | None = None
    pending_return_marker: str | None = None
    pending_level_target: int | None = None
    pending_intra_marker: str | None = None
    active_campsite_network_id: int | None = None
    last_campsite_name: str | None = None
    loot_interact_seq: int = 0
    monster_kill_seq: int = 0
    delivery_uncertain: bool = False


class CleanWorldRouter:
    """Handles Entry, Level, Position, Map, Campsite, and Story 110102 progression."""

    def __init__(
        self,
        store: GameStateStore,
        rules: StoryRules,
        *,
        expected_uid: int | None = None,
        emit: Callable[..., None] | None = None,
    ):
        self.store = store
        self.rules = rules
        self.expected_uid = expected_uid
        self.emit = emit or (lambda *a, **kw: None)
        self.connections: dict[socket.socket, ConnState] = {}
        catalog_path = Path(__file__).resolve().parent / "data" / "item_catalog.json"
        with catalog_path.open("r", encoding="utf-8") as fh:
            self.item_catalog: dict[str, dict[str, Any]] = json.load(fh)
        ability_path = Path(__file__).resolve().parent / "data" / "ability_catalog.json"
        with ability_path.open("r", encoding="utf-8") as fh:
            self.ability_catalog: dict[str, dict[str, Any]] = json.load(fh)

    @staticmethod
    def _send(conn: socket.socket, outer_id: int, body: bytes) -> None:
        conn.sendall(wrap_general(outer_id, body))

    def release(self, conn: socket.socket) -> None:
        self.connections.pop(conn, None)

    def _require_state(self, conn: socket.socket, ctx: dict[str, Any]) -> ConnState:
        state = self.connections.get(conn)
        if state is None:
            raise ValueError("Connection has not completed Entry")
        if (
            ctx.get("uid") != state.uid
            or ctx.get("sid") != state.sid
            or ctx.get("session") != state.session
        ):
            raise ValueError("Connection context mismatch")
        if self.expected_uid is not None and state.uid != self.expected_uid:
            raise ValueError("Unexpected account UID")
        return state

    def consume(
        self,
        conn: socket.socket,
        *,
        type_id: int,
        body: bytes,
        ctx: dict[str, Any],
    ) -> dict[str, Any] | None:
        if type_id not in WORLD_OUTER_IDS:
            return None
        uid = ctx.get("uid")
        if uid is None or (self.expected_uid is not None and uid != self.expected_uid):
            raise ValueError("Authenticated owner required")

        if type_id != POSITION_UPDATE and os.environ.get("VD_CAPTURE_RPC", "").strip() == "1":
            try:
                self.emit(
                    "rpc_captured",
                    type_id=hex(type_id),
                    sid=ctx.get("sid"),
                    body_len=len(body),
                    body_hex=body[:2048].hex(),
                    truncated=len(body) > 2048,
                )
            except Exception:
                pass
        if type_id == ENTER:
            return self._handle_enter(conn, body, ctx)
        if self.connections.get(conn) is None:
            self.emit("pre_entry_rpc", type_id=hex(type_id), sid=ctx.get("sid"), body_len=len(body))
        state = self._require_state(conn, ctx)
        if type_id == LEVEL_ENTER:
            return self._handle_level_enter(conn, state, body, ctx)
        if type_id == POSITION_UPDATE:
            return self._handle_position(conn, state, body)
        if type_id == CAMP_ACTIVATE:
            return self._handle_campsite_activate(conn, state, body)
        if type_id == MAP_REQUEST:
            return self._handle_map_request(conn, state, body)
        if type_id == USER_SLOT_EXIT:
            return self._handle_user_slot_exit(conn, state, body, ctx)
        return self._handle_world_rpc(conn, state, type_id, body)

    def _handle_enter(
        self, conn: socket.socket, body: bytes, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        if conn in self.connections:
            raise ValueError("Duplicate Entry on existing connection")
        sid = parse_enter(body)["sid"]
        uid = ctx["uid"]
        session = ctx["session"]
        snap = self.store.begin_entry_session(uid, sid, session)
        if snap["current_done"] == 1:
            cur_rule = self.rules.rules_by_phase.get(snap["current_phase"])
            if cur_rule is not None:
                ns = cur_rule.get("handoff_to_story")
                if ns is not None and int(ns) in self.rules.story_starts and (int(cur_rule["story_line"]) != 110102 or snap["level_id"] == 2001):
                    tp = self.rules.story_starts[int(ns)]
                    tr = self.rules.rules_by_phase[tp]
                    tg = [int(g["goal_id"]) for g in tr.get("goals", [{"goal_id": tr["goal_id"]}])]
                    if self.store.reconcile_story_handoff_on_entry(
                        sid,
                        int(cur_rule["story_line"]),
                        from_phase=snap["current_phase"],
                        to_story=int(ns),
                        to_phase=tp,
                        to_goal_ids=tg,
                    ):
                        sn = self.store.get_story_state(sid)
                        snap["current_phase"], snap["current_done"], snap["goals"], snap["stories"] = sn["current_phase"], sn["current_done"], sn["goals"], sn["stories"]
                else:
                    edge = self.rules.edges_by_ref.get(cur_rule["successor_edge_ref"])
                    can_adv = bool(edge and edge["enabled"] and (edge["guard_ref"] is None or self.store.is_guard_satisfied(sid, snap["current_phase"], {k["key"] for k in self.rules.guards_by_ref[edge["guard_ref"]]["keys"]})))
                    if can_adv:
                        cr = self.rules.rules_by_phase[edge["to_phase_id"]]
                        ug = self.store.commit_activate_child(sid, cur_rule["story_line"], snap["current_phase"], cr["phase_id"], [int(g["goal_id"]) for g in cr.get("goals", [{"goal_id": cr["goal_id"]}])])
                        sn = self.store.get_story_state(sid)
                        snap["current_phase"], snap["current_done"], snap["goals"], snap["stories"] = sn["current_phase"], sn["current_done"], ug, sn["stories"]
        self.store.ensure_flovian_flask(sid, self.item_catalog)
        self.store.ensure_multi_char_defaults(sid, snap["base_fields"])
        if (
            snap["current_phase"] // 1000 >= 110103
            or any(int(s[0]) >= 110103 for s in snap["stories"])
        ) and 20 not in snap["contents"]:
            added_20 = self.store.unlock_contents(sid, [20])
            if added_20:
                snap["contents"].extend(added_20)
        quick_slots = self.store.get_quick_slots(sid)
        complete_guides = self.store.get_complete_guides(sid)
        fellow_comp = self.store.get_fellow_companion(sid)
        perks_by_char = self.store.get_owned_perks_by_char(sid, self.ability_catalog)
        body_shape_bytes = self.store.get_body_shape_pack_override(sid)
        outfit_color_bytes = self.store.get_outfit_color_slots_override(sid)
        shop_counts = self.store.get_outfit_shop_counts(sid)
        crafting_map = self.store.query_weapon_crafting(sid)
        gesture_presets = self.store.get_gesture_presets(sid)
        bp_missions, bp_rewards = (
            self.store.get_battle_pass_state(sid, season_id=1)
            if self.store.has_battle_pass_state(sid)
            else ([], [])
        )
        bp_bytes = encode_battle_pass_pack(
            season_id=1, missions=bp_missions, received_rewards=bp_rewards
        )
        multi_char_active = 6 in snap["contents"]
        reply = build_entry_bytes(
            sid=sid,
            level_id=snap["level_id"],
            base_fields=snap["base_fields"],
            goals=snap["goals"],
            stories=snap["stories"],
            contents_ids=snap["contents"],
            campsite_names=snap["campsites"],
            boss_retry_infos=snap.get("boss_retry_infos", ()),
            ability_pack_bytes=self.store.get_ability_pack_override(sid),
            quick_slots_bytes=encode_quick_slots_map(quick_slots) if quick_slots else None,
            complete_guides_bytes=(
                encode_complete_guides(complete_guides) if complete_guides else None
            ),
            playable_char_info_bytes=(
                encode_playable_character_type_info({1: True, 2: True, 3: True, 4: True})
                if (6 in snap["contents"] or 8 in snap["contents"])
                else None
            ),
            fellow_info_bytes=(
                encode_fellow_info(fellow_comp) if fellow_comp is not None else None
            ),
            perk_pack_bytes=encode_perk_pack(perks_by_char) if perks_by_char else None,
            utility_stat_pack_bytes=encode_utility_stat_pack(),
            stat_pack_bytes=encode_stat_pack(self.store.get_stat_pack_by_char(sid)),
            body_shape_pack_bytes=body_shape_bytes,
            outfit_color_slot_pack_bytes=outfit_color_bytes,
            outfit_shop_info_pack_bytes=(
                encode_outfit_shop_info_pack(shop_counts) if (multi_char_active or shop_counts) else None
            ),
            weapon_crafting_pack_bytes=(
                encode_weapon_crafting_pack(self.store.get_weapon_crafting_levels(sid))
                if crafting_map
                else None
            ),
            gesture_presets_bytes=(
                encode_gesture_presets_array(gesture_presets) if gesture_presets else None
            ),
            battle_pass_pack_bytes=bp_bytes,
        )
        self._send(conn, ENTER_RESULT, reply)
        skill_ids = self.store.get_owned_skill_ids(
            sid, snap["base_fields"]["AbilityPack"], self.ability_catalog
        )
        self._send(conn, SKILL_SYNC, encode_skill_sync(skill_ids))
        self.connections[conn] = ConnState(
            uid=uid,
            sid=sid,
            session=session,
            phase="entry_sent",
            level_id=snap["level_id"],
            epoch=snap["epoch"],
        )
        ctx["sid"] = sid
        ctx["level_id"] = None
        self.emit("entry_sent", sid=sid, level_id=snap["level_id"], body_bytes=len(reply))
        self.emit("skill_sync_sent", sid=sid, skill_ids=skill_ids)
        return {"response_sent": True}

    def _handle_level_enter(
        self, conn: socket.socket, state: ConnState, body: bytes, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        if state.delivery_uncertain:
            raise ValueError("Previous delivery uncertain; reconnect required")
        level_id = parse_level_enter(body)
        if state.phase == "entry_sent":
            if level_id != state.level_id:
                raise ValueError("LevelEnter does not match active world level")
            if level_id in (1001, 1002):
                reply = encode_non_town_level_reply(level_id, DEFAULT_SPAWNS[level_id])
            elif level_id == 2001:
                world = self.store.get_world_state(state.sid)
                marker = world["pending_town_marker"]
                if marker is not None:
                    reply = encode_town_level_reply(world["town_baseline_pos"], marker=marker)
                else:
                    pos = self.store.get_latest_town_position(state.sid)
                    reply = encode_town_level_reply(pos, marker=None)
            else:
                raise ValueError("Unsupported Entry level")
        elif state.phase == "return_map_sent":
            expected_lvl = state.pending_level_target or 2001
            if level_id != expected_lvl or state.pending_return_marker is None:
                raise ValueError("Matching LevelEnter required after Map request")
            committed = self.store.commit_level_transition(
                state.sid, state.session, level_id, state.pending_return_marker
            )
            state.level_id = level_id
            state.epoch = committed["epoch"]
            state.arrived_level = None
            marker = state.pending_return_marker
            state.pending_return_marker = None
            state.pending_level_target = None
            state.pending_intra_marker = None
            state.active_campsite_network_id = None
            state.last_campsite_name = None
            if level_id == 2001:
                reply = encode_town_level_reply(committed["town_baseline_pos"], marker=marker)
            else:
                reply = encode_non_town_level_reply(level_id, marker)
        elif state.phase == "level_sent":
            if level_id != state.level_id or state.pending_intra_marker is None:
                raise ValueError("LevelEnter invalid in current connection phase")
            marker = state.pending_intra_marker
            state.pending_intra_marker = None
            if level_id == 2001:
                world = self.store.get_world_state(state.sid)
                reply = encode_town_level_reply(world["town_baseline_pos"], marker=marker)
            else:
                reply = encode_non_town_level_reply(level_id, marker)
        else:
            raise ValueError("LevelEnter invalid in current connection phase")

        self._send(conn, LEVEL_ENTER_RESULT, reply)
        state.phase = "level_sent"
        ctx["level_id"] = level_id
        self.emit("level_sent", sid=state.sid, level_id=level_id, body_bytes=len(reply))
        if level_id == 2001:
            story = self.store.get_story_state(state.sid)
            if story["current_done"] == 1:
                cur_rule = self.rules.rules_by_phase.get(story["current_phase"])
                if cur_rule is not None and cur_rule.get("handoff_to_story") is not None:
                    next_story = int(cur_rule["handoff_to_story"])
                    if next_story in self.rules.story_starts:
                        next_phase = self.rules.story_starts[next_story]
                        outcome = self._deliver_terminal_handoff(
                            conn,
                            state,
                            from_story=int(cur_rule["story_line"]),
                            from_phase=int(story["current_phase"]),
                            to_story=next_story,
                            to_phase=next_phase,
                        )
                        self.emit(
                            "story_handoff_outcome",
                            from_story=cur_rule["story_line"],
                            to_story=next_story,
                            delivery=outcome,
                        )
        return {"response_sent": True}

    def _handle_position(
        self, conn: socket.socket, state: ConnState, body: bytes
    ) -> dict[str, Any]:
        if state.phase != "level_sent" or state.level_id is None or state.delivery_uncertain:
            raise ValueError("Position invalid in current state")
        pos_bytes = parse_position_update(body)
        res = self.store.save_position(state.sid, state.level_id, state.epoch, pos_bytes)
        reply = encode_position_result()
        self._send(conn, POSITION_RESULT, reply)
        self.emit(
            "position_saved",
            sid=state.sid,
            level_id=state.level_id,
            epoch=state.epoch,
            revision=res["revision"],
            changed=res["changed"],
        )
        return {"response_sent": True}

    def _handle_campsite_activate(
        self, conn: socket.socket, state: ConnState, body: bytes
    ) -> dict[str, Any]:
        if state.phase != "level_sent" or state.level_id not in CAMP_LOCATIONS or state.delivery_uncertain:
            raise ValueError("Campsite activation requires active battle world")
        network_id = decode_campsite_activate(body, selector=1)
        campsite_name = state.last_campsite_name or CAMP_LOCATIONS[state.level_id]
        state.last_campsite_name = campsite_name
        receipt_ref = self.store.reserve_campsite_rpc(
            state.sid, state.level_id, campsite_name, network_id
        )
        reply = encode_campsite_activate_result(result=0, network_id=network_id, selector=1)
        sent = False
        error_type = None
        try:
            self._send(conn, CAMP_ACTIVATE_RESULT, reply)
            sent = True
        except Exception as err:
            error_type = type(err).__name__
            state.delivery_uncertain = True
            raise
        finally:
            self.store.finalize_campsite_rpc(receipt_ref, sent, error_type)
        self.emit("campsite_activated", sid=state.sid, level_id=state.level_id, campsite_name=campsite_name, network_id=network_id, body_bytes=len(reply))
        return {"response_sent": True}

    def _handle_user_slot_exit(
        self, conn: socket.socket, state: ConnState, body: bytes, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        if state.delivery_uncertain:
            raise ValueError("Previous delivery uncertain; reconnect required")
        decode_empty_request(body, USER_SLOT_EXIT)
        reply = encode_u32_result(USER_SLOT_EXIT_RESULT, 0)
        self._send(conn, USER_SLOT_EXIT_RESULT, reply)
        self.connections.pop(conn, None)
        ctx["sid"] = None
        ctx["level_id"] = None
        self.emit("user_slot_exited", sid=state.sid, body_bytes=len(reply))
        return {"response_sent": True}

    def _handle_world_rpc(
        self, conn: socket.socket, state: ConnState, type_id: int, body: bytes
    ) -> dict[str, Any]:
        if state.phase != "level_sent" or state.level_id is None or state.delivery_uncertain:
            raise ValueError("World RPC requires active level")
        if type_id in _U32_NETID_RPCS:
            network_id = decode_u32_request(body, type_id)
            if type_id == CAMP_ENTER:
                state.active_campsite_network_id = network_id
            result_id, event_name = _U32_NETID_RPCS[type_id]
            reply = encode_u32_u32_result(result_id, 0, network_id)
            self._send(conn, result_id, reply)
            self.emit(event_name, sid=state.sid, level_id=state.level_id, network_id=network_id, body_bytes=len(reply))
            return {"response_sent": True}
        if type_id == CAMP_REST:
            decode_empty_request(body, CAMP_REST)
            self._send_battle_item_refill(conn, state)
            reply = encode_campsite_rest_result(result=0)
            self._send(conn, CAMP_REST_RESULT, reply)
            self.emit("campsite_rested", sid=state.sid, level_id=state.level_id, body_bytes=len(reply))
            return {"response_sent": True}
        if type_id == CAMP_LEAVE:
            decode_empty_request(body, CAMP_LEAVE)
            state.active_campsite_network_id = None
            reply = encode_u32_result(CAMP_LEAVE_RESULT, 0)
            self._send(conn, CAMP_LEAVE_RESULT, reply)
            self.emit("campsite_left", sid=state.sid, level_id=state.level_id, body_bytes=len(reply))
            return {"response_sent": True}
        if type_id == BOSS_RETRY_ENTER:
            network_id = decode_u32_request(body, BOSS_RETRY_ENTER)
            reply = encode_boss_retry_enter_result(result=0, network_id=network_id)
            self._send(conn, BOSS_RETRY_ENTER_RESULT, reply)
            self.emit("boss_retry_entered", sid=state.sid, level_id=state.level_id, network_id=network_id, body_bytes=len(reply))
            return {"response_sent": True}
        if type_id == PLAYER_DEAD:
            dead = decode_player_dead(body)
            if dead["sid"] != state.sid:
                raise ValueError("PlayerDead SID mismatch")
            revive = (
                state.last_campsite_name
                or self.store.get_latest_campsite(state.sid, state.level_id)
                or DEFAULT_SPAWNS.get(state.level_id, "Colhen_PlayerStartArea")
            )
            self._send_battle_item_refill(conn, state)
            reply = encode_player_dead_result(result=0, revive_map_point=revive)
            self._send(conn, PLAYER_DEAD_RESULT, reply)
            self.emit("player_dead_revived", sid=state.sid, level_id=state.level_id, revive=revive, body_bytes=len(reply))
            return {"response_sent": True}
        if type_id == ENTITY_INTERACT:
            network_id, tag = decode_entity_interact(body)
            rewards: dict[int, dict[int, int]] | None = None
            if tag == "Interaction.State.Common.Activated":
                grants = list(
                    RUINS_LOOT_ROTATION[state.loot_interact_seq % len(RUINS_LOOT_ROTATION)]
                )
                state.loot_interact_seq += 1
                changed_items, rewards = self.store.grant_items(
                    state.sid,
                    grants,
                    self.item_catalog,
                    storage_type=STORAGE_INVENTORY,
                )
                if changed_items:
                    self._send(
                        conn,
                        ITEM_UPDATE,
                        encode_item_update(
                            changed_items=changed_items,
                            deleted_item_db_ids=[],
                            selector=1,
                        ),
                    )
            reply = encode_entity_interact_result(
                result=0, network_id=network_id, tag=tag, rewards=rewards
            )
            self._send(conn, ENTITY_INTERACT_RESULT, reply)
            if rewards and any(ITEM_ABILITY_POINT in grp for grp in rewards.values()):
                self._send_contents_unlocks(conn, state, [1, 2, 4, 5, 6, 7, 9, 15, 21])
            self.emit(
                "entity_interacted",
                sid=state.sid,
                level_id=state.level_id,
                network_id=network_id,
                tag=tag,
                rewards=rewards,
                body_bytes=len(reply),
            )
            return {"response_sent": True}
        if type_id == SET_TRIGGER:
            network_id, is_disabled = decode_set_trigger(body)
            reply = encode_set_trigger_result(result=0, network_id=network_id, is_disabled=is_disabled)
            self._send(conn, SET_TRIGGER_RESULT, reply)
            return {"response_sent": True}
        if type_id == NPC_GREETING:
            npc_group_id = decode_u64_request(body, NPC_GREETING)
            reply = encode_u32_u64_result(NPC_GREETING_RESULT, 0, npc_group_id)
            self._send(conn, NPC_GREETING_RESULT, reply)
            return {"response_sent": True}
        if type_id == ITEM_USE:
            item_db_id, amount = decode_item_use(body)
            consumed = self.store.consume_item(state.sid, item_db_id, amount)
            if consumed is None:
                reply = encode_item_use_result(
                    result=0,
                    item_db_id=item_db_id,
                    amount=amount,
                    item_data_id=None,
                )
                self._send(conn, ITEM_USE_RESULT, reply)
                return {"response_sent": True}
            if consumed["ok"] and (consumed["changed"] or consumed["deleted"]):
                self._send(
                    conn,
                    ITEM_UPDATE,
                    encode_item_update(
                        changed_items=consumed["changed"],
                        deleted_item_db_ids=consumed["deleted"],
                        selector=1,
                    ),
                )
            reply = encode_item_use_result(
                result=consumed["result"],
                item_db_id=item_db_id,
                amount=amount,
                item_data_id=consumed["item_data_id"] if consumed["ok"] else None,
            )
            self._send(conn, ITEM_USE_RESULT, reply)
            return {"response_sent": True}
        if type_id == ITEM_MOVE:
            to_storage, item_db_id, amount = decode_item_move(body)
            moved = self.store.move_item(
                state.sid, item_db_id, to_storage, amount, self.item_catalog
            )
            if moved["ok"] and (moved["changed"] or moved["deleted"]):
                self._send(
                    conn,
                    ITEM_UPDATE,
                    encode_item_update(
                        changed_items=moved["changed"],
                        deleted_item_db_ids=moved["deleted"],
                        selector=1,
                    ),
                )
            reply = encode_item_move_result(
                result=moved["result"], item_db_id=item_db_id
            )
            self._send(conn, ITEM_MOVE_RESULT, reply)
            return {"response_sent": True}
        if type_id == ITEM_DELETE:
            item_db_id, delete_amount = decode_item_delete(body)
            deleted = self.store.delete_item(state.sid, item_db_id, delete_amount)
            if deleted["ok"] and (deleted["changed"] or deleted["deleted"]):
                self._send(
                    conn,
                    ITEM_UPDATE,
                    encode_item_update(
                        changed_items=deleted["changed"],
                        deleted_item_db_ids=deleted["deleted"],
                        selector=1,
                    ),
                )
            reply = encode_item_delete_result(result=deleted["result"])
            self._send(conn, ITEM_DELETE_RESULT, reply)
            return {"response_sent": True}
        if type_id == ABILITY_SLOT_OPEN:
            slot_id = decode_ability_slot_open(body)
            base_fields = self.store.load_base_entry_fields(state.uid, state.sid)
            opened = self.store.open_ability_slot(
                state.sid,
                slot_id,
                self.ability_catalog,
                base_fields["AbilityPack"],
            )
            if opened["changed_items"] or opened["deleted_item_db_ids"]:
                self._send(
                    conn,
                    ITEM_UPDATE,
                    encode_item_update(
                        changed_items=opened["changed_items"],
                        deleted_item_db_ids=opened["deleted_item_db_ids"],
                        selector=1,
                    ),
                )
            reply = encode_ability_slot_open_result(
                result=opened["result"],
                character_type=opened["character_type"],
                slots=opened["slots"],
                changed_slot_id=slot_id,
            )
            self._send(conn, ABILITY_SLOT_OPEN_RESULT, reply)
            ref_type = int(self.ability_catalog.get(str(slot_id), {}).get("reference_type", -1))
            if opened["ok"] and ref_type == 0:
                skill_ids = self.store.get_owned_skill_ids(
                    state.sid, base_fields["AbilityPack"], self.ability_catalog
                )
                self._send(conn, SKILL_SYNC, encode_skill_sync(skill_ids))
            elif opened["ok"] and ref_type == 1:
                perks = self.store.get_owned_perks_by_char(state.sid, self.ability_catalog)
                if perks:
                    self._send(conn, PERK_SYNC, encode_perk_sync(perks))
                self._send_battle_item_refill(conn, state)
            self.emit(
                "ability_slot_opened",
                sid=state.sid,
                slot_id=slot_id,
                ok=opened["ok"],
                result=opened["result"],
                body_bytes=len(reply),
            )
            return {"response_sent": True}
        if type_id == GESTURE_USE:
            decode_gesture_use(body)
            reply = encode_u32_result(GESTURE_USE_RESULT, 0)
            self._send(conn, GESTURE_USE_RESULT, reply)
            return {"response_sent": True}
        if type_id == STAT_QUERY:
            decode_empty_request(body, STAT_QUERY)
            reply = encode_stat_query_result(
                result=0, stats_by_char=self.store.get_stat_pack_by_char(state.sid)
            )
            self._send(conn, STAT_QUERY_RESULT, reply)
            return {"response_sent": True}
        if type_id == WEAPON_CRAFTING_QUERY:
            decode_empty_request(body, WEAPON_CRAFTING_QUERY)
            reply = encode_weapon_crafting_query_result(
                result=0, unlocked_info=self.store.query_weapon_crafting(state.sid)
            )
            self._send(conn, WEAPON_CRAFTING_QUERY_RESULT, reply)
            return {"response_sent": True}
        if type_id == WEAPON_CRAFTING_CRAFT:
            did = decode_weapon_crafting_craft(body)
            res = self.store.craft_weapon(
                state.sid, did, self._current_char_type(state), self.item_catalog
            )
            self._send_item_update_if_any(conn, res["changed_items"])
            reply = encode_weapon_crafting_craft_result(
                result=res["result"],
                crafting_data_id=did,
                info=res["info"],
                total_crafting_level=res["total_level"],
            )
            self._send(conn, WEAPON_CRAFTING_CRAFT_RESULT, reply)
            return {"response_sent": True}
        if type_id == WEAPON_CRAFTING_UPGRADE:
            did, target_lvl = decode_weapon_crafting_upgrade(body)
            res = self.store.upgrade_weapon(
                state.sid, did, target_lvl, self._current_char_type(state)
            )
            reply = encode_weapon_crafting_upgrade_result(
                result=res["result"],
                crafting_data_id=did,
                target_upgrade_level=res["target_level"],
                total_crafting_level=res["total_level"],
            )
            self._send(conn, WEAPON_CRAFTING_UPGRADE_RESULT, reply)
            return {"response_sent": True}
        if type_id == WEAPON_CRAFTING_RED_DOT_OFF:
            dids = decode_weapon_crafting_red_dot_off(body)
            ok_ids = self.store.clear_weapon_red_dots(state.sid, dids)
            reply = encode_weapon_crafting_red_dot_off_result(
                result=0, succeed_ids=ok_ids, failed_ids=[]
            )
            self._send(conn, WEAPON_CRAFTING_RED_DOT_OFF_RESULT, reply)
            return {"response_sent": True}
        if type_id == OUTFIT_UPDATE:
            wear_infos, take_off = decode_outfit_update(body)
            char_type = self._current_char_type(state)
            changed = self.store.apply_outfit_update(
                state.sid, char_type, wear_infos, take_off
            )
            self.emit(
                "outfit_update_received",
                sid=state.sid,
                char_type=char_type,
                wear_infos={str(k): (None if v is None else list(v)) for k, v in wear_infos.items()},
                take_off=[int(x) for x in take_off],
                changed=[
                    {
                        "db_id": int(c["item_db_id"]),
                        "data_id": int(c["data_id"]),
                        "slot": int(c.get("slot_raw32", 0)),
                        "char": int(c.get("equip_character_type_raw32", 0)),
                    }
                    for c in changed
                ],
                body_hex=body.hex(),
            )
            self._send_item_update_if_any(conn, changed)
            reply = encode_outfit_update_result(0)
            self._send(conn, OUTFIT_UPDATE_RESULT, reply)
            return {"response_sent": True}
        if type_id == OUTFIT_OPTION_UPDATE:
            slot, csid, acc = decode_outfit_option_update(body)
            changed = self.store.apply_outfit_option_update(
                state.sid, self._current_char_type(state), slot, csid, acc
            )
            self._send_item_update_if_any(conn, changed)
            reply = encode_outfit_option_update_result(0)
            self._send(conn, OUTFIT_OPTION_UPDATE_RESULT, reply)
            return {"response_sent": True}
        if type_id == OUTFIT_DYE:
            dye_infos = decode_outfit_dye(body)
            modified = self.store.apply_outfit_dye(state.sid, dye_infos)
            reply = encode_outfit_dye_result(result=0, modified_slots=modified)
            self._send(conn, OUTFIT_DYE_RESULT, reply)
            return {"response_sent": True}
        if type_id == OUTFIT_COLOR_SLOT_BUY:
            item_did, hex_colors = decode_outfit_color_slot_buy(body)
            added = self.store.buy_outfit_color_slot(state.sid, item_did, hex_colors)
            self._send(
                conn, OUTFIT_COLOR_SLOT_ADD_SYNC, encode_outfit_color_slot_add_sync(added)
            )
            reply = encode_outfit_color_slot_buy_result(0)
            self._send(conn, OUTFIT_COLOR_SLOT_BUY_RESULT, reply)
            return {"response_sent": True}
        if type_id == OUTFIT_SHOP_BUY:
            did = decode_outfit_shop_buy(body)
            res = self.store.buy_outfit_shop_item(state.sid, did, self.item_catalog)
            self._send_item_update_if_any(conn, res["changed_items"])
            if res["color_add"]:
                self._send(
                    conn,
                    OUTFIT_COLOR_SLOT_ADD_SYNC,
                    encode_outfit_color_slot_add_sync(res["color_add"]),
                )
            reply = encode_outfit_shop_buy_result(result=0, data_id=did)
            self._send(conn, OUTFIT_SHOP_BUY_RESULT, reply)
            return {"response_sent": True}
        if type_id == GESTURE_PRESET_UPDATE:
            changed_presets = decode_gesture_preset_update(body)
            all_presets = self.store.update_gesture_presets(state.sid, changed_presets)
            self.emit(
                "gesture_preset_update",
                sid=state.sid,
                changed=changed_presets,
                total=len(all_presets),
            )
            reply = encode_gesture_preset_update_result(result=0, presets=all_presets)
            self._send(conn, GESTURE_PRESET_UPDATE_RESULT, reply)
            return {"response_sent": True}
        if type_id == CHARACTER_BODY_SHAPE_CHANGE:
            shape_id = decode_character_body_shape_change(body)
            ok = self.store.change_body_shape(
                state.sid, self._current_char_type(state), shape_id
            )
            reply = encode_character_body_shape_change_result(
                result=0 if ok else 1, body_shape_id=shape_id
            )
            self._send(conn, CHARACTER_BODY_SHAPE_CHANGE_RESULT, reply)
            return {"response_sent": True}
        if type_id == CHARACTER_BODY_SHAPE_SLOT_ADD:
            adds = decode_character_body_shape_slot_add(body)
            shapes = self.store.add_body_shapes(
                state.sid, self._current_char_type(state), adds
            )
            reply = encode_character_body_shape_slot_add_result(result=0, shapes=shapes)
            self._send(conn, CHARACTER_BODY_SHAPE_SLOT_ADD_RESULT, reply)
            return {"response_sent": True}
        if type_id == CHARACTER_BODY_SHAPE_SLOT_UPDATE:
            updates = decode_character_body_shape_slot_update(body)
            shapes = self.store.update_body_shapes(state.sid, updates)
            reply = encode_character_body_shape_slot_update_result(result=0, shapes=shapes)
            self._send(conn, CHARACTER_BODY_SHAPE_SLOT_UPDATE_RESULT, reply)
            return {"response_sent": True}
        if type_id == INSCRIPTION_QUERY:
            decode_empty_request(body, INSCRIPTION_QUERY)
            reply = encode_inscription_query_result(
                result=0, inscriptions=self.store.query_inscriptions(state.sid)
            )
            self._send(conn, INSCRIPTION_QUERY_RESULT, reply)
            return {"response_sent": True}
        if type_id == INSCRIPTION_ENHANCE:
            ins_id = decode_u64_request(body, INSCRIPTION_ENHANCE)
            ins = self.store.enhance_inscription(state.sid, ins_id)
            reply = encode_inscription_enhance_result(
                result=0,
                ins_id=ins_id,
                inscription=ins,
                stat_pack_bytes=encode_stat_pack(self.store.get_stat_pack_by_char(state.sid)),
            )
            self._send(conn, INSCRIPTION_ENHANCE_RESULT, reply)
            return {"response_sent": True}
        if type_id == BATTLE_PASS_SEASON_INFO_QUERY:
            season_id = decode_u64_request(body, BATTLE_PASS_SEASON_INFO_QUERY)
            missions, received = self.store.get_battle_pass_state(state.sid, season_id)
            reply = encode_battle_pass_season_info_query_result(
                result=0,
                season_id=season_id,
                missions=missions,
                received_rewards=received,
            )
            self._send(conn, BATTLE_PASS_SEASON_INFO_QUERY_RESULT, reply)
            return {"response_sent": True}
        if type_id == BATTLE_PASS_RECEIVE_REWARD:
            reward_id = decode_u64_request(body, BATTLE_PASS_RECEIVE_REWARD)
            _, rc = self.store.receive_battle_pass_reward(state.sid, reward_id)
            reply = encode_battle_pass_receive_reward_result(
                result=rc, reward_id=reward_id, rewards=None
            )
            self._send(conn, BATTLE_PASS_RECEIVE_REWARD_RESULT, reply)
            return {"response_sent": True}
        if type_id == BATTLE_PASS_RECEIVE_ALL_REWARDS:
            season_id = decode_u64_request(body, BATTLE_PASS_RECEIVE_ALL_REWARDS)
            received = self.store.receive_all_battle_pass_rewards(state.sid, season_id)
            reply = encode_battle_pass_receive_all_rewards_result(
                result=0, season_id=season_id, received_rewards=received
            )
            self._send(conn, BATTLE_PASS_RECEIVE_ALL_REWARDS_RESULT, reply)
            return {"response_sent": True}
        if type_id == MISSION_MATCHING_START:
            is_solo, mission_id = decode_mission_matching_start(body)
            if not is_solo:
                self._send(conn, MISSION_MATCHING_START_RESULT, encode_u32_result(MISSION_MATCHING_START_RESULT, 213))
                self.emit("mission_matching_rejected_mp", sid=state.sid, mission_id=mission_id)
                return {"response_sent": True}
            self._send(conn, MISSION_MATCHING_START_RESULT, encode_u32_result(MISSION_MATCHING_START_RESULT, 0))
            self._send(conn, MISSION_MATCHING_SYNC, encode_mission_matching_sync(state=2, party_id=""))
            self._send(
                conn,
                MISSION_GAME_START,
                encode_mission_game_start(
                    result=0, is_single_play=True, ip="", port=0, mission_id=mission_id
                ),
            )
            self.emit("mission_matching_solo_started", sid=state.sid, mission_id=mission_id)
            return {"response_sent": True}
        if type_id == MISSION_MATCHING_CANCEL:
            decode_empty_request(body, MISSION_MATCHING_CANCEL)
            self._send(conn, MISSION_MATCHING_CANCEL_RESULT, encode_u32_result(MISSION_MATCHING_CANCEL_RESULT, 0))
            return {"response_sent": True}
        if type_id == MISSION_LEAVE:
            decode_empty_request(body, MISSION_LEAVE)
            state.pending_return_marker = "Colhen_PlayerStartArea"
            state.pending_level_target = 2001
            state.phase = "return_map_sent"
            self._send(conn, MISSION_LEAVE_RESULT, encode_u32_u32_result(MISSION_LEAVE_RESULT, 0, 2001))
            self.emit("mission_left", sid=state.sid, return_level_id=2001)
            return {"response_sent": True}
        raise ValueError(f"Unsupported world RPC {hex(type_id)}")

    def handle_monster_killed(
        self, conn: socket.socket, *, jid: int, body: bytes, ctx: dict[str, Any]
    ) -> bytes:
        state = self.connections.get(conn)
        if state is None or state.phase != "level_sent" or state.delivery_uncertain:
            return encode_monster_killed_result(result=0, rewards=None)
        if ctx.get("uid") != state.uid or ctx.get("session") != state.session:
            return encode_monster_killed_result(result=0, rewards=None)
        grants = MONSTER_LOOT_ROTATION[state.monster_kill_seq % len(MONSTER_LOOT_ROTATION)]
        state.monster_kill_seq += 1
        old_level = self.store.get_account_level(state.sid)
        changed_items, rewards = self.store.grant_items(
            state.sid,
            grants,
            self.item_catalog,
            storage_type=STORAGE_INVENTORY,
        )
        new_level = self.store.get_account_level(state.sid)
        self._send_item_update_if_any(conn, changed_items)
        if new_level > old_level:
            self.emit(
                "account_level_up",
                jid=jid,
                sid=state.sid,
                old_level=old_level,
                new_level=new_level,
            )
        self.emit(
            "monster_killed_loot",
            jid=jid,
            sid=state.sid,
            level_id=state.level_id,
            rewards=rewards,
            account_level=new_level,
        )
        return encode_monster_killed_result(result=0, rewards=rewards)

    def _current_char_type(self, state: ConnState) -> int:
        owned = self.store.query_owned_character(state.uid)
        return 2 if owned is None else int(owned["character_type"])

    def _send_item_update_if_any(
        self,
        conn: socket.socket,
        changed_items: list[dict[str, Any]],
        deleted_ids: list[int] | tuple[int, ...] = (),
    ) -> None:
        if changed_items or deleted_ids:
            self._send(
                conn,
                ITEM_UPDATE,
                encode_item_update(
                    changed_items=changed_items,
                    deleted_item_db_ids=list(deleted_ids),
                    selector=1,
                ),
            )

    def _handle_map_request(
        self, conn: socket.socket, state: ConnState, body: bytes
    ) -> dict[str, Any]:
        if state.phase != "level_sent" or state.level_id not in (2001, 1001, 1002) or state.delivery_uncertain:
            raise ValueError("Map request requires active world")
        point = decode_map_request(body, selector=1)["map_point_utf8"]
        target_level = map_point_target_level(point)
        if target_level is None:
            raise ValueError(f"Unsupported map travel point: {point!r}")
        point_str = point.decode("utf-8", errors="strict")
        battle_info = b"" if target_level == 2001 else b"{}"
        reply = encode_map_result(
            result_raw=0, map_point_utf8=point, battle_info_utf8=battle_info, selector=1
        )
        self._send(conn, MAP_RESULT, reply)
        if point_str.startswith("Campsite_"):
            state.last_campsite_name = point_str
        if target_level != state.level_id:
            state.pending_return_marker = point_str
            state.pending_level_target = target_level
            state.phase = "return_map_sent"
            self.emit(
                "return_map_sent",
                sid=state.sid,
                level_id=target_level,
                target=point_str,
                body_bytes=len(reply),
            )
            return {"response_sent": True}
        state.pending_intra_marker = point_str
        self.emit(
            "intra_map_teleport",
            sid=state.sid,
            level_id=state.level_id,
            target=point_str,
            body_bytes=len(reply),
        )
        return {"response_sent": True}

    def after_gameplay_ack(
        self, conn: socket.socket, *, jid: int, body: bytes, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        if self.connections.get(conn) is None:
            try:
                facts = decode_known_goal_events(body, selector=1)
                self.emit("pre_entry_goal_ignored", jid=jid, sid=ctx.get("sid"), facts=[f.get("kind") for f in facts])
            except Exception:
                self.emit("pre_entry_goal_ignored", jid=jid, sid=ctx.get("sid"), body_bytes=len(body))
            return {"changed": False, "reason": "pre_entry"}
        state = self._require_state(conn, ctx)
        if state.phase != "level_sent" or state.delivery_uncertain:
            return {"changed": False, "reason": "not_in_level"}
        try:
            facts = decode_known_goal_events(body, selector=1)
        except (UnsupportedSchema, ValueError) as err:
            self.emit(
                "goal_schema_unsupported",
                jid=jid,
                body_bytes=len(body),
                error_type=type(err).__name__,
            )
            return {"changed": False, "reason": "unsupported_goal_schema"}

        self.emit(
            "goal_facts_observed",
            jid=jid,
            level_id=state.level_id,
            facts=[
                {
                    k: v
                    for k, v in f.items()
                    if k
                    in (
                        "kind",
                        "level_id",
                        "dialogue_id",
                        "world_object_id",
                        "sequence_name",
                        "monster_id",
                        "npc_id",
                        "guide_id",
                        "campsite_data_id",
                        "hp_percent",
                        "action_name",
                    )
                }
                for f in facts
            ],
        )

        arrived_now = any(
            f["kind"] == "EnterLevel" and f["level_id"] == state.level_id for f in facts
        )
        if arrived_now:
            state.arrived_level = state.level_id

        if self.store.is_cause_consumed(state.sid, jid):
            return {"changed": False, "reason": "duplicate_cause"}

        for f in facts:
            if f["kind"] == "CompleteGuide" and f.get("guide_id"):
                self.store.record_complete_guide(state.sid, int(f["guide_id"]))
            elif f["kind"] == "EnterCampsite":
                cname = f["campsite_data_id"]
                if cname.startswith("Campsite_") and state.level_id is not None:
                    state.last_campsite_name = cname
                    self.store.record_campsite_activation(state.sid, state.level_id, cname)
            elif f["kind"] in ("InteractObject", "EnterTrigger"):
                wobj = str(f.get("world_object_id") or "")
                if wobj.startswith("Campsite_") and state.level_id is not None and f["kind"] == "InteractObject":
                    state.last_campsite_name = wobj
                    self.store.record_campsite_activation(state.sid, state.level_id, wobj)
                elif wobj.startswith("BP_Retry_") and state.level_id is not None:
                    self.store.record_boss_retry_point(state.sid, state.level_id, wobj)

        trigger_ids = {
            f["world_object_id"]
            for f in facts
            if f["kind"] == "EnterTrigger"
            and f["base_type"] == 7
            and f["typed_hash"] == hex(0x37DDF916)
        }
        if "ETV_Guide_Campsite" in trigger_ids:
            self._send_contents_unlocks(conn, state, [8])

        ruins_unlocks: list[int] = []
        if trigger_ids & {
            "ETV_Northruin_SL_C1EP1_SN040",
            "ETV_Northruin_SL_C1EP1_18",
            "ETV_Northruin_SL_C1EP1_01",
            "ETV_Guide_FlovianFlask_Guide",
        }:
            ruins_unlocks.extend([1, 2, 4, 5, 7, 15, 21])
            if "ETV_Guide_FlovianFlask_Guide" in trigger_ids:
                ruins_unlocks.append(6)
            else:
                story_now = self.store.get_story_state(state.sid)
                if any(g[0] == 1101020401 and bool(g[2]) for g in story_now["goals"]):
                    ruins_unlocks.append(6)
        if "ETV_Guide_Ability_Guide" in trigger_ids:
            ruins_unlocks.extend([1, 2, 4, 5, 6, 7, 9, 15, 21])
        if "ETV_Guide_BossRetry" in trigger_ids:
            ruins_unlocks.append(18)
        if ruins_unlocks:
            self._send_contents_unlocks(conn, state, list(dict.fromkeys(ruins_unlocks)))

        story = self.store.get_story_state(state.sid)
        phase_id = story["current_phase"]
        rule = self.rules.rules_by_phase.get(phase_id)

        if arrived_now and state.level_id != 2001:
            has_enter_goal = rule is not None and any(
                g["cause"].get("command") == 6
                and g["cause"]["params"].get("level_id") == state.level_id
                for g in rule.get("goals", ())
            )
            if not has_enter_goal:
                return {"changed": False, "current_arrival": True}

        if state.arrived_level != state.level_id:
            return {"changed": False, "reason": "awaiting_level_arrival"}

        if self.store.is_cause_consumed(state.sid, jid):
            return {"changed": False, "reason": "duplicate_cause"}

        if (
            rule is None
            or rule["completion_mode"] == "UNSUPPORTED_ZERO_BUSINESS_WRITE_ZERO_NOTICE"
        ):
            return {"changed": False, "reason": "unsupported_phase"}

        if story["current_done"] == 0:
            phase_goals = rule.get(
                "goals", [{"goal_id": rule["goal_id"], "cause": rule["cause"]}]
            )
            done_ids = {int(g[0]) for g in story["goals"] if bool(g[2])}
            matched_gids = [
                int(gspec["goal_id"])
                for gspec in phase_goals
                if int(gspec["goal_id"]) not in done_ids
                and match_cause(gspec["cause"], facts) is not None
            ]
            if not matched_gids:
                return {"changed": False, "reason": "no_match"}
            all_phase_gids = [int(g["goal_id"]) for g in phase_goals]
            goals, phase_done = self.store.commit_goals_complete(
                state.sid, phase_id, matched_gids, jid, all_phase_gids
            )
            self._send_notice(conn, state, GOAL_PROGRESS_NOTICE, encode_goal_notice_body(goals))
            if not phase_done:
                for mgid in matched_gids:
                    self.emit("story_goal_completed", story_line=rule["story_line"], phase_id=phase_id, goal_id=mgid, jid=jid)
                return {"changed": True, "goal_completed": True, "phase_id": phase_id, "goal_id": matched_gids[-1]}
            self.emit(
                "story_phase_completed",
                story_line=rule["story_line"],
                phase_id=phase_id,
                jid=jid,
            )
            clear_unlocks = PHASE_CLEAR_CONTENT_UNLOCKS.get(phase_id)
            if clear_unlocks:
                self._send_contents_unlocks(conn, state, list(clear_unlocks))
            next_story = rule.get("handoff_to_story")
            if next_story is not None:
                next_phase = self.rules.story_starts[int(next_story)]
                if int(rule["story_line"]) != 110102 or state.level_id == 2001:
                    outcome = self._deliver_terminal_handoff(
                        conn,
                        state,
                        from_story=int(rule["story_line"]),
                        from_phase=phase_id,
                        to_story=int(next_story),
                        to_phase=next_phase,
                    )
                    self.emit(
                        "story_handoff_outcome",
                        from_story=rule["story_line"],
                        to_story=next_story,
                        delivery=outcome,
                    )
                    return {"changed": True, "story_handoff": True, "delivery": outcome}
                return {"changed": True, "phase_id": phase_id}
            edge = self.rules.edges_by_ref.get(rule["successor_edge_ref"])
            if edge is not None and edge["enabled"] and edge["guard_ref"] is None:
                child_rule = self.rules.rules_by_phase[edge["to_phase_id"]]
                self._activate_and_notify_child(
                    conn, state, rule["story_line"], phase_id, child_rule
                )
                return {
                    "changed": True,
                    "phase_advanced": True,
                    "phase_id": child_rule["phase_id"],
                }
            return {"changed": True, "phase_id": phase_id}

        # current_done == 1: deliver pending terminal handoff, activate unguarded edge, or check cumulative guard
        next_story = rule.get("handoff_to_story")
        if next_story is not None:
            if int(rule["story_line"]) != 110102 or state.level_id == 2001:
                next_phase = self.rules.story_starts[int(next_story)]
                outcome = self._deliver_terminal_handoff(
                    conn, state,
                    from_story=int(rule["story_line"]), from_phase=phase_id,
                    to_story=int(next_story), to_phase=next_phase,
                )
                self.emit("story_handoff_outcome", from_story=rule["story_line"], to_story=next_story, delivery=outcome)
                return {"changed": True, "story_handoff": True, "delivery": outcome}
            return {"changed": False, "reason": "awaiting_handoff_level"}
        edge = self.rules.edges_by_ref.get(rule["successor_edge_ref"])
        if edge is None or not edge["enabled"]:
            return {"changed": False, "reason": "already_completed"}
        if edge["guard_ref"] is None:
            child_rule = self.rules.rules_by_phase[edge["to_phase_id"]]
            self._activate_and_notify_child(conn, state, rule["story_line"], phase_id, child_rule)
            return {"changed": True, "phase_advanced": True, "phase_id": child_rule["phase_id"]}
        guard = self.rules.guards_by_ref[edge["guard_ref"]]
        keys = guard["keys"]
        matched_keys = [
            k["key"]
            for k in keys
            if match_cause(k["cause"], facts) is not None
        ]
        all_keys = {k["key"] for k in keys}
        if not matched_keys:
            if not self.store.is_guard_satisfied(state.sid, phase_id, all_keys):
                return {"changed": False, "reason": "no_guard_key"}
            guard_ready = True
        else:
            guard_ready = False
            for mk in matched_keys:
                if self.store.commit_guard_hit(state.sid, phase_id, mk, jid, all_keys):
                    guard_ready = True
        if not guard_ready:
            return {"changed": True, "guard_pending": True}
        child_rule = self.rules.rules_by_phase[edge["to_phase_id"]]
        self._activate_and_notify_child(conn, state, rule["story_line"], phase_id, child_rule)
        return {"changed": True, "phase_advanced": True, "phase_id": child_rule["phase_id"]}

    def _send_contents_unlocks(
        self, conn: socket.socket, state: ConnState, content_ids: list[int]
    ) -> list[int]:
        newly_unlocked = self.store.unlock_contents(state.sid, content_ids)
        if not newly_unlocked:
            return []
        self._send(
            conn,
            CONTENTS_UNLOCKED_NOTICE,
            encode_contents_unlocked_body(newly_unlocked),
        )
        if 6 in newly_unlocked:
            changed_items, qslots, qchanged = self.store.ensure_flovian_flask(
                state.sid, self.item_catalog
            )
            if changed_items:
                self._send(
                    conn,
                    ITEM_UPDATE,
                    encode_item_update(
                        changed_items=changed_items,
                        deleted_item_db_ids=[],
                        selector=1,
                    ),
                )
            if qchanged:
                self._send(
                    conn,
                    QUICK_SLOT_UPDATE_RESULT,
                    encode_quick_slot_update_result(result=0, slots=qslots),
                )
        return newly_unlocked

    def _send_battle_item_refill(self, conn: socket.socket, state: ConnState) -> None:
        changed, deleted = self.store.refill_battle_items(state.sid, self.item_catalog)
        if changed or deleted:
            self._send(
                conn,
                ITEM_UPDATE,
                encode_item_update(
                    changed_items=changed,
                    deleted_item_db_ids=deleted,
                    selector=1,
                ),
            )
        self._send(conn, BATTLE_ITEM_USE_SYNC, encode_battle_item_use_sync())

    def _send_notice(
        self, conn: socket.socket, state: ConnState, outer_id: int, body: bytes
    ) -> None:
        try:
            self._send(conn, outer_id, body)
        except Exception:
            state.delivery_uncertain = True
            raise

    def _activate_and_notify_child(
        self,
        conn: socket.socket,
        state: ConnState,
        story_line: int,
        parent_phase: int,
        child_rule: dict[str, Any],
    ) -> None:
        child_phase = child_rule["phase_id"]
        goal_ids = [
            int(g["goal_id"])
            for g in child_rule.get("goals", [{"goal_id": child_rule["goal_id"]}])
        ]
        goals = self.store.commit_activate_child(
            state.sid, story_line, parent_phase, child_phase, goal_ids
        )
        self._send_notice(
            conn,
            state,
            STORY_PHASE_CHANGE,
            encode_phase_notice_body(story_line, child_phase),
        )
        self._send_notice(conn, state, GOAL_PROGRESS_NOTICE, encode_goal_notice_body(goals))
        self.emit("story_phase_activated", story_line=story_line, phase_id=child_phase)

    def _deliver_terminal_handoff(
        self,
        conn: socket.socket,
        state: ConnState,
        *,
        from_story: int = 110102,
        from_phase: int = 110102090,
        to_story: int = 110103,
        to_phase: int = 110103010,
    ) -> str:
        if not self.store.reserve_story_handoff(state.sid, from_story, to_story):
            return "existing"
        to_rule = self.rules.rules_by_phase[to_phase]
        to_goal_ids = [
            int(g["goal_id"])
            for g in to_rule.get("goals", [{"goal_id": to_rule["goal_id"]}])
        ]
        frames_sent = 0
        error_type: str | None = None
        try:
            self._send(
                conn,
                STORY_LINE_COMPLETE,
                encode_terminal_complete_body(from_story, from_phase),
            )
            frames_sent = 1
            self._send(
                conn, STORY_LINE_OPEN, encode_terminal_open_body(to_story, to_phase)
            )
            frames_sent = 2
        except Exception as err:
            error_type = type(err).__name__
            state.delivery_uncertain = True
        finally:
            outcome = self.store.finalize_story_handoff(
                state.sid,
                from_story,
                frames_sent,
                error_type,
                from_phase=from_phase,
                to_story=to_story,
                to_phase=to_phase,
                to_goal_ids=to_goal_ids,
            )
        return outcome
