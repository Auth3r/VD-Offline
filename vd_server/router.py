"""Clean, bloat-free world and story router."""
from dataclasses import dataclass
import json
import os
import socket
from typing import Any, Callable

from vd_server.errors import AmbiguousGameplayEvent, BusinessRejected
from vd_server.rules import (
    BATTLE_PASS, BOSS_RETRY_ACTORS, BOSS_RETRY_BY_NET_ID, CAMPSITE_ACTORS, CAMPSITE_BY_NET_ID,
    FIELD_BOSSES, FINAL_PHASE, LOOT_ACTORS, LOOT_BY_NET_ID, LOOT_OBJECTS, MISSION_BOSSES,
    MISSION_LEVELS, NORMAL_NPCS, PHASE_CLEAR_CONTENT_UNLOCKS,
    RETRY_BOSSES, RETRY_IDS, RIFT_DATA_ID, RIFT_LABEL, STORY_LEVELS, TOWN_ARRIVAL_UNLOCKS,
    StoryRules, match_cause,
)
from vd_server.state import ABILITY_CATALOG, GameStateStore
from vd_server.wire import (
    ABILITY_SLOT_OPEN,
    ABILITY_SLOT_OPEN_RESULT,
    BATTLE_MARKERS,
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
    GOAL_EVENT_ACK,
    GOAL_PROGRESS_NOTICE,
    INSCRIPTION_ENHANCE,
    INSCRIPTION_ENHANCE_RESULT,
    INSCRIPTION_QUERY,
    INSCRIPTION_QUERY_RESULT,
    ITEM_DELETE,
    ITEM_DELETE_RESULT,
    ITEM_MOVE,
    ITEM_MOVE_RESULT,
    ITEM_UPDATE,
    ITEM_USE,
    ITEM_USE_RESULT,
    LEVEL_ENTER,
    LEVEL_ENTER_RESULT,
    MAP_POINT_PACK_SYNC,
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
    MONSTER_KILLED,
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
    encode_ability_pack,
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
    encode_initial_town_result,
    encode_inscription_enhance_result,
    encode_inscription_query_result,
    encode_item_delete_result,
    encode_item_move_result,
    encode_item_update,
    encode_item_use_result,
    encode_map_point_pack_sync,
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
    merge_map_point_pack,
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


ACTIVATED = "Interaction.State.Common.Activated"


def _menu_contents(ids: list[int]) -> list[int]:
    # The demo crashes when opening Battle Pass. Its content ID is 15 (type 12).
    # Keep the earned unlock in storage and the mandatory season pack in Entry.
    return [cid for cid in ids if cid != 15]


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
    pending_mission_level: int | None = None
    pending_camp_receipt: str | None = None
    active_campsite_network_id: int | None = None
    nearby_camp: str | None = None
    last_campsite_name: str | None = None
    active_retry_label: str | None = None  # combat outlives the retry menu
    retry_label: str | None = None
    retry_network_id: int | None = None
    retry_used: bool = False
    awaiting_interaction_name: bool = False
    pending_kill_reports: int = 0

    delivery_uncertain: bool = False

    def clear_retry(self) -> None:
        self.retry_label = None
        self.retry_network_id = None
        self.retry_used = False

    def leave_interactions(self) -> None:
        self.awaiting_interaction_name = False
        self.pending_kill_reports = 0
        self.active_campsite_network_id = None
        self.pending_camp_receipt = None
        self.nearby_camp = None
        self.clear_retry()


def emit_rpc_capture(emit: Callable[..., None], type_id: int, sid: int | None, body: bytes) -> None:
    try:
        emit(
            "rpc_captured",
            type_id=hex(type_id),
            sid=sid,
            body_len=len(body),
            body_hex=body[:2048].hex(),
            truncated=len(body) > 2048,
        )
    except Exception:
        pass


class CleanWorldRouter:
    """Handles world RPCs and main story progression."""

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
        self.item_catalog = store.item_catalog
        self.ability_catalog = ABILITY_CATALOG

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

        if type_id != POSITION_UPDATE and os.environ.get("VD_CAPTURE_RPC") == "1":
            emit_rpc_capture(self.emit, type_id, ctx.get("sid"), body)
        if type_id == ENTER:
            return self._handle_enter(conn, body, ctx)
        if type_id == POSITION_UPDATE and conn not in self.connections:
            parse_position_update(body)
            self._send(conn, POSITION_RESULT, encode_u32_result(POSITION_RESULT, 1))
            self.emit("pre_entry_position_ignored", body_bytes=len(body))
            return {"response_sent": True}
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
                        snap.update(self.store.get_story_state(sid))
                else:
                    edge = self.rules.edges_by_ref.get(cur_rule["successor_edge_ref"])
                    can_advance = bool(edge and edge["enabled"])
                    if can_advance and edge["guard_ref"] is not None:
                        keys = self.rules.guards_by_ref[edge["guard_ref"]]["keys"]
                        can_advance = self.store.is_guard_satisfied(sid, snap["current_phase"], {k["key"] for k in keys})
                    if can_advance:
                        child = self.rules.rules_by_phase[edge["to_phase_id"]]
                        self.store.commit_activate_child(
                            sid, cur_rule["story_line"], snap["current_phase"], child["phase_id"],
                            [int(g["goal_id"]) for g in child["goals"]],
                        )
                        snap.update(self.store.get_story_state(sid))
        # An interrupted goal notice can leave a completed phase without its unlock.
        done_ids = {g[0] for g in snap["goals"] if g[2]}
        missing = [
            cid for phase, ids in PHASE_CLEAR_CONTENT_UNLOCKS.items()
            if all(g["goal_id"] in done_ids for g in self.rules.rules_by_phase[phase]["goals"])
            for cid in ids if cid not in snap["contents"]
        ]
        if missing or 6 in snap["contents"]:
            added, _ = self.store.unlock_contents(sid, missing, restore_flask=6 in snap["contents"])
            snap["contents"].extend(added)
        self.store.ensure_earned_blueprints(sid, done_ids, self.rules)
        # Legacy profiles already advertised four characters at 6 or 8, even
        # when they only contained one shape. Complete that existing migration.
        if 6 in snap["contents"] or 8 in snap["contents"]:
            abilities = self.store.ensure_multi_char_defaults(sid, snap["base_fields"])
        else:
            abilities = self.store.get_ability_slots(sid, snap["base_fields"]["AbilityPack"])
        if 6 not in snap["contents"]:
            self.store.normalize_battle_items(sid, self.item_catalog)
        if any(s[0] == 110109 and s[1] in (1, 2) for s in snap["stories"]) and not any(
            r[0] == RIFT_DATA_ID and r[1] == RIFT_LABEL for r in snap["boss_retry_infos"]
        ):
            self.store.record_boss_retry_point(sid, 1001, RIFT_LABEL, retry_boss_data_id=RIFT_DATA_ID)
            snap["boss_retry_infos"] = self.store.get_boss_retry_points(sid)
        quick_slots = self.store.get_quick_slots(sid)
        complete_guides = self.store.get_complete_guides(sid)
        playable = self.store.playable_characters(sid)
        fellow_comp = self.store.get_fellow_companion(sid, playable)
        perks_by_char = self.store.get_owned_perks_by_char(abilities, self.ability_catalog)
        skill_ids = self.store.get_owned_skill_ids(abilities, self.ability_catalog)
        body_shape_bytes = self.store.get_body_shape_pack_override(sid)
        outfit_color_bytes = self.store.get_outfit_color_slots_override(sid)
        shop_counts = self.store.get_outfit_shop_counts(sid)
        crafting_map = self.store.query_weapon_crafting(sid)
        gesture_presets = self.store.get_gesture_presets(sid)
        bp_missions, bp_rewards = self.store.get_battle_pass_state(sid, season_id=1)
        bp_bytes = encode_battle_pass_pack(
            season_id=1, missions=bp_missions, received_rewards=bp_rewards
        )
        multi_char_active = len(playable) > 1
        reply = build_entry_bytes(
            sid=sid,
            level_id=snap["level_id"],
            base_fields=snap["base_fields"],
            goals=snap["goals"],
            stories=snap["stories"],
            contents_ids=_menu_contents(snap["contents"]),
            campsite_names=snap["campsites"],
            boss_retry_infos=snap.get("boss_retry_infos", ()),
            ability_pack_bytes=encode_ability_pack(abilities),
            quick_slots_bytes=encode_quick_slots_map(quick_slots) if quick_slots or 6 in snap["contents"] else None,
            complete_guides_bytes=(
                encode_complete_guides(complete_guides) if complete_guides else None
            ),
            playable_char_info_bytes=(
                encode_playable_character_type_info(dict.fromkeys(playable, True)) if playable else None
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
                encode_weapon_crafting_pack(self.store.get_weapon_crafting_levels(sid, info=crafting_map))
                if crafting_map
                else None
            ),
            gesture_presets_bytes=encode_gesture_presets_array(gesture_presets),
            battle_pass_pack_bytes=bp_bytes,
        )
        self._send(conn, ENTER_RESULT, reply)
        self._send(conn, SKILL_SYNC, encode_skill_sync(skill_ids))
        self.connections[conn] = ConnState(
            uid=uid,
            sid=sid,
            session=session,
            phase="entry_sent",
            level_id=snap["level_id"],
            epoch=snap["epoch"],
            active_retry_label=snap["active_retry_label"],
        )
        ctx["sid"] = sid
        ctx["level_id"] = None
        self.emit("entry_sent", sid=sid, level_id=snap["level_id"], body_bytes=len(reply),
                  pass_missions=len(bp_missions))
        self.emit("skill_sync_sent", sid=sid, skill_ids=skill_ids)
        return {"response_sent": True}

    def _battle_level_json(self, sid: int, level_id: int) -> bytes:
        if level_id not in CAMP_LOCATIONS:
            return b"{}"
        actors: dict[str, dict[str, Any]] = {}
        for label in self.store.get_campsites(sid):
            info = CAMPSITE_ACTORS.get(label)
            if info and info[0] == level_id:
                actors[info[2]] = {
                    "NetworkID": info[1],
                    "DefaultInteractionState": "Interaction.State.Campsite.Opened",
                }
        for _, label, _, used, _ in self.store.get_boss_retry_points(sid):
            info = BOSS_RETRY_ACTORS.get(label)
            if info and info[0] == level_id:
                actors[info[2]] = {
                    "NetworkID": info[1],
                    "DefaultInteractionState": "Interaction.State.BossRetry.Activated",
                    "RetryCount": int(used),
                    "NextRetryTime": "0001-01-01 00:00:00",
                }
        collected = self.store.get_collected_loot(sid, level_id)
        for label, (level, net_id, name) in LOOT_ACTORS.items():
            if level == level_id:
                actors[name] = {"NetworkID": net_id}
                if label in collected:
                    actors[name]["DefaultInteractionState"] = "Interaction.State.Common.Deactivated"
        return json.dumps(actors, separators=(",", ":")).encode("utf-8")

    def _handle_level_enter(
        self, conn: socket.socket, state: ConnState, body: bytes, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        if state.delivery_uncertain:
            raise ValueError("Previous delivery uncertain; reconnect required")
        level_id = parse_level_enter(body)
        if state.phase == "level_sent" and (
            level_id in MISSION_BOSSES or state.pending_mission_level is not None
        ):
            if state.pending_mission_level != level_id or state.level_id != 2001:
                self._send(conn, LEVEL_ENTER_RESULT, encode_non_town_level_reply(level_id, b"", result=1))
                return {"response_sent": True}
            state.pending_level_target = level_id
            state.pending_return_marker = DEFAULT_SPAWNS[level_id]
            state.pending_mission_level = None
            state.phase = "return_map_sent"
        if state.phase == "entry_sent":
            if level_id != state.level_id:
                raise ValueError("LevelEnter does not match active world level")
            if level_id in CAMP_LOCATIONS or level_id in MISSION_BOSSES:
                marker = DEFAULT_SPAWNS[level_id]
                if level_id in CAMP_LOCATIONS:
                    marker = self.store.get_latest_campsite(state.sid, level_id) or marker
                reply = encode_non_town_level_reply(
                    level_id, marker, battle_json=self._battle_level_json(state.sid, level_id)
                )
            elif level_id == 2001:
                world = self.store.get_world_state(state.sid)
                marker = world["pending_town_marker"]
                if marker is not None:
                    reply = encode_town_level_reply(world["town_baseline_pos"], marker=marker)
                else:
                    pos = self.store.get_latest_town_position(state.sid)
                    if pos is None:
                        reply = encode_initial_town_result(level_id=2001)
                    else:
                        reply = encode_town_level_reply(pos, marker=None)
            else:
                raise ValueError("Unsupported Entry level")
        elif state.phase == "return_map_sent":
            expected_lvl = state.pending_level_target
            if level_id != expected_lvl or state.pending_return_marker is None:
                raise ValueError("Matching LevelEnter required after Map request")
            committed = self.store.commit_level_transition(
                state.sid, state.session, level_id, state.pending_return_marker
            )
            state.level_id = level_id
            state.epoch = committed["epoch"]
            state.active_retry_label = None
            state.arrived_level = None
            marker = state.pending_return_marker
            state.pending_return_marker = None
            state.pending_level_target = None
            state.pending_intra_marker = None
            state.last_campsite_name = None
            if level_id == 2001:
                reply = encode_town_level_reply(committed["town_baseline_pos"], marker=marker)
            else:
                reply = encode_non_town_level_reply(
                    level_id, marker, battle_json=self._battle_level_json(state.sid, level_id)
                )
        elif state.phase == "level_sent":
            if level_id == state.level_id and level_id in CAMP_LOCATIONS and state.pending_intra_marker is None:
                self._send(conn, LEVEL_ENTER_RESULT, encode_non_town_level_reply(level_id, b"", result=1))
                return {"response_sent": True}
            if level_id != state.level_id or state.pending_intra_marker is None:
                raise ValueError("LevelEnter invalid in current connection phase")
            marker = state.pending_intra_marker
            state.pending_intra_marker = None
            state.arrived_level = None
            if level_id == 2001:
                world = self.store.get_world_state(state.sid)
                reply = encode_town_level_reply(world["town_baseline_pos"], marker=marker)
            else:
                reply = encode_non_town_level_reply(
                    level_id, marker, battle_json=self._battle_level_json(state.sid, level_id)
                )
        else:
            raise ValueError("LevelEnter invalid in current connection phase")

        state.leave_interactions()
        if marker in CAMP_LOCATIONS.get(level_id, ()):
            state.last_campsite_name = marker
            state.nearby_camp = marker
        self._send_notice(conn, state, LEVEL_ENTER_RESULT, reply)
        state.phase = "level_sent"
        ctx["level_id"] = level_id
        self.emit("level_sent", sid=state.sid, level_id=level_id, body_bytes=len(reply))
        if level_id == 2001:
            phase_id, current_done = self.store.current_phase_status(state.sid)
            if current_done:
                cur_rule = self.rules.rules_by_phase.get(phase_id)
                if cur_rule is not None and cur_rule.get("handoff_to_story") is not None:
                    next_story = int(cur_rule["handoff_to_story"])
                    if next_story in self.rules.story_starts:
                        next_phase = self.rules.story_starts[next_story]
                        outcome = self._deliver_terminal_handoff(
                            conn,
                            state,
                            from_story=int(cur_rule["story_line"]),
                            from_phase=phase_id,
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
        if state.arrived_level != state.level_id:
            self._send(conn, POSITION_RESULT, encode_u32_result(POSITION_RESULT, 1))
            return {"response_sent": True}
        res = self.store.save_position(state.sid, state.level_id, state.epoch, pos_bytes, session=state.session)
        reply = encode_position_result()
        self._send_notice(conn, state, POSITION_RESULT, reply)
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
        # The client can send the same network id (including 0xffffffff) for
        # different fires. Only the following named event identifies the site.
        receipt_ref = self.store.reserve_campsite_rpc(state.sid, state.level_id, network_id)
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
        state.leave_interactions()
        state.pending_camp_receipt = receipt_ref
        self.emit(
            "campsite_awaiting_name", sid=state.sid, level_id=state.level_id,
            network_id=network_id, body_bytes=len(reply),
        )
        return {"response_sent": True}

    def _sync_map_points(self, conn: socket.socket, state: ConnState) -> None:
        base = self.store.load_base_entry_fields(state.uid, state.sid)
        pack = merge_map_point_pack(
            base["MapPointPack"], self.store.get_campsites(state.sid),
            boss_retry_infos=self.store.get_boss_retry_points(state.sid),
        )
        self._send_notice(conn, state, MAP_POINT_PACK_SYNC, encode_map_point_pack_sync(pack))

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
            result = 0
            if type_id == CAMP_ENTER:
                camp_label = state.nearby_camp or CAMPSITE_BY_NET_ID.get((state.level_id, network_id))
                if (state.arrived_level != state.level_id or not camp_label
                        or state.active_campsite_network_id not in (None, network_id)):
                    result = 1
                elif state.active_campsite_network_id is None:
                    try:
                        updates = self.store.enter_campsite(state.sid, state.level_id, camp_label)
                    except BusinessRejected:
                        result = 1
                    else:
                        self._send_item_update_if_any(conn, updates)
                        state.nearby_camp = camp_label
                        state.active_campsite_network_id = network_id
            elif type_id in (BOSS_RETRY_USE, BOSS_RETRY_LEAVE):
                if network_id != state.retry_network_id or state.retry_label is None:
                    result = 1
                elif type_id == BOSS_RETRY_LEAVE:
                    state.clear_retry()
                elif not state.retry_used:
                    try:
                        self.store.start_retry(state.sid, state.epoch, state.retry_label)
                    except BusinessRejected:
                        result = 1
                    else:
                        state.retry_used = True
                        state.pending_kill_reports = 0
                        state.active_retry_label = state.retry_label
            result_id, event_name = _U32_NETID_RPCS[type_id]
            reply = encode_u32_u32_result(result_id, result, network_id)
            self._send_notice(conn, state, result_id, reply)
            self.emit(event_name, sid=state.sid, level_id=state.level_id, network_id=network_id, result=result, body_bytes=len(reply))
            return {"response_sent": True}
        if type_id == CAMP_REST:
            decode_empty_request(body, CAMP_REST)
            if state.active_campsite_network_id is None or state.nearby_camp is None:
                self._send(conn, CAMP_REST_RESULT, encode_campsite_rest_result(result=1))
                return {"response_sent": True}
            self._send_battle_item_refill(conn, state)
            reply = encode_campsite_rest_result(
                result=0, battle_json=self._battle_level_json(state.sid, state.level_id)
            )
            self._send(conn, CAMP_REST_RESULT, reply)
            self.emit("campsite_rested", sid=state.sid, level_id=state.level_id, body_bytes=len(reply))
            return {"response_sent": True}
        if type_id == CAMP_LEAVE:
            decode_empty_request(body, CAMP_LEAVE)
            result = int(state.active_campsite_network_id is None)
            if not result:
                state.active_campsite_network_id = None
                state.nearby_camp = None
            reply = encode_u32_result(CAMP_LEAVE_RESULT, result)
            self._send(conn, CAMP_LEAVE_RESULT, reply)
            self.emit("campsite_left", sid=state.sid, level_id=state.level_id, body_bytes=len(reply))
            return {"response_sent": True}
        if type_id == BOSS_RETRY_ENTER:
            network_id = decode_u32_request(body, BOSS_RETRY_ENTER)
            count, ticks, result = 0, 0, 1
            retry_label = state.retry_label or BOSS_RETRY_BY_NET_ID.get((state.level_id, network_id))
            if state.retry_network_id in (None, network_id) and retry_label:
                for _, label, _, used, next_ticks in self.store.get_boss_retry_points(state.sid):
                    if label == retry_label:
                        count, ticks, result = used, next_ticks, 0
                        state.retry_label = retry_label
                        state.retry_network_id = network_id
                        break
            reply = encode_boss_retry_enter_result(
                result=result, network_id=network_id, retry_count=count, dt_ticks=ticks
            )
            self._send(conn, BOSS_RETRY_ENTER_RESULT, reply)
            self.emit("boss_retry_entered" if not result else "boss_retry_rejected", sid=state.sid,
                      level_id=state.level_id, network_id=network_id, body_bytes=len(reply))
            return {"response_sent": True}
        if type_id == PLAYER_DEAD:
            dead = decode_player_dead(body)
            if dead["sid"] != state.sid:
                raise ValueError("PlayerDead SID mismatch")
            state.leave_interactions()
            state.pending_intra_marker = None
            if state.active_retry_label:
                self.store.end_retry(state.sid, state.active_retry_label, state.epoch)
                state.active_retry_label = None
            revive = (
                state.last_campsite_name
                or (self.store.get_latest_campsite(state.sid, state.level_id) if state.level_id in CAMP_LOCATIONS else None)
                or DEFAULT_SPAWNS[state.level_id]
            )
            if revive in CAMP_LOCATIONS.get(state.level_id, ()):
                state.nearby_camp = revive
            self._send_battle_item_refill(conn, state)
            reply = encode_player_dead_result(
                result=0,
                revive_map_point=revive,
                battle_json=self._battle_level_json(state.sid, state.level_id),
            )
            self._send_notice(conn, state, PLAYER_DEAD_RESULT, reply)
            self.emit("player_dead_revived", sid=state.sid, level_id=state.level_id, revive=revive, body_bytes=len(reply))
            return {"response_sent": True}
        if type_id == ENTITY_INTERACT:
            network_id, tag = decode_entity_interact(body)
            active = tag == ACTIVATED and state.level_id in CAMP_LOCATIONS and state.arrived_level == state.level_id
            label = LOOT_BY_NET_ID.get((state.level_id, network_id)) if active else None
            state.awaiting_interaction_name = active and label is None
            loot, result = None, 0
            if label:
                try:
                    loot = self.store.collect_loot(state.sid, state.level_id, state.epoch, label)
                except BusinessRejected:
                    result = 1
            reply = encode_entity_interact_result(
                result=result, network_id=network_id, tag=tag, rewards=loot[1] if loot else None
            )
            self._send_notice(conn, state, ENTITY_INTERACT_RESULT, reply)
            if loot:
                self._notify_loot(conn, state, label, 0, loot)
            self.emit("entity_interacted", level_id=state.level_id, network_id=network_id,
                      tag=tag, body_bytes=len(reply))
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
                    result=1,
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
            try:
                moved = self.store.move_item(
                    state.sid, item_db_id, to_storage, amount, self.item_catalog
                )
            except BusinessRejected:
                moved = {"ok": False, "result": 1, "changed": [], "deleted": []}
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
            try:
                opened = self.store.open_ability_slot(
                    state.sid, slot_id, self.ability_catalog, uid=state.uid
                )
            except BusinessRejected:
                self._send(conn, ABILITY_SLOT_OPEN_RESULT, encode_ability_slot_open_result(
                    result=1, character_type=None, slots=None, changed_slot_id=slot_id,
                ))
                return {"response_sent": True}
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
                skill_ids = self.store.get_owned_skill_ids(opened["abilities"], self.ability_catalog)
                self._send(conn, SKILL_SYNC, encode_skill_sync(skill_ids))
            elif opened["ok"] and ref_type == 1:
                perks = self.store.get_owned_perks_by_char(opened["abilities"], self.ability_catalog)
                if perks:
                    self._send(conn, PERK_SYNC, encode_perk_sync(perks))
                # A perk changes capacity, not the number of charges already spent.
                self._send_notice(conn, state, BATTLE_ITEM_USE_SYNC, encode_battle_item_use_sync())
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
            item_id, _ = decode_gesture_use(body)
            try:
                ok, items = self.store.use_gesture(state.sid, item_id)
            except BusinessRejected:
                ok, items = False, []
            self._send_item_update_if_any(conn, items)
            reply = encode_u32_result(GESTURE_USE_RESULT, 0 if ok else 1)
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
            self._send_item_update_if_any(conn, res["changed_items"], res["deleted"])
            if res["color_add"]:
                self._send_notice(conn, state, OUTFIT_COLOR_SLOT_ADD_SYNC,
                                  encode_outfit_color_slot_add_sync(res["color_add"]))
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
            self._send_item_update_if_any(conn, res["changed_items"], res["deleted"])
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
            failed_ids = [did for did in dict.fromkeys(dids) if did not in ok_ids]
            reply = encode_weapon_crafting_red_dot_off_result(
                result=int(bool(failed_ids) and not ok_ids), succeed_ids=ok_ids, failed_ids=failed_ids
            )
            self._send(conn, WEAPON_CRAFTING_RED_DOT_OFF_RESULT, reply)
            return {"response_sent": True}
        if type_id == OUTFIT_UPDATE:
            wear_infos, take_off = decode_outfit_update(body)
            char_type = self._current_char_type(state)
            try:
                changed = self.store.apply_outfit_update(state.sid, char_type, wear_infos, take_off)
            except BusinessRejected as exc:
                self.emit("outfit_update_rejected", char_type=char_type, reason=exc.reason)
                self._send(conn, OUTFIT_UPDATE_RESULT, encode_outfit_update_result(1))
                return {"response_sent": True}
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
            )
            self._send_item_update_if_any(conn, changed)
            reply = encode_outfit_update_result(0)
            self._send(conn, OUTFIT_UPDATE_RESULT, reply)
            return {"response_sent": True}
        if type_id == OUTFIT_OPTION_UPDATE:
            slot, csid, acc = decode_outfit_option_update(body)
            char_type = self._current_char_type(state)
            try:
                changed = self.store.apply_outfit_option_update(state.sid, char_type, slot, csid, acc)
            except BusinessRejected:
                changed = []
            self._send_item_update_if_any(conn, changed)
            reply = encode_outfit_option_update_result(0 if changed else 1)
            self._send(conn, OUTFIT_OPTION_UPDATE_RESULT, reply)
            return {"response_sent": True}
        if type_id == OUTFIT_DYE:
            dye_infos = decode_outfit_dye(body)
            try:
                modified = self.store.apply_outfit_dye(state.sid, dye_infos)
            except BusinessRejected:
                modified = {}
            reply = encode_outfit_dye_result(result=0 if modified else 1, modified_slots=modified)
            self._send(conn, OUTFIT_DYE_RESULT, reply)
            return {"response_sent": True}
        if type_id == OUTFIT_COLOR_SLOT_BUY:
            item_did, hex_colors = decode_outfit_color_slot_buy(body)
            try:
                added, items = self.store.buy_outfit_color_slot(state.sid, item_did, hex_colors)
            except BusinessRejected:
                self._send(conn, OUTFIT_COLOR_SLOT_BUY_RESULT, encode_outfit_color_slot_buy_result(1))
                return {"response_sent": True}
            self._send_item_update_if_any(conn, items)
            self._send_notice(conn, state, OUTFIT_COLOR_SLOT_ADD_SYNC, encode_outfit_color_slot_add_sync(added))
            self._send_notice(conn, state, OUTFIT_COLOR_SLOT_BUY_RESULT, encode_outfit_color_slot_buy_result(0))
            return {"response_sent": True}
        if type_id == OUTFIT_SHOP_BUY:
            did = decode_outfit_shop_buy(body)
            try:
                res = self.store.buy_outfit_shop_item(state.sid, did)
            except BusinessRejected as exc:
                self.emit("shop_buy_rejected", goods_id=did, reason=exc.reason)
                self._send(conn, OUTFIT_SHOP_BUY_RESULT, encode_outfit_shop_buy_result(result=1, data_id=did))
                return {"response_sent": True}
            self._send_item_update_if_any(conn, res["changed_items"], res["deleted"])
            if res["color_add"]:
                self._send_notice(conn, state, OUTFIT_COLOR_SLOT_ADD_SYNC,
                                  encode_outfit_color_slot_add_sync(res["color_add"]))
            reply = encode_outfit_shop_buy_result(result=0, data_id=did)
            self._send_notice(conn, state, OUTFIT_SHOP_BUY_RESULT, reply)
            return {"response_sent": True}
        if type_id == GESTURE_PRESET_UPDATE:
            changed_presets = decode_gesture_preset_update(body)
            try:
                all_presets = self.store.update_gesture_presets(state.sid, changed_presets)
                result = 0
            except BusinessRejected:
                all_presets = self.store.get_gesture_presets(state.sid)
                result = 1
            self.emit(
                "gesture_preset_update",
                sid=state.sid,
                result=result, requested_count=len(changed_presets),
                total=len(all_presets),
            )
            reply = encode_gesture_preset_update_result(result=result, presets=all_presets)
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
            try:
                shapes = self.store.add_body_shapes(state.sid, self._current_char_type(state), adds)
            except BusinessRejected:
                shapes = []
            reply = encode_character_body_shape_slot_add_result(result=0 if shapes else 1, shapes=shapes)
            self._send(conn, CHARACTER_BODY_SHAPE_SLOT_ADD_RESULT, reply)
            return {"response_sent": True}
        if type_id == CHARACTER_BODY_SHAPE_SLOT_UPDATE:
            updates = decode_character_body_shape_slot_update(body)
            try:
                shapes = self.store.update_body_shapes(state.sid, self._current_char_type(state), updates)
            except BusinessRejected:
                shapes = []
            reply = encode_character_body_shape_slot_update_result(result=0 if shapes else 1, shapes=shapes)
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
                result=0 if ins is not None else 1,
                ins_id=ins_id,
                inscription=ins,
                stat_pack_bytes=encode_stat_pack(self.store.get_stat_pack_by_char(state.sid)),
            )
            self._send(conn, INSCRIPTION_ENHANCE_RESULT, reply)
            return {"response_sent": True}
        if type_id == BATTLE_PASS_SEASON_INFO_QUERY:
            season_id = decode_u64_request(body, BATTLE_PASS_SEASON_INFO_QUERY)
            missions, received = self.store.get_battle_pass_state(state.sid, season_id)
            result = 0 if season_id == BATTLE_PASS["season"] else 1
            reply = encode_battle_pass_season_info_query_result(
                result=result,
                season_id=season_id,
                missions=missions,
                received_rewards=received,
            )
            self._send(conn, BATTLE_PASS_SEASON_INFO_QUERY_RESULT, reply)
            self.emit("battle_pass_season_sent", season_id=season_id, result=result,
                      missions=len(missions), received_count=len(received), body_bytes=len(reply))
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
            rc, received = self.store.receive_all_battle_pass_rewards(state.sid, season_id)
            reply = encode_battle_pass_receive_all_rewards_result(
                result=rc, season_id=season_id, received_rewards=received
            )
            self._send(conn, BATTLE_PASS_RECEIVE_ALL_REWARDS_RESULT, reply)
            return {"response_sent": True}
        if type_id == MISSION_MATCHING_START:
            is_solo, mission_id = decode_mission_matching_start(body)
            if not is_solo:
                self._send(conn, MISSION_MATCHING_START_RESULT, encode_u32_result(MISSION_MATCHING_START_RESULT, 213))
                self.emit("mission_matching_rejected_mp", sid=state.sid, mission_id=mission_id)
                return {"response_sent": True}
            target = MISSION_LEVELS.get(mission_id)
            if (target is None or state.level_id != 2001 or state.arrived_level != 2001
                    or state.pending_mission_level is not None
                    or 19 not in self.store.get_story_state(state.sid)["contents"]):
                self._send(conn, MISSION_MATCHING_START_RESULT, encode_u32_result(MISSION_MATCHING_START_RESULT, 1))
                self.emit("mission_matching_rejected", mission_id=mission_id, level_id=state.level_id)
                return {"response_sent": True}
            self._send_notice(conn, state, MISSION_MATCHING_START_RESULT, encode_u32_result(MISSION_MATCHING_START_RESULT, 0))
            self._send_notice(conn, state, MISSION_MATCHING_SYNC, encode_mission_matching_sync(state=2, party_id=""))
            self._send_notice(
                conn, state,
                MISSION_GAME_START,
                encode_mission_game_start(
                    result=0, is_single_play=True, ip="", port=0, mission_id=mission_id
                ),
            )
            state.pending_mission_level = target
            state.pending_intra_marker = None
            self.emit("mission_matching_solo_started", sid=state.sid, mission_id=mission_id)
            return {"response_sent": True}
        if type_id == MISSION_MATCHING_CANCEL:
            decode_empty_request(body, MISSION_MATCHING_CANCEL)
            result = int(state.pending_mission_level is None)
            self._send_notice(conn, state, MISSION_MATCHING_CANCEL_RESULT, encode_u32_result(MISSION_MATCHING_CANCEL_RESULT, result))
            state.pending_mission_level = None
            return {"response_sent": True}
        if type_id == MISSION_LEAVE:
            decode_empty_request(body, MISSION_LEAVE)
            if state.level_id not in MISSION_BOSSES:
                self._send(conn, MISSION_LEAVE_RESULT, encode_u32_u32_result(MISSION_LEAVE_RESULT, 1, state.level_id))
                return {"response_sent": True}
            self._send_notice(conn, state, MISSION_LEAVE_RESULT, encode_u32_u32_result(MISSION_LEAVE_RESULT, 0, 2001))
            state.pending_return_marker = DEFAULT_SPAWNS[2001]
            state.pending_level_target = 2001
            state.phase = "return_map_sent"
            self.emit("mission_return_pending", sid=state.sid, return_level_id=2001)
            return {"response_sent": True}
        raise ValueError(f"Unsupported world RPC {hex(type_id)}")

    def handle_monster_killed(
        self, conn: socket.socket, *, jid: int, body: bytes, ctx: dict[str, Any]
    ) -> bytes:
        state = self.connections.get(conn)
        if state is None or state.phase != "level_sent" or state.delivery_uncertain:
            return encode_monster_killed_result(result=1, rewards=None)
        self._require_state(conn, ctx)
        monster_ref = decode_u32_request(body, MONSTER_KILLED)
        if state.level_id not in (1001, 1002) or state.arrived_level != state.level_id:
            # A network reference alone does not identify an NPC or a reward group.
            if state.level_id in NORMAL_NPCS and state.arrived_level == state.level_id:
                state.pending_kill_reports += 1
            self.emit("monster_reported", jid=jid, level_id=state.level_id, reward_issued=False)
            return encode_monster_killed_result(result=0, rewards=None)
        try:
            changed_items, rewards, unlocked, old_level, new_level = self.store.grant_ruins_drop(
                state.sid, state.epoch, jid
            )
        except BusinessRejected as exc:
            state.pending_kill_reports = 0
            self.emit("monster_drop_rejected", jid=jid, level_id=state.level_id, reason=exc.reason)
            return encode_monster_killed_result(result=1, rewards=None)
        state.pending_kill_reports += 1
        self._send_item_update_if_any(conn, changed_items)
        if unlocked:
            self._send_contents_unlocks(conn, state, (unlocked, None))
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
            monster_ref=monster_ref,
            sid=state.sid,
            level_id=state.level_id,
            rewards=rewards,
            account_level=new_level,
        )
        return encode_monster_killed_result(result=0, rewards=rewards)

    def _current_char_type(self, state: ConnState) -> int:
        owned = self.store.query_owned_character(state.uid)
        if owned is None or owned["sid"] != state.sid:
            raise ValueError("Current Slot missing or belongs to another session")
        return int(owned["character_type"])

    def _notify_loot(self, conn, state, label, jid, loot):
        changed, rewards, unlocked = loot
        self._send_item_update_if_any(conn, changed)
        if unlocked:
            self._send_contents_unlocks(conn, state, (unlocked, None))
        self.emit("loot_collected", level_id=state.level_id, actor_label=label, jid=jid,
                  rewards=rewards, item_reward_issued=bool(rewards))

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
        if state.phase != "level_sent" or state.delivery_uncertain:
            raise ValueError("Map request requires active world")
        point = decode_map_request(body, selector=1)["map_point_utf8"]
        point_str = point.decode("utf-8", errors="strict")
        target_level = map_point_target_level(point_str)
        if state.pending_mission_level is not None:
            if point_str == DEFAULT_SPAWNS[state.pending_mission_level]:
                self._send_notice(conn, state, MAP_RESULT, encode_map_result(
                    result_raw=0, map_point_utf8=point, battle_info_utf8=b"{}", selector=1
                ))
                return {"response_sent": True}
            target_level = None
        if target_level in CAMP_LOCATIONS:
            point_str = BATTLE_MARKERS[point_str.lower()][0]
        is_camp = point_str in CAMP_LOCATIONS.get(target_level, ())
        if (target_level is None or state.level_id in MISSION_BOSSES
                or (is_camp and point_str not in self.store.get_campsites(state.sid))
                or (point_str in RETRY_IDS and not any(
                    label == point_str for _, label, *_ in self.store.get_boss_retry_points(state.sid)
                ))):
            self._send(conn, MAP_RESULT, encode_map_result(
                result_raw=1, map_point_utf8=point, battle_info_utf8=None, selector=1
            ))
            self.emit("map_request_rejected", level_id=state.level_id, target_level=target_level)
            return {"response_sent": True}
        battle_info = b"" if target_level == 2001 else self._battle_level_json(state.sid, target_level)
        reply = encode_map_result(
            result_raw=0, map_point_utf8=point, battle_info_utf8=battle_info, selector=1
        )
        self._send_notice(conn, state, MAP_RESULT, reply)
        state.leave_interactions()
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
        # The native client can finish same-map travel without another LevelEnter.
        if is_camp:
            if point_str != state.last_campsite_name:
                self.store.record_campsite_activation(state.sid, target_level, point_str, require_existing=True)
            state.last_campsite_name = state.nearby_camp = point_str
        self.emit(
            "intra_map_teleport",
            sid=state.sid,
            level_id=state.level_id,
            target=point_str,
            body_bytes=len(reply),
        )
        return {"response_sent": True}

    def handle_goal_events(
        self, conn: socket.socket, *, jid: int, facts: list[dict[str, Any]], state: ConnState
    ) -> dict[str, Any]:
        if state.phase != "level_sent" or state.delivery_uncertain:
            raise BusinessRejected("Goal events require a current level")
        ack = encode_u32_result(GOAL_EVENT_ACK, 0)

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

        kinds = {f["kind"] for f in facts}
        awaiting_name = state.awaiting_interaction_name and "InteractObject" in kinds
        if awaiting_name:
            state.awaiting_interaction_name = False
        reported = state.pending_kill_reports
        # Adjacent reports can be batched into a single typed list. The recorded
        # peer occasionally ends a dialogue between the report and that list.
        if kinds != {"EndDialogue"}:
            state.pending_kill_reports = 0
        arrivals = {f["level_id"] for f in facts if f["kind"] == "EnterLevel"}
        if len(arrivals) > 1:
            raise AmbiguousGameplayEvent("Conflicting arrival levels")
        ignored = None
        if kinds and kinds <= {"AttackBoss", "AvoidMonsterAttack", "ApproachNPC"}:
            ignored = "observed_only"
        elif arrivals and arrivals != {state.level_id}:
            ignored = "wrong_level_arrival"
        elif not arrivals and state.arrived_level != state.level_id:
            ignored = "awaiting_level_arrival"
        elif self.store.is_cause_consumed(state.sid, jid):
            ignored = "duplicate_cause"
        if ignored:
            self._send_notice(conn, state, GOAL_EVENT_ACK, ack)
            return {"changed": False, "reason": ignored}

        if state.level_id in MISSION_BOSSES:
            boss_id = MISSION_BOSSES[state.level_id]
            kills = [f for f in facts if f["kind"] == "EnemyKill" and f["monster_id"] == boss_id]
            if len(kills) > 1:
                raise AmbiguousGameplayEvent("Duplicate mission boss kill")
            changed, items = False, []
            guides = tuple(f["guide_id"] for f in facts if f["kind"] == "CompleteGuide")
            if kills or guides:
                changed, items = self.store.record_mission_events(
                    state.sid, state.level_id, state.epoch, jid, boss_id if kills else None, guides
                )
            if arrivals:
                state.arrived_level = state.level_id
            self._send_notice(conn, state, GOAL_EVENT_ACK, ack)
            if changed:
                self._send_item_update_if_any(conn, items)
                self.emit("mission_boss_killed", level_id=state.level_id, monster_id=boss_id, jid=jid)
            return {"changed": changed, "mission_boss_killed": bool(kills)}

        normal_count = 0
        field_kills = ()
        if reported and "EnemyKill" in kinds and state.level_id in NORMAL_NPCS:
            killed_npcs = [f["monster_id"] for f in facts if f["kind"] == "EnemyKill"]
            if reported == len(killed_npcs):
                normal_count = sum(mid in NORMAL_NPCS[state.level_id] for mid in killed_npcs)
                if not state.active_retry_label:
                    field_kills = tuple(mid for mid in killed_npcs if mid in FIELD_BOSSES[state.level_id])
                    if len(field_kills) != len(set(field_kills)):
                        raise AmbiguousGameplayEvent("Duplicate field boss kill")
            if normal_count == reported and kinds == {"EnemyKill"}:
                _, _, items, *_ = self.store.commit_goal_events(state.sid, jid, normal_count=normal_count)
                self._send_notice(conn, state, GOAL_EVENT_ACK, ack)
                self._send_item_update_if_any(conn, items)
                return {"changed": True, "normal_kills": normal_count}

        # Resolve all potentially ambiguous matches before awarding any part of a mixed frame.
        retry = None
        if state.active_retry_label:
            target = RETRY_BOSSES[state.active_retry_label][1]
            n = sum(f["kind"] == "EnemyKill" and f["monster_id"] == target for f in facts)
            if n > 1:
                raise AmbiguousGameplayEvent("Duplicate retry boss kill")
            if n == 1:
                retry = (state.active_retry_label, state.epoch)
        interactions = [f["world_object_id"] for f in facts if f["kind"] == "InteractObject"] if awaiting_name else []
        if len(interactions) > 1:
            raise AmbiguousGameplayEvent("More than one actor for a single activation")
        camp_names = set()
        guide_ids = []
        trigger_ids = set()
        retry_objects = set()
        for fact in facts:
            if fact["kind"] in ("EnterCampsite", "InteractObject"):
                obj = fact.get("campsite_data_id") or fact.get("world_object_id") or ""
                marker = BATTLE_MARKERS.get(obj.lower())
                if fact["kind"] == "InteractObject" and obj in RETRY_IDS and marker and marker[1] == state.level_id:
                    retry_objects.add(obj)
                if marker and marker[0] in CAMP_LOCATIONS.get(state.level_id, ()):
                    camp_names.add(marker[0])
            elif fact["kind"] == "CompleteGuide":
                guide_ids.append(fact["guide_id"])
            elif (fact["kind"] == "EnterTrigger" and fact["base_type"] == 7
                  and fact["typed_hash"] == hex(0x37DDF916)):
                trigger_ids.add(fact["world_object_id"])
        if len(camp_names) > 1:
            raise AmbiguousGameplayEvent("Conflicting campsite names")
        camp_name = next(iter(camp_names), None)
        camp_visit = None
        if camp_name and (camp_name != state.last_campsite_name or state.pending_camp_receipt):
            camp_visit = (state.level_id, camp_name, state.pending_camp_receipt)
        guide_unlocks = []
        if state.level_id in CAMP_LOCATIONS and "ETV_Guide_Campsite" in trigger_ids:
            guide_unlocks.append(8)
        if state.level_id == 1001 and "ETV_Guide_BossRetry" in trigger_ids:
            guide_unlocks.append(18)
        # Map visibility precedes the BossRetry unlock. Use the same eligibility
        # for story credit and menu binding, including a guide in this frame.
        story = None
        new_retry_points = set()
        if retry_objects:
            story = self.store.get_story_state(state.sid)
            if 18 not in story["contents"] and 18 not in guide_unlocks:
                retry_objects.clear()
            else:
                points = {r[1]: r[2] for r in self.store.get_boss_retry_points(state.sid)}
                if any(s[0] == 110109 and s[1] == 2 for s in story["stories"]):
                    new_retry_points = retry_objects.difference(points, (RIFT_LABEL,))
                retry_objects = {label for label in retry_objects if points.get(label) == 2} | new_retry_points
            phase_id, current_done = story["current_phase"], story["current_done"]
        else:
            phase_id, current_done = self.store.current_phase_status(state.sid)
        rule = self.rules.rules_by_phase.get(phase_id)
        supported = rule and rule["completion_mode"] != "UNSUPPORTED_ZERO_BUSINESS_WRITE_ZERO_NOTICE"
        matched_gids = []
        if supported and not current_done:
            in_scope = rule["cause"]["kind"] == "EnterLevel" or state.level_id == STORY_LEVELS[rule["story_line"]]
            phase_goals = rule["goals"]
            if in_scope and any(g["cause"]["kind"] in kinds for g in phase_goals):
                # A single pending objective needs no scan of completed chapters.
                done_ids = set()
                if len(phase_goals) > 1:
                    if story is None:
                        story = self.store.get_story_state(state.sid)
                    done_ids = {g[0] for g in story["goals"] if g[2]}
                for goal in phase_goals:
                    gid, cause = int(goal["goal_id"]), goal["cause"]
                    if gid in done_ids or cause["kind"] not in kinds:
                        continue
                    if (cause["kind"] == "EnemyKill" and cause["params"]["monster_id"] == RETRY_BOSSES[RIFT_LABEL][1]
                            and (not retry or retry[0] != RIFT_LABEL)):
                        continue
                    if match_cause(cause, facts) is not None:
                        if cause["params"].get("world_object_id") == RIFT_LABEL and RIFT_LABEL not in retry_objects:
                            continue
                        matched_gids.append(gid)

        elif supported and current_done and not rule.get("handoff_to_story"):
            edge = self.rules.edges_by_ref.get(rule["successor_edge_ref"])
            if edge and edge["enabled"] and edge["guard_ref"] is not None:
                keys = self.rules.guards_by_ref[edge["guard_ref"]]["keys"]
                matched_keys = [k["key"] for k in keys if match_cause(k["cause"], facts) is not None]
        pickup = None
        if interactions and interactions[0] in LOOT_OBJECTS:
            pickup = (state.level_id, state.epoch, interactions[0])
        loot = None
        camp_created = False
        added_guides = []
        if matched_gids or pickup or retry or normal_count or field_kills or camp_visit or guide_ids or guide_unlocks:
            all_phase_gids = ()
            killed = list(field_kills)
            if matched_gids:
                all_phase_gids = [int(g["goal_id"]) for g in phase_goals]
                for goal in phase_goals:
                    if goal["goal_id"] in matched_gids and goal["cause"]["kind"] == "EnemyKill":
                        killed.append(goal["cause"]["params"]["monster_id"])
            goals, phase_done, items, loot, milestone, camp_created, added_guides = self.store.commit_goal_events(
                state.sid, jid, phase_id=phase_id if matched_gids else None, goal_ids=matched_gids,
                phase_goal_ids=all_phase_gids, killed=tuple(dict.fromkeys(killed)),
                retry=retry, pickup=pickup, normal_count=normal_count,
                camp=camp_visit, guide_ids=tuple(guide_ids), guide_unlocks=tuple(guide_unlocks),
            )
            if retry:
                state.active_retry_label = None
                state.clear_retry()
                self.emit("retry_boss_killed", jid=jid, level_id=state.level_id, label=retry[0])
        # A rejected pickup must not acknowledge a successful story or inventory
        # change. Keep the client's ACK first on the wire, before any notice.
        self._send_notice(conn, state, GOAL_EVENT_ACK, ack)
        if arrivals:
            if state.level_id == 2001 and state.arrived_level != 2001:
                self._send_contents_unlocks(conn, state, self.store.unlock_contents(state.sid, list(TOWN_ARRIVAL_UNLOCKS)))
            state.arrived_level = state.level_id
            state.pending_intra_marker = None
        if camp_name:
            state.pending_intra_marker = None
            if camp_visit:
                state.pending_camp_receipt = None
                state.active_campsite_network_id = None
                state.last_campsite_name = camp_name
            state.nearby_camp = camp_name

        map_changed = camp_created
        for f in facts:
            if f["kind"] == "InteractObject" and f.get("world_object_id") in RETRY_IDS:
                wobj = f["world_object_id"]
                if map_point_target_level(wobj) != state.level_id:
                    continue
                if state.retry_label != wobj:
                    state.clear_retry()
                if wobj not in retry_objects:
                    continue
                if wobj in new_retry_points:
                    self.store.record_boss_retry_point(state.sid, state.level_id, wobj)
                    new_retry_points.remove(wobj)
                    map_changed = True
                state.retry_label = wobj
            elif f["kind"] == "LeaveTrigger" and f["world_object_id"] == state.retry_label:
                state.clear_retry()

        # The 110109 handoff sends both the new camp and the rift in one pack.
        if map_changed and not (
            supported and rule.get("handoff_to_story") == 110109
            and (current_done or (matched_gids and phase_done))
        ):
            self._sync_map_points(conn, state)
        if camp_created:
            self.emit("campsite_activated", level_id=state.level_id, campsite_name=camp_name)

        for cid in added_guides:
            self._send_contents_unlocks(conn, state, ([cid], None))

        if loot is not None:
            self._notify_loot(conn, state, pickup[2], jid, loot)
        if not matched_gids and (retry or normal_count or field_kills):
            self._send_item_update_if_any(conn, items)
            if retry:
                return {"changed": True, "retry_boss_killed": True}
            if field_kills:
                self.emit("field_boss_killed", jid=jid, level_id=state.level_id, monster_ids=field_kills)
                return {"changed": True, "field_boss_killed": True}
        if not supported:
            return {"changed": False, "reason": "unsupported_phase"}

        if not current_done:
            if not in_scope:
                return {"changed": False, "reason": "wrong_story_level"}
            if not matched_gids:
                return {"changed": False, "reason": "no_match"}
            self._send_notice(conn, state, GOAL_PROGRESS_NOTICE, encode_goal_notice_body(goals))
            self._send_item_update_if_any(conn, items)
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
            if phase_id == FINAL_PHASE:
                self._send_notice(
                    conn, state, STORY_LINE_COMPLETE, encode_terminal_complete_body(rule["story_line"], phase_id)
                )
                return {"changed": True, "phase_id": phase_id}
            if milestone is not None:
                self._send_contents_unlocks(conn, state, milestone)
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
        if edge is None or not edge["enabled"]:
            return {"changed": False, "reason": "already_completed"}
        if edge["guard_ref"] is None:
            child_rule = self.rules.rules_by_phase[edge["to_phase_id"]]
            self._activate_and_notify_child(conn, state, rule["story_line"], phase_id, child_rule)
            return {"changed": True, "phase_advanced": True, "phase_id": child_rule["phase_id"]}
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
        self, conn: socket.socket, state: ConnState, committed: tuple
    ) -> list[int]:
        newly_unlocked, flask = committed
        if not newly_unlocked:
            return []
        visible = _menu_contents(newly_unlocked)
        if visible:
            self._send_notice(conn, state, CONTENTS_UNLOCKED_NOTICE, encode_contents_unlocked_body(visible))
        if flask is not None:
            changed_items, qslots, qchanged = flask
            self._send_item_update_if_any(conn, changed_items)
            if qchanged:
                self._send_notice(conn, state, QUICK_SLOT_UPDATE_RESULT,
                                  encode_quick_slot_update_result(result=0, slots=qslots))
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
        if outcome == "sent" and to_story == 110109:
            # The rift starts ServerLocked. Publish it before the first interaction.
            self.store.record_boss_retry_point(state.sid, 1001, RIFT_LABEL, retry_boss_data_id=RIFT_DATA_ID)
            self._sync_map_points(conn, state)
        return outcome
