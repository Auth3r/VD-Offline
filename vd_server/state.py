"""Clean, fast SQLite game state store with one-time seeding from existing e5 saves."""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
import struct
import time
from pathlib import Path
from typing import Any

from toz_entry_codec import fresh_local_fields  # noqa: E402
from vd_server.wire import (
    BATTLE_ITEM,
    ITEM_ABILITY_POINT,
    ITEM_BASE,
    ITEM_FLOVIAN_FLASK,
    OUTFIT_ITEM,
    STORAGE_INVENTORY,
    STORAGE_WAREHOUSE,
    decode_ability_pack,
    decode_character_body_shape_pack,
    decode_entry_story_prefix,
    decode_item_query_result,
    decode_outfit_color_slot_pack,
    encode_ability_pack,
    encode_character_body_shape,
    encode_character_body_shape_pack,
    encode_item_query_result,
    encode_outfit_color_slot_pack,
    encode_slot,
    expand_local_body_shape,
    parse_create,
    parse_slot_settings,
)

VD_DDL = (
    """CREATE TABLE IF NOT EXISTS vd_world_state (
        sid INTEGER PRIMARY KEY,
        uid TEXT NOT NULL,
        level_id INTEGER NOT NULL,
        epoch INTEGER NOT NULL,
        pending_town_marker TEXT,
        town_baseline_pos BLOB NOT NULL,
        town_baseline_rev INTEGER NOT NULL,
        updated_utc TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS vd_story_state (
        sid INTEGER PRIMARY KEY,
        story_line INTEGER NOT NULL,
        current_phase INTEGER NOT NULL,
        current_done INTEGER NOT NULL,
        goals_json TEXT NOT NULL,
        stories_json TEXT NOT NULL,
        contents_json TEXT NOT NULL,
        updated_utc TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS vd_story_guard_hits (
        sid INTEGER NOT NULL,
        phase_id INTEGER NOT NULL,
        guard_key TEXT NOT NULL,
        journal_event_id INTEGER NOT NULL,
        PRIMARY KEY (sid, phase_id, guard_key)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_consumed_causes (
        sid INTEGER NOT NULL,
        journal_event_id INTEGER NOT NULL,
        kind TEXT NOT NULL,
        PRIMARY KEY (sid, journal_event_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_campsite_activations (
        sid INTEGER NOT NULL,
        level_id INTEGER NOT NULL,
        campsite_name TEXT NOT NULL,
        created_utc TEXT NOT NULL,
        PRIMARY KEY (sid, level_id, campsite_name)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_campsite_rpcs (
        receipt_ref TEXT PRIMARY KEY,
        sid INTEGER NOT NULL,
        level_id INTEGER NOT NULL,
        campsite_name TEXT NOT NULL,
        network_id INTEGER NOT NULL,
        outcome TEXT NOT NULL CHECK(outcome IN ('uncertain', 'sent')),
        error_type TEXT,
        created_utc TEXT NOT NULL,
        outcome_utc TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS vd_story_handoffs (
        sid INTEGER NOT NULL,
        from_story INTEGER NOT NULL,
        to_story INTEGER NOT NULL,
        frames_sent INTEGER NOT NULL CHECK(frames_sent BETWEEN 0 AND 2),
        outcome TEXT NOT NULL CHECK(outcome IN ('uncertain', 'sent')),
        error_type TEXT,
        created_utc TEXT NOT NULL,
        outcome_utc TEXT,
        PRIMARY KEY (sid, from_story)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_inventory_items (
        sid INTEGER NOT NULL,
        item_db_id INTEGER NOT NULL,
        type_id INTEGER NOT NULL,
        storage_type INTEGER NOT NULL,
        data_id INTEGER NOT NULL,
        amount INTEGER NOT NULL,
        create_date_raw64 INTEGER NOT NULL,
        update_date_raw64 INTEGER NOT NULL,
        extra_json TEXT,
        PRIMARY KEY (sid, item_db_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_inventory_seeded (
        sid INTEGER PRIMARY KEY,
        seeded_utc TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS vd_ability_slots (
        sid INTEGER NOT NULL,
        character_type INTEGER NOT NULL,
        slot_id INTEGER NOT NULL,
        create_date_raw64 INTEGER NOT NULL,
        PRIMARY KEY (sid, character_type, slot_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_quick_slots (
        sid INTEGER NOT NULL,
        slot_idx INTEGER NOT NULL,
        item_data_id INTEGER NOT NULL,
        PRIMARY KEY (sid, slot_idx)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_complete_guides (
        sid INTEGER NOT NULL,
        guide_id INTEGER NOT NULL,
        PRIMARY KEY (sid, guide_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_fellow_state (
        sid INTEGER PRIMARY KEY,
        companion_type INTEGER NOT NULL,
        updated_utc TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS vd_weapon_crafting (
        sid INTEGER NOT NULL,
        crafting_data_id INTEGER NOT NULL,
        has_red_dot INTEGER NOT NULL,
        crafted_db_ids_json TEXT NOT NULL,
        upgrade_level INTEGER NOT NULL,
        character_type INTEGER NOT NULL,
        PRIMARY KEY (sid, crafting_data_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_outfit_color_slots (
        sid INTEGER NOT NULL,
        data_id INTEGER NOT NULL,
        color_slot_id INTEGER NOT NULL,
        hex_colors_json TEXT NOT NULL,
        PRIMARY KEY (sid, data_id, color_slot_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_outfit_shop (
        sid INTEGER NOT NULL,
        data_id INTEGER NOT NULL,
        buy_count INTEGER NOT NULL,
        PRIMARY KEY (sid, data_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_gesture_presets (
        sid INTEGER NOT NULL,
        preset_id INTEGER NOT NULL,
        name TEXT,
        slots_json TEXT NOT NULL,
        PRIMARY KEY (sid, preset_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_body_shapes (
        sid INTEGER NOT NULL,
        shape_id INTEGER NOT NULL,
        style_type INTEGER NOT NULL,
        limited_character_type INTEGER NOT NULL,
        tag TEXT,
        skin_color_data_id INTEGER NOT NULL,
        options_json TEXT NOT NULL,
        PRIMARY KEY (sid, shape_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_body_shape_usages (
        sid INTEGER NOT NULL,
        character_type INTEGER NOT NULL,
        shape_id INTEGER NOT NULL,
        PRIMARY KEY (sid, character_type)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_item_seq (
        sid INTEGER PRIMARY KEY,
        next_db_id INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS vd_base_entry_fields (
        sid INTEGER PRIMARY KEY,
        uid TEXT NOT NULL,
        fields_json TEXT NOT NULL,
        updated_utc TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS vd_inscriptions (
        sid INTEGER NOT NULL,
        ins_id INTEGER NOT NULL,
        enhance INTEGER NOT NULL,
        equip_slot INTEGER NOT NULL,
        PRIMARY KEY (sid, ins_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_battle_pass_missions (
        sid INTEGER NOT NULL,
        season_id INTEGER NOT NULL,
        mission_id INTEGER NOT NULL,
        count INTEGER NOT NULL,
        PRIMARY KEY (sid, season_id, mission_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_battle_pass_rewards (
        sid INTEGER NOT NULL,
        season_id INTEGER NOT NULL,
        reward_id INTEGER NOT NULL,
        received_utc TEXT NOT NULL,
        PRIMARY KEY (sid, season_id, reward_id)
    )""",
    """CREATE TABLE IF NOT EXISTS vd_boss_retry_points (
        sid INTEGER NOT NULL,
        level_id INTEGER NOT NULL,
        actor_label TEXT NOT NULL,
        retry_boss_data_id INTEGER NOT NULL,
        state INTEGER NOT NULL,
        retry_count INTEGER NOT NULL,
        next_retry_ticks INTEGER NOT NULL,
        PRIMARY KEY (sid, actor_label)
    )""",
    """CREATE TABLE IF NOT EXISTS local_characters (
        sid INTEGER PRIMARY KEY AUTOINCREMENT,
        local_uid TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        character_type INTEGER NOT NULL,
        body_shape BLOB NOT NULL,
        request_sha256 TEXT NOT NULL,
        slot BLOB NOT NULL,
        created_utc TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS fw2_heads (
        sid INTEGER PRIMARY KEY,
        uid TEXT NOT NULL,
        session TEXT NOT NULL,
        level INTEGER NOT NULL,
        epoch INTEGER NOT NULL,
        slot_sha TEXT NOT NULL,
        entry_sha TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS fw2_positions (
        sid INTEGER NOT NULL,
        level_id INTEGER NOT NULL,
        epoch INTEGER NOT NULL,
        position BLOB NOT NULL CHECK(length(position)=12),
        revision INTEGER NOT NULL,
        PRIMARY KEY (sid, level_id, epoch)
    )""",
)

BASE_CHAR_STATS: dict[int, dict[int, int]] = {
    1: {1: 100, 2: 100, 3: 50, 4: 50, 5: 0, 6: 0, 7: 0, 8: 10, 9: 50, 10: 600, 11: 0, 12: 0, 15: 1},
    2: {1: 100, 2: 100, 3: 50, 4: 50, 5: 0, 6: 0, 7: 0, 8: 10, 9: 50, 10: 600, 11: 0, 12: 0, 15: 1},
    3: {1: 100, 2: 100, 3: 50, 4: 50, 5: 0, 6: 0, 7: 0, 8: 10, 9: 50, 10: 600, 11: 0, 12: 400, 15: 1},
    4: {1: 100, 2: 100, 3: 50, 4: 50, 5: 0, 6: 0, 7: 0, 8: 10, 9: 50, 10: 600, 11: 0, 12: 0, 15: 1},
}

DEFAULT_CHAR_ABILITIES: dict[int, tuple[int, ...]] = {
    1: (10000, 10400),
    2: (20000, 20400),
    3: (30000, 30500),
    4: (40000, 40400, 40500),
}

DEFAULT_CHAR_WEAPONS: dict[int, tuple[tuple[int, int, dict[int, str]], ...]] = {
    1: ((1, 10201001, {1: "8E8E8EFF", 2: "868686FF", 3: "513A2CFF"}),),
    2: (
        (1, 10201003, {1: "888888FF", 2: "3A2B27FF", 3: "6B6039FF"}),
        (2, 10202001, {1: "888888FF", 2: "6B6039FF", 3: "3A2B27FF"}),
    ),
    3: ((1, 10201005, {1: "24211BFF", 2: "B0B3B5FF", 3: "9D7F53FF"}),),
    4: ((1, 10201007, {1: "43413FFF", 2: "4E4E4EFF", 3: "1F160EFF"}),),
}

_FALLBACK_BODY_OPTIONS: dict[int, int] = {
    1: 67, 2: 0, 4: 0, 5: 10, 6: 25, 7: 25, 8: 25, 9: 25, 10: 25, 11: 25, 12: 25, 13: 25,
}


ITEM_TYPE_BASE = "ItemBaseInfo"
ITEM_TYPE_BATTLE = "BattleItemInfo"
ITEM_TYPE_OUTFIT = "OutfitItemInfo"
_TYPE_STR_TO_ID = {
    ITEM_TYPE_BASE: ITEM_BASE,
    ITEM_TYPE_BATTLE: BATTLE_ITEM,
    ITEM_TYPE_OUTFIT: OUTFIT_ITEM,
}
_TYPE_ID_TO_STR = {
    ITEM_BASE: ITEM_TYPE_BASE,
    BATTLE_ITEM: ITEM_TYPE_BATTLE,
    OUTFIT_ITEM: ITEM_TYPE_OUTFIT,
}


def _item_type_id(data_id: int, catalog: dict[str, dict[str, Any]]) -> int:
    cat = int(catalog.get(str(int(data_id)), {}).get("category", 0))
    if cat == 1:
        return BATTLE_ITEM
    if cat == 4:
        return OUTFIT_ITEM
    return ITEM_BASE


def _default_outfit_extra(*, slot: int = 0, char_type: int = 0, equip_ts: int = 0) -> dict[str, Any]:
    return {
        "slot_raw32": int(slot),
        "equip_character_type_raw32": int(char_type),
        "color_slot_id_raw32": 0,
        "accessory_states": [],
        "equip_datetime_raw64": int(equip_ts),
    }


def _now_toz_ticks() -> int:
    return int((time.time() + 62135596800) * 10_000_000)


def _row_to_item_dict(row: tuple[Any, ...]) -> dict[str, Any]:
    (
        item_db_id,
        type_id,
        storage_type,
        data_id,
        amount,
        create_raw64,
        update_raw64,
        extra_json,
    ) = row
    item: dict[str, Any] = {
        "type": _TYPE_ID_TO_STR[int(type_id)],
        "item_db_id": int(item_db_id),
        "storage_type_raw32": int(storage_type),
        "data_id": int(data_id),
        "amount": int(amount),
        "create_date_raw64": int(create_raw64),
        "update_date_raw64": int(update_raw64),
    }
    if extra_json is not None:
        extra = json.loads(extra_json)
        if "accessory_states" in extra and extra["accessory_states"] is not None:
            extra["accessory_states"] = [
                (int(k), int(v)) for k, v in extra["accessory_states"]
            ]
        item.update(extra)
    return item


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _table_exists(db: sqlite3.Connection, name: str) -> bool:
    return (
        db.execute(
            "SELECT 1 FROM main.sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
        is not None
    )


class GameStateStore:
    """Direct, single-connection-per-DB runtime store. Zero audit replay."""

    def __init__(self, profile_dir: Path, *, track_sql: bool = False):
        self.profile_dir = Path(profile_dir).resolve(strict=False)
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self.char_path = self.profile_dir / "characters.sqlite3"
        self.journal_path = self.profile_dir / "gameplay-events.sqlite3"

        self.db = sqlite3.connect(str(self.char_path), timeout=10, isolation_level=None)
        self.jdb = sqlite3.connect(str(self.journal_path), timeout=10, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.jdb.execute("PRAGMA journal_mode=WAL")
        self.jdb.execute("PRAGMA synchronous=FULL")
        self.jdb.execute("PRAGMA busy_timeout=5000")

        self.sql_counts: Counter[str] = Counter()
        if track_sql:
            self.db.set_trace_callback(self._trace_sql)
            self.jdb.set_trace_callback(self._trace_sql)

        self._base_fields_cache: dict[int, dict[str, bytes]] = {}
        self.ensure_schema()

    def _trace_sql(self, statement: str) -> None:
        stripped = statement.lstrip()
        if stripped:
            verb = stripped.split(None, 1)[0].upper()
            self.sql_counts[verb] += 1

    def close(self) -> None:
        try:
            self.db.close()
        finally:
            self.jdb.close()

    @contextmanager
    def _write_tx(self):
        if self.db.in_transaction:
            raise RuntimeError("Nested character write transaction")
        for attempt in range(4):
            try:
                self.db.execute("BEGIN IMMEDIATE")
                break
            except sqlite3.OperationalError as err:
                if "locked" not in str(err).lower() and "busy" not in str(err).lower():
                    raise
                if attempt == 3:
                    raise
                time.sleep(0.05 * (attempt + 1))
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def ensure_schema(self) -> None:
        with self._write_tx():
            for ddl in VD_DDL:
                self.db.execute(ddl)
        self.jdb.execute(
            """CREATE TABLE IF NOT EXISTS gameplay_intake (
                id INTEGER PRIMARY KEY, time_utc TEXT NOT NULL, local_uid TEXT NOT NULL,
                local_session TEXT NOT NULL, message_type INTEGER NOT NULL,
                body BLOB NOT NULL, body_sha256 TEXT NOT NULL)"""
        )

    def query_owned_character(self, uid: int) -> dict[str, Any] | None:
        if type(uid) is not int or uid < 0:
            raise ValueError("Explicit integer UID required")
        rows = self.db.execute(
            "SELECT sid, slot, name, character_type FROM local_characters WHERE local_uid=?",
            (str(uid),),
        ).fetchall()
        if not rows:
            return None
        if len(rows) != 1:
            raise ValueError("Multiple characters per UID unsupported")
        sid, slot, name, char_type = rows[0]
        model = parse_slot_settings(slot)
        if model["sid"] != sid or model["name"] != name or model["character_type"] != char_type:
            raise ValueError("Character slot metadata mismatch")
        return {
            "sid": sid,
            "slot": slot,
            "name": name,
            "character_type": char_type,
        }

    def require_owned_sid(self, uid: int, sid: int) -> dict[str, Any]:
        if type(sid) is not int or sid <= 0:
            raise ValueError("Positive integer SID required")
        owned = self.query_owned_character(uid)
        if owned is None or owned["sid"] != sid:
            raise ValueError("SID does not belong to authenticated UID")
        return owned

    def normalize_battle_items(
        self, sid: int, catalog: dict[str, dict[str, Any]]
    ) -> None:
        rows = self.db.execute(
            "SELECT item_db_id, data_id FROM vd_inventory_items WHERE sid=? AND type_id=?",
            (sid, ITEM_BASE),
        ).fetchall()
        to_upgrade = [
            int(db_id)
            for db_id, data_id in rows
            if _item_type_id(int(data_id), catalog) == BATTLE_ITEM
        ]
        if not to_upgrade:
            return
        with self._write_tx():
            self.db.executemany(
                "UPDATE vd_inventory_items SET type_id=? WHERE sid=? AND item_db_id=? AND type_id=?",
                [(BATTLE_ITEM, sid, db_id, ITEM_BASE) for db_id in to_upgrade],
            )

    def query_owned_inventory(
        self,
        uid: int,
        sid: int,
        item_catalog: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        self.require_owned_sid(uid, sid)
        if item_catalog is not None:
            self.normalize_battle_items(sid, item_catalog)
        rows = self.db.execute(
            "SELECT item_db_id, type_id, storage_type, data_id, amount, "
            "create_date_raw64, update_date_raw64, extra_json "
            "FROM vd_inventory_items WHERE sid=? ORDER BY item_db_id",
            (sid,),
        ).fetchall()
        seeded = self.db.execute(
            "SELECT 1 FROM vd_inventory_seeded WHERE sid=?", (sid,)
        ).fetchone()
        if rows or seeded is not None:
            items = [_row_to_item_dict(r) for r in rows]
            response = encode_item_query_result(
                sid=sid, result_raw32=0, items=items, selector=1
            )
            return {"response": response, "items_count": len(items)}
        if not _table_exists(self.db, "local_inventory_snapshots"):
            response = encode_item_query_result(
                sid=sid, result_raw32=0, items=[], selector=1
            )
            return {"response": response, "items_count": 0}
        row = self.db.execute(
            "SELECT response FROM local_inventory_snapshots WHERE sid=?", (sid,)
        ).fetchone()
        if row is None:
            raise ValueError("Saved inventory snapshot missing")
        response = row[0]
        decoded = decode_item_query_result(response, selector=1)
        if decoded["sid"] != sid or decoded["result_raw32"] != 0 or decoded["items"] is None:
            raise ValueError("Invalid saved inventory snapshot")
        return {"response": response, "items_count": len(decoded["items"])}

    def load_base_entry_fields(self, uid: int, sid: int) -> dict[str, bytes]:
        cached = self._base_fields_cache.get(sid)
        if cached is not None:
            return cached
        row = self.db.execute(
            "SELECT uid, fields_json FROM vd_base_entry_fields WHERE sid=?", (sid,)
        ).fetchone()
        if row is None and _table_exists(self.db, "map10_unlocks"):
            row = self.db.execute(
                "SELECT uid, reviewed_fields FROM map10_unlocks WHERE sid=?", (sid,)
            ).fetchone()
        if row is None or row[0] != str(uid):
            raise ValueError("Base Entry fields missing or owner mismatch")
        raw = json.loads(row[1])
        if type(raw) is not dict or len(raw) != 22:
            raise ValueError("Incomplete base Entry fields")
        fields = {k: bytes.fromhex(v) for k, v in raw.items()}
        self._base_fields_cache[sid] = fields
        return fields

    def _seed_if_needed(self, uid: int, sid: int) -> None:
        if self.db.execute("SELECT 1 FROM vd_world_state WHERE sid=?", (sid,)).fetchone():
            return
        head_row = self.db.execute(
            "SELECT uid, level, epoch FROM fw2_heads WHERE sid=?", (sid,)
        ).fetchone()
        if head_row is None or head_row[0] != str(uid):
            raise ValueError("Missing or mismatched fw2_heads seed row")
        level_id, epoch = int(head_row[1]), int(head_row[2])

        pos_row = self.db.execute(
            "SELECT level_id, position, revision FROM local_character_positions WHERE sid=?",
            (sid,),
        ).fetchone()
        if pos_row is None or pos_row[0] != 2001 or len(pos_row[1]) != 12:
            raise ValueError("Missing Town baseline position")
        town_baseline_pos, town_baseline_rev = pos_row[1], int(pos_row[2])

        # Select current story leaf from existing independent_story_activity
        activities = self.db.execute(
            "SELECT activity_id, phase_id, predecessor_activity_ref "
            "FROM independent_story_activity WHERE story_line=110102 ORDER BY phase_id"
        ).fetchall()
        if not activities:
            raise ValueError("Missing independent_story_activity seed rows")
        preds = {r[2] for r in activities if r[2] is not None}
        leaves = [r for r in activities if r[0] not in preds]
        leaf_id, leaf_phase, _ = leaves[-1] if leaves else activities[-1]

        ver_row = self.db.execute(
            "SELECT state, done, guard_refs, entry_after_bytes "
            "FROM independent_story_activity_version "
            "WHERE activity_id=? ORDER BY version DESC LIMIT 1",
            (leaf_id,),
        ).fetchone()
        if ver_row is None:
            raise ValueError("Missing story activity version seed row")
        ver_state, ver_done, ver_guard_refs, entry_after = ver_row
        prefix = decode_entry_story_prefix(entry_after, sid=sid, level_id=2001)
        goals = [[int(g), int(c), bool(d), int(e)] for g, c, d, e in prefix["goals"]]
        stories = [[int(s), int(st), int(p)] for s, st, p in prefix["stories"]]

        contents = [3, 10, 11, 12]
        unlock_rows = self.db.execute(
            "SELECT content_id FROM local_town_menu_unlocks WHERE sid=? ORDER BY content_id",
            (sid,),
        ).fetchall()
        for (cid,) in unlock_rows:
            if cid not in contents:
                contents.append(int(cid))

        now = _now()
        if ver_state == "guarded" and ver_guard_refs:
            for item in json.loads(ver_guard_refs):
                self.db.execute(
                    "INSERT OR IGNORE INTO vd_story_guard_hits(sid, phase_id, guard_key, journal_event_id) "
                    "VALUES (?, ?, ?, ?)",
                    (sid, leaf_phase, str(item["key"]), int(item["journal_event_id"])),
                )

        for (jid,) in self.db.execute(
            "SELECT transition_cause_journal_event_id FROM independent_story_activity_version "
            "WHERE transition_cause_journal_event_id IS NOT NULL"
        ):
            self.db.execute(
                "INSERT OR IGNORE INTO vd_consumed_causes(sid, journal_event_id, kind) VALUES (?, ?, ?)",
                (sid, int(jid), "story_seed"),
            )

        if _table_exists(self.db, "independent_campsite_activations"):
            for r_sid, r_lvl, r_name, r_utc in self.db.execute(
                "SELECT sid, level_id, campsite_name, created_utc "
                "FROM independent_campsite_activations WHERE sid=?",
                (sid,),
            ):
                self.db.execute(
                    "INSERT OR IGNORE INTO vd_campsite_activations(sid, level_id, campsite_name, created_utc) "
                    "VALUES (?, ?, ?, ?)",
                    (r_sid, r_lvl, r_name, r_utc),
                )

        pending_marker: str | None = None
        if level_id == 2001 and not self.db.execute(
            "SELECT 1 FROM fw2_positions WHERE sid=? AND level_id=2001", (sid,)
        ).fetchone():
            for (rec_json,) in self.db.execute(
                "SELECT record FROM fw2_intents WHERE sid=? AND status='protocol_level_committed' ORDER BY rowid DESC",
                (sid,),
            ):
                rec = json.loads(rec_json)
                if rec.get("target_level") == 2001 and "return_source" in rec:
                    pending_marker = rec["return_source"].get("map_point")
                    break

        seed_story_line = 110102
        seed_phase = int(leaf_phase)
        seed_done = int(ver_done)
        if _table_exists(self.db, "independent_story_handoffs"):
            hoff = self.db.execute(
                "SELECT from_story, frames_sent, outcome, error_type, created_utc, outcome_utc "
                "FROM independent_story_handoffs WHERE sid=? AND from_story=110102",
                (sid,),
            ).fetchone()
            if hoff is not None:
                self.db.execute(
                    "INSERT OR IGNORE INTO vd_story_handoffs"
                    "(sid, from_story, to_story, frames_sent, outcome, error_type, created_utc, outcome_utc) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (sid, hoff[0], 110103, hoff[1], hoff[2], hoff[3], hoff[4], hoff[5]),
                )
                if hoff[2] == "sent":
                    stories = [
                        [110102, 2, 110102090] if s[0] == 110102 else s
                        for s in stories
                    ]
                    if all(s[0] != 110103 for s in stories):
                        stories.append([110103, 1, 110103010])
                    if all(g[0] != 1101030101 for g in goals):
                        goals.append([1101030101, 0, False, 0])
                    seed_story_line = 110103
                    seed_phase = 110103010
                    seed_done = 0

        self.db.execute(
            "INSERT INTO vd_world_state(sid, uid, level_id, epoch, pending_town_marker, "
            "town_baseline_pos, town_baseline_rev, updated_utc) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                sid,
                str(uid),
                level_id,
                epoch,
                pending_marker,
                town_baseline_pos,
                town_baseline_rev,
                now,
            ),
        )
        self.db.execute(
            "INSERT INTO vd_story_state(sid, story_line, current_phase, current_done, "
            "goals_json, stories_json, contents_json, updated_utc) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                sid,
                seed_story_line,
                seed_phase,
                seed_done,
                json.dumps(goals, separators=(",", ":")),
                json.dumps(stories, separators=(",", ":")),
                json.dumps(contents, separators=(",", ":")),
                now,
            ),
        )

    def begin_entry_session(self, uid: int, sid: int, session: str) -> dict[str, Any]:
        """Atomically advance epoch on Entry and return full Entry/Level snapshot."""
        self.require_owned_sid(uid, sid)
        base_fields = self.load_base_entry_fields(uid, sid)
        with self._write_tx():
            self._seed_if_needed(uid, sid)
            wrow = self.db.execute(
                "SELECT level_id, epoch, pending_town_marker, town_baseline_pos "
                "FROM vd_world_state WHERE sid=?",
                (sid,),
            ).fetchone()
            level_id, epoch, pending_marker, town_baseline_pos = wrow
            new_epoch = epoch + 1
            now = _now()
            self.db.execute(
                "UPDATE vd_world_state SET epoch=?, updated_utc=? WHERE sid=?",
                (new_epoch, now, sid),
            )
            self.db.execute(
                "UPDATE fw2_heads SET session=?, epoch=? WHERE sid=?",
                (session, new_epoch, sid),
            )
            srow = self.db.execute(
                "SELECT current_phase, current_done, goals_json, stories_json, contents_json "
                "FROM vd_story_state WHERE sid=?",
                (sid,),
            ).fetchone()
            camps = [
                r[0]
                for r in self.db.execute(
                    "SELECT campsite_name FROM vd_campsite_activations WHERE sid=? ORDER BY level_id, campsite_name",
                    (sid,),
                ).fetchall()
            ]
            boss_retries = [
                (int(r[0]), str(r[1]), int(r[2]), int(r[3]), int(r[4]))
                for r in self.db.execute(
                    "SELECT retry_boss_data_id, actor_label, state, retry_count, next_retry_ticks "
                    "FROM vd_boss_retry_points WHERE sid=? ORDER BY level_id, actor_label",
                    (sid,),
                ).fetchall()
            ]
        return {
            "sid": sid,
            "uid": uid,
            "level_id": int(level_id),
            "epoch": new_epoch,
            "pending_town_marker": pending_marker,
            "town_baseline_pos": town_baseline_pos,
            "base_fields": base_fields,
            "current_phase": int(srow[0]),
            "current_done": int(srow[1]),
            "goals": [tuple(g) for g in json.loads(srow[2])],
            "stories": [tuple(s) for s in json.loads(srow[3])],
            "contents": list(json.loads(srow[4])),
            "campsites": camps,
            "boss_retry_infos": boss_retries,
        }

    def get_world_state(self, sid: int) -> dict[str, Any]:
        row = self.db.execute(
            "SELECT level_id, epoch, pending_town_marker, town_baseline_pos, town_baseline_rev "
            "FROM vd_world_state WHERE sid=?",
            (sid,),
        ).fetchone()
        if row is None:
            raise ValueError("World state missing for sid")
        return {
            "level_id": int(row[0]),
            "epoch": int(row[1]),
            "pending_town_marker": row[2],
            "town_baseline_pos": row[3],
            "town_baseline_rev": int(row[4]),
        }

    def get_latest_town_position(self, sid: int) -> bytes:
        row = self.db.execute(
            "SELECT position FROM fw2_positions WHERE sid=? AND level_id=2001 ORDER BY epoch DESC LIMIT 1",
            (sid,),
        ).fetchone()
        if row is not None:
            return row[0]
        return self.db.execute(
            "SELECT town_baseline_pos FROM vd_world_state WHERE sid=?", (sid,)
        ).fetchone()[0]

    def get_story_state(self, sid: int) -> dict[str, Any]:
        row = self.db.execute(
            "SELECT story_line, current_phase, current_done, goals_json, stories_json, contents_json "
            "FROM vd_story_state WHERE sid=?",
            (sid,),
        ).fetchone()
        if row is None:
            raise ValueError("Story state missing for sid")
        return {
            "story_line": int(row[0]),
            "current_phase": int(row[1]),
            "current_done": int(row[2]),
            "goals": [tuple(g) for g in json.loads(row[3])],
            "stories": [tuple(s) for s in json.loads(row[4])],
            "contents": list(json.loads(row[5])),
        }

    def commit_level_transition(
        self, sid: int, session: str, target_level: int, marker: str | None = None
    ) -> dict[str, Any]:
        lvl = int(target_level)
        pending = marker if lvl == 2001 else None
        with self._write_tx():
            wrow = self.db.execute(
                "SELECT epoch, town_baseline_pos FROM vd_world_state WHERE sid=?",
                (sid,),
            ).fetchone()
            new_epoch = int(wrow[0]) + 1
            now = _now()
            self.db.execute(
                "UPDATE vd_world_state SET level_id=?, epoch=?, pending_town_marker=?, updated_utc=? WHERE sid=?",
                (lvl, new_epoch, pending, now, sid),
            )
            self.db.execute(
                "UPDATE fw2_heads SET session=?, level=?, epoch=? WHERE sid=?",
                (session, lvl, new_epoch, sid),
            )
        return {"level_id": lvl, "epoch": new_epoch, "town_baseline_pos": wrow[1]}

    def commit_town_return(self, sid: int, session: str, marker: str) -> dict[str, Any]:
        return self.commit_level_transition(sid, session, 2001, marker)

    def save_position(self, sid: int, level_id: int, epoch: int, pos_bytes: bytes) -> dict[str, Any]:
        with self._write_tx():
            old = self.db.execute(
                "SELECT position, revision FROM fw2_positions WHERE sid=? AND level_id=? AND epoch=?",
                (sid, level_id, epoch),
            ).fetchone()
            changed = old is None or old[0] != pos_bytes
            revision = 1 if old is None else int(old[1]) + int(changed)
            if changed:
                self.db.execute(
                    "INSERT INTO fw2_positions(sid, level_id, epoch, position, revision) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(sid, level_id, epoch) DO UPDATE SET position=excluded.position, revision=excluded.revision",
                    (sid, level_id, epoch, pos_bytes, revision),
                )
            if level_id == 2001:
                self.db.execute(
                    "UPDATE vd_world_state SET pending_town_marker=NULL, updated_utc=? "
                    "WHERE sid=? AND pending_town_marker IS NOT NULL",
                    (_now(), sid),
                )
        return {"revision": revision, "changed": changed}

    def append_gameplay_intake(
        self, *, uid: int, session: str, outer_id: int, body: bytes
    ) -> int:
        body_sha = hashlib.sha256(body).hexdigest()
        now = _now()
        self.jdb.execute("BEGIN IMMEDIATE")
        try:
            cur = self.jdb.execute(
                "INSERT INTO gameplay_intake(time_utc, local_uid, local_session, message_type, body, body_sha256) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (now, str(uid), session, outer_id, body, body_sha),
            )
            jid = int(cur.lastrowid)
            self.jdb.execute("COMMIT")
            return jid
        except BaseException:
            if self.jdb.in_transaction:
                self.jdb.execute("ROLLBACK")
            raise

    def is_cause_consumed(self, sid: int, jid: int) -> bool:
        return (
            self.db.execute(
                "SELECT 1 FROM vd_consumed_causes WHERE sid=? AND journal_event_id=?",
                (sid, jid),
            ).fetchone()
            is not None
        )

    def unlock_contents(self, sid: int, content_ids: list[int]) -> list[int]:
        targets = [int(cid) for cid in content_ids if int(cid) > 0]
        if not targets:
            return []
        with self._write_tx():
            row = self.db.execute(
                "SELECT contents_json FROM vd_story_state WHERE sid=?", (sid,)
            ).fetchone()
            if row is None:
                return []
            contents = list(json.loads(row[0]))
            existing = set(contents)
            added: list[int] = []
            for cid in targets:
                if cid not in existing:
                    contents.append(cid)
                    existing.add(cid)
                    added.append(cid)
            if not added:
                return []
            self.db.execute(
                "UPDATE vd_story_state SET contents_json=?, updated_utc=? WHERE sid=?",
                (json.dumps(contents, separators=(",", ":")), _now(), sid),
            )
            return added

    def unlock_content_8(self, sid: int) -> bool:
        return bool(self.unlock_contents(sid, [8]))

    def commit_goals_complete(
        self,
        sid: int,
        phase_id: int,
        goal_ids: list[int] | tuple[int, ...],
        jid: int,
        phase_goal_ids: list[int] | tuple[int, ...],
    ) -> tuple[list[tuple[int, int, bool, int]], bool]:
        """Atomically mark one or more active goals completed within a single transaction."""
        targets = [int(g) for g in dict.fromkeys(int(x) for x in goal_ids)]
        if not targets:
            raise ValueError("No goal IDs provided for completion")
        with self._write_tx():
            row = self.db.execute(
                "SELECT current_phase, current_done, goals_json FROM vd_story_state WHERE sid=?",
                (sid,),
            ).fetchone()
            if row is None or int(row[0]) != phase_id or int(row[1]) != 0:
                raise ValueError("Current phase is not pending completion")
            goals = [list(g) for g in json.loads(row[2])]
            by_id = {int(g[0]): g for g in goals}
            for gid in targets:
                g = by_id.get(gid)
                if g is None:
                    raise ValueError("Active goal missing from story state")
                g[1] = 1
                g[2] = True
            done_set = {int(g[0]) for g in goals if bool(g[2])}
            all_done = all(int(gid) in done_set for gid in phase_goal_ids)
            for gid in targets:
                self.db.execute(
                    "INSERT OR IGNORE INTO vd_consumed_causes(sid, journal_event_id, kind) VALUES (?, ?, ?)",
                    (sid, jid, f"complete_{phase_id}_{gid}"),
                )
            self.db.execute(
                "UPDATE vd_story_state SET current_done=?, goals_json=?, updated_utc=? WHERE sid=?",
                (1 if all_done else 0, json.dumps(goals, separators=(",", ":")), _now(), sid),
            )
            return [tuple(g) for g in goals], all_done

    def commit_goal_complete(
        self,
        sid: int,
        phase_id: int,
        goal_id: int,
        jid: int,
        phase_goal_ids: list[int] | tuple[int, ...],
    ) -> tuple[list[tuple[int, int, bool, int]], bool]:
        return self.commit_goals_complete(sid, phase_id, (goal_id,), jid, phase_goal_ids)

    def commit_phase_complete(
        self, sid: int, phase_id: int, goal_id: int, jid: int
    ) -> list[tuple[int, int, bool, int]]:
        goals, _ = self.commit_goal_complete(sid, phase_id, goal_id, jid, (goal_id,))
        return goals

    def is_guard_satisfied(self, sid: int, phase_id: int, all_keys: set[str]) -> bool:
        hits = {
            r[0]
            for r in self.db.execute(
                "SELECT guard_key FROM vd_story_guard_hits WHERE sid=? AND phase_id=?",
                (sid, phase_id),
            ).fetchall()
        }
        return bool(all_keys) and all_keys <= hits

    def commit_guard_hit(
        self, sid: int, phase_id: int, guard_key: str, jid: int, all_keys: set[str]
    ) -> bool:
        if not all_keys or guard_key not in all_keys:
            raise ValueError("Invalid guard key")
        with self._write_tx():
            srow = self.db.execute(
                "SELECT current_phase, current_done FROM vd_story_state WHERE sid=?",
                (sid,),
            ).fetchone()
            if srow is None or int(srow[0]) != phase_id or int(srow[1]) != 1:
                raise ValueError("Guard requires completed active parent phase")
            self.db.execute(
                "INSERT OR IGNORE INTO vd_consumed_causes(sid, journal_event_id, kind) VALUES (?, ?, ?)",
                (sid, jid, f"guard_{phase_id}_{guard_key}"),
            )
            self.db.execute(
                "INSERT OR IGNORE INTO vd_story_guard_hits(sid, phase_id, guard_key, journal_event_id) "
                "VALUES (?, ?, ?, ?)",
                (sid, phase_id, guard_key, jid),
            )
            hits = {
                r[0]
                for r in self.db.execute(
                    "SELECT guard_key FROM vd_story_guard_hits WHERE sid=? AND phase_id=?",
                    (sid, phase_id),
                ).fetchall()
            }
            return bool(all_keys) and all_keys <= hits

    def commit_activate_child(
        self,
        sid: int,
        story_line: int,
        parent_phase: int,
        child_phase: int,
        child_goal_ids: int | list[int] | tuple[int, ...],
    ) -> list[tuple[int, int, bool, int]]:
        goal_list = [int(child_goal_ids)] if type(child_goal_ids) is int else [int(x) for x in child_goal_ids]
        with self._write_tx():
            row = self.db.execute(
                "SELECT current_phase, current_done, goals_json, stories_json "
                "FROM vd_story_state WHERE sid=?",
                (sid,),
            ).fetchone()
            if row is None or int(row[0]) != parent_phase or int(row[1]) != 1:
                raise ValueError("Parent phase must be completed before activating child")
            goals = [list(g) for g in json.loads(row[2])]
            stories = [list(s) for s in json.loads(row[3])]
            for gid in goal_list:
                if any(g[0] == gid for g in goals):
                    raise ValueError("Child goal already active")
                goals.append([gid, 0, False, 0])
            stories = [
                [story_line, 1, child_phase] if s[0] == story_line else s for s in stories
            ]
            self.db.execute(
                "UPDATE vd_story_state SET story_line=?, current_phase=?, current_done=0, "
                "goals_json=?, stories_json=?, updated_utc=? WHERE sid=?",
                (
                    story_line,
                    child_phase,
                    json.dumps(goals, separators=(",", ":")),
                    json.dumps(stories, separators=(",", ":")),
                    _now(),
                    sid,
                ),
            )
            return [tuple(g) for g in goals]

    def reserve_story_handoff(self, sid: int, from_story: int = 110102, to_story: int = 110103) -> bool:
        with self._write_tx():
            existing = self.db.execute(
                "SELECT frames_sent, outcome FROM vd_story_handoffs WHERE sid=? AND from_story=?",
                (sid, from_story),
            ).fetchone()
            if existing is not None:
                if existing[1] == "sent" or int(existing[0] or 0) > 0:
                    return False
                self.db.execute(
                    "UPDATE vd_story_handoffs SET to_story=?, frames_sent=0, outcome='uncertain', "
                    "error_type=NULL, outcome_utc=NULL WHERE sid=? AND from_story=?",
                    (to_story, sid, from_story),
                )
                return True
            self.db.execute(
                "INSERT INTO vd_story_handoffs(sid, from_story, to_story, frames_sent, outcome, "
                "error_type, created_utc, outcome_utc) VALUES (?, ?, ?, 0, 'uncertain', NULL, ?, NULL)",
                (sid, from_story, to_story, _now()),
            )
            return True

    def _advance_story_handoff_in_tx(
        self,
        sid: int,
        from_story: int,
        *,
        from_phase: int,
        to_story: int,
        to_phase: int,
        to_goal_ids: list[int] | tuple[int, ...],
        now: str,
    ) -> bool:
        row = self.db.execute(
            "SELECT story_line, current_phase, current_done, goals_json, stories_json "
            "FROM vd_story_state WHERE sid=?",
            (sid,),
        ).fetchone()
        if (
            row is None
            or int(row[0]) != int(from_story)
            or int(row[1]) != int(from_phase)
            or int(row[2]) != 1
        ):
            return False
        goals = [list(g) for g in json.loads(row[3])]
        stories = [list(s) for s in json.loads(row[4])]
        stories = [
            [int(from_story), 2, int(from_phase)] if s[0] == int(from_story) else s
            for s in stories
        ]
        if all(s[0] != int(to_story) for s in stories):
            stories.append([int(to_story), 1, int(to_phase)])
        for gid in to_goal_ids:
            if all(g[0] != int(gid) for g in goals):
                goals.append([int(gid), 0, False, 0])
        self.db.execute(
            "UPDATE vd_story_state SET story_line=?, current_phase=?, current_done=0, "
            "goals_json=?, stories_json=?, updated_utc=? WHERE sid=?",
            (
                int(to_story),
                int(to_phase),
                json.dumps(goals, separators=(",", ":")),
                json.dumps(stories, separators=(",", ":")),
                now,
                sid,
            ),
        )
        return True

    def reconcile_story_handoff_on_entry(
        self,
        sid: int,
        from_story: int,
        *,
        from_phase: int,
        to_story: int,
        to_phase: int,
        to_goal_ids: list[int] | tuple[int, ...],
    ) -> bool:
        """Advance story state for a completed terminal phase during Entry without
        fabricating sent handoff frames or resending uncertain partial deliveries."""
        now = _now()
        with self._write_tx():
            existing = self.db.execute(
                "SELECT frames_sent, outcome, to_story FROM vd_story_handoffs "
                "WHERE sid=? AND from_story=?",
                (sid, from_story),
            ).fetchone()
            if existing is not None and int(existing[2]) != int(to_story):
                return False
            advanced = self._advance_story_handoff_in_tx(
                sid,
                from_story,
                from_phase=from_phase,
                to_story=to_story,
                to_phase=to_phase,
                to_goal_ids=to_goal_ids,
                now=now,
            )
            if not advanced:
                return False
            if existing is None:
                self.db.execute(
                    "INSERT INTO vd_story_handoffs(sid, from_story, to_story, frames_sent, outcome, "
                    "error_type, created_utc, outcome_utc) VALUES (?, ?, ?, 0, 'uncertain', 'entry_reconciled', ?, ?)",
                    (sid, from_story, to_story, now, now),
                )
            elif existing[1] == "uncertain" and int(existing[0] or 0) == 0:
                self.db.execute(
                    "UPDATE vd_story_handoffs SET error_type='entry_reconciled', outcome_utc=? "
                    "WHERE sid=? AND from_story=? AND to_story=? AND outcome='uncertain' AND frames_sent=0",
                    (now, sid, from_story, to_story),
                )
            # For uncertain + frames_sent > 0 (e.g. frames_sent == 1), preserve the original
            # delivery audit row intact while allowing Entry to sync the reconciled story state.
            return True

    def finalize_story_handoff(
        self,
        sid: int,
        from_story: int,
        frames_sent: int,
        error_type: str | None,
        *,
        from_phase: int = 110102090,
        to_story: int = 110103,
        to_phase: int = 110103010,
        to_goal_ids: list[int] | tuple[int, ...] = (1101030101,),
    ) -> str:
        outcome = "sent" if frames_sent == 2 else "uncertain"
        now = _now()
        with self._write_tx():
            self.db.execute(
                "UPDATE vd_story_handoffs SET frames_sent=?, outcome=?, error_type=?, outcome_utc=? "
                "WHERE sid=? AND from_story=? AND to_story=? AND outcome!='sent'",
                (frames_sent, outcome, error_type, now, sid, from_story, to_story),
            )
            if outcome == "sent":
                self._advance_story_handoff_in_tx(
                    sid,
                    from_story,
                    from_phase=from_phase,
                    to_story=to_story,
                    to_phase=to_phase,
                    to_goal_ids=to_goal_ids,
                    now=now,
                )
        return outcome

    def reserve_campsite_rpc(
        self, sid: int, level_id: int, campsite_name: str, network_id: int
    ) -> str:
        import uuid

        receipt_ref = uuid.uuid4().hex
        now = _now()
        with self._write_tx():
            self.db.execute(
                "INSERT INTO vd_campsite_rpcs(receipt_ref, sid, level_id, campsite_name, "
                "network_id, outcome, error_type, created_utc, outcome_utc) "
                "VALUES (?, ?, ?, ?, ?, 'uncertain', NULL, ?, NULL)",
                (receipt_ref, sid, level_id, campsite_name, network_id, now),
            )
            self.db.execute(
                "DELETE FROM vd_campsite_activations WHERE sid=? AND level_id=? AND campsite_name=?",
                (sid, level_id, campsite_name),
            )
            self.db.execute(
                "INSERT INTO vd_campsite_activations(sid, level_id, campsite_name, created_utc) "
                "VALUES (?, ?, ?, ?)",
                (sid, level_id, campsite_name, now),
            )
        return receipt_ref

    def finalize_campsite_rpc(
        self, receipt_ref: str, sent: bool, error_type: str | None = None
    ) -> str:
        outcome = "sent" if sent else "uncertain"
        with self._write_tx():
            self.db.execute(
                "UPDATE vd_campsite_rpcs SET outcome=?, error_type=?, outcome_utc=? WHERE receipt_ref=?",
                (outcome, None if sent else (error_type or "send_not_confirmed"), _now(), receipt_ref),
            )
        return outcome

    def record_campsite_activation(self, sid: int, level_id: int, campsite_name: str) -> None:
        with self._write_tx():
            self.db.execute(
                "DELETE FROM vd_campsite_activations WHERE sid=? AND level_id=? AND campsite_name=?",
                (sid, level_id, campsite_name),
            )
            self.db.execute(
                "INSERT INTO vd_campsite_activations(sid, level_id, campsite_name, created_utc) "
                "VALUES (?, ?, ?, ?)",
                (sid, level_id, campsite_name, _now()),
            )

    def get_latest_campsite(self, sid: int, level_id: int) -> str | None:
        row = self.db.execute(
            "SELECT campsite_name FROM vd_campsite_activations "
            "WHERE sid=? AND level_id=? ORDER BY rowid DESC LIMIT 1",
            (sid, level_id),
        ).fetchone()
        return None if row is None else str(row[0])

    def _seed_inventory_if_needed(self, sid: int) -> None:
        if self.db.execute(
            "SELECT 1 FROM vd_inventory_seeded WHERE sid=?", (sid,)
        ).fetchone() is not None:
            return
        existing = self.db.execute(
            "SELECT 1 FROM vd_inventory_items WHERE sid=? LIMIT 1", (sid,)
        ).fetchone()
        if existing is not None:
            self.db.execute(
                "INSERT OR IGNORE INTO vd_inventory_seeded(sid, seeded_utc) VALUES (?, ?)",
                (sid, _now()),
            )
            return
        if not _table_exists(self.db, "local_inventory_snapshots"):
            self.db.execute(
                "INSERT OR IGNORE INTO vd_inventory_seeded(sid, seeded_utc) VALUES (?, ?)",
                (sid, _now()),
            )
            return
        row = self.db.execute(
            "SELECT response FROM local_inventory_snapshots WHERE sid=?", (sid,)
        ).fetchone()
        if row is None:
            self.db.execute(
                "INSERT OR IGNORE INTO vd_inventory_seeded(sid, seeded_utc) VALUES (?, ?)",
                (sid, _now()),
            )
            return
        decoded = decode_item_query_result(row[0], selector=1)
        if decoded["sid"] != sid or decoded["result_raw32"] != 0 or decoded["items"] is None:
            raise ValueError(f"Invalid inventory snapshot for sid={sid}")
        for item in decoded["items"]:
            type_name = str(item["type"])
            type_id = _TYPE_STR_TO_ID[type_name]
            extra_json: str | None = None
            if type_id == OUTFIT_ITEM:
                extra = {
                    "slot_raw32": int(item["slot_raw32"]),
                    "equip_character_type_raw32": int(item["equip_character_type_raw32"]),
                    "color_slot_id_raw32": int(item["color_slot_id_raw32"]),
                    "accessory_states": [
                        [int(k), int(v)] for k, v in item["accessory_states"]
                    ],
                    "equip_datetime_raw64": int(item["equip_datetime_raw64"]),
                }
                extra_json = json.dumps(extra, separators=(",", ":"))
            self.db.execute(
                "INSERT INTO vd_inventory_items("
                "sid, item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    sid,
                    int(item["item_db_id"]),
                    type_id,
                    int(item["storage_type_raw32"]),
                    int(item["data_id"]),
                    int(item["amount"]),
                    int(item["create_date_raw64"]),
                    int(item["update_date_raw64"]),
                    extra_json,
                ),
            )
        self.db.execute(
            "INSERT OR IGNORE INTO vd_inventory_seeded(sid, seeded_utc) VALUES (?, ?)",
            (sid, _now()),
        )

    def _next_item_db_id(self, sid: int) -> int:
        row = self.db.execute(
            "SELECT COALESCE(MAX(item_db_id), 0) FROM vd_inventory_items WHERE sid=?",
            (sid,),
        ).fetchone()
        seq_row = self.db.execute(
            "SELECT next_db_id FROM vd_item_seq WHERE sid=?", (sid,)
        ).fetchone()
        next_id = max(int(row[0]) + 1, 1 if seq_row is None else int(seq_row[0]))
        self.db.execute(
            "INSERT INTO vd_item_seq(sid, next_db_id) VALUES (?, ?) "
            "ON CONFLICT(sid) DO UPDATE SET next_db_id=excluded.next_db_id",
            (sid, next_id + 1),
        )
        return next_id

    def grant_items(
        self,
        sid: int,
        grants: list[tuple[int, int]],
        catalog: dict[str, dict[str, Any]],
        storage_type: int = STORAGE_INVENTORY,
    ) -> tuple[list[dict[str, Any]], dict[int, dict[int, int]]]:
        now = _now_toz_ticks()
        changed_by_id: dict[int, dict[str, Any]] = {}
        rewards_group: dict[int, int] = {}
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            for raw_data_id, raw_amount in grants:
                data_id = int(raw_data_id)
                remaining = int(raw_amount)
                if remaining <= 0:
                    raise ValueError("Grant amount must be positive")
                meta = catalog.get(str(data_id), {})
                max_amt = int(meta.get("max_amount", 9999))
                if max_amt <= 0:
                    max_amt = 1
                if storage_type == STORAGE_WAREHOUSE:
                    max_amt = int(meta.get("max_storage_amount", max_amt))
                    if max_amt <= 0:
                        raise ValueError("Item cannot be placed in warehouse")
                target_type = _item_type_id(data_id, catalog)
                existing_rows = self.db.execute(
                    "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                    "create_date_raw64, update_date_raw64, extra_json "
                    "FROM vd_inventory_items "
                    "WHERE sid=? AND storage_type=? AND data_id=? AND type_id=? AND amount<? "
                    "ORDER BY item_db_id",
                    (sid, storage_type, data_id, target_type, max_amt),
                ).fetchall()
                for row in existing_rows:
                    if remaining <= 0:
                        break
                    db_id = int(row[0])
                    cur_amt = int(row[4])
                    delta = min(remaining, max_amt - cur_amt)
                    if delta <= 0:
                        continue
                    new_amt = cur_amt + delta
                    self.db.execute(
                        "UPDATE vd_inventory_items SET amount=?, update_date_raw64=? "
                        "WHERE sid=? AND item_db_id=?",
                        (new_amt, now, sid, db_id),
                    )
                    item = _row_to_item_dict(row)
                    item["amount"] = new_amt
                    item["update_date_raw64"] = now
                    changed_by_id[db_id] = item
                    remaining -= delta
                while remaining > 0:
                    inv_count = int(
                        self.db.execute(
                            "SELECT COUNT(*) FROM vd_inventory_items WHERE sid=?",
                            (sid,),
                        ).fetchone()[0]
                    )
                    if inv_count >= 1024:
                        raise ValueError("Inventory capacity limit exceeded (MAX_ENTRIES=1024)")
                    chunk = min(remaining, max_amt)
                    db_id = self._next_item_db_id(sid)
                    extra = _default_outfit_extra() if target_type == OUTFIT_ITEM else None
                    extra_str = None if extra is None else json.dumps(extra, separators=(",", ":"))
                    self.db.execute(
                        "INSERT INTO vd_inventory_items("
                        "sid, item_db_id, type_id, storage_type, data_id, amount, "
                        "create_date_raw64, update_date_raw64, extra_json) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (sid, db_id, target_type, storage_type, data_id, chunk, now, now, extra_str),
                    )
                    entry = {
                        "type": _TYPE_ID_TO_STR[target_type],
                        "item_db_id": db_id,
                        "storage_type_raw32": storage_type,
                        "data_id": data_id,
                        "amount": chunk,
                        "create_date_raw64": now,
                        "update_date_raw64": now,
                    }
                    if extra is not None:
                        entry.update(extra)
                    changed_by_id[db_id] = entry
                    remaining -= chunk
                rewards_group[data_id] = rewards_group.get(data_id, 0) + int(raw_amount)
        rewards = {storage_type: rewards_group} if rewards_group else {}
        return list(changed_by_id.values()), rewards

    def consume_item(
        self, sid: int, item_db_id: int, amount: int
    ) -> dict[str, Any] | None:
        if item_db_id < 0 or item_db_id >= (1 << 63):
            return None
        now = _now_toz_ticks()
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            row = self.db.execute(
                "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json "
                "FROM vd_inventory_items WHERE sid=? AND item_db_id=?",
                (sid, item_db_id),
            ).fetchone()
            if row is None:
                return None
            type_id = int(row[1])
            storage_type = int(row[2])
            data_id = int(row[3])
            cur_amt = int(row[4])
            if (
                amount <= 0
                or cur_amt < amount
                or storage_type != STORAGE_INVENTORY
                or type_id == OUTFIT_ITEM
            ):
                return {
                    "ok": False,
                    "result": 1,
                    "item_data_id": data_id,
                    "changed": [],
                    "deleted": [],
                }
            new_amt = cur_amt - amount
            if new_amt == 0 and data_id != ITEM_FLOVIAN_FLASK:
                self.db.execute(
                    "DELETE FROM vd_inventory_items WHERE sid=? AND item_db_id=?",
                    (sid, item_db_id),
                )
                return {
                    "ok": True,
                    "result": 0,
                    "item_data_id": data_id,
                    "changed": [],
                    "deleted": [int(item_db_id)],
                }
            self.db.execute(
                "UPDATE vd_inventory_items SET amount=?, update_date_raw64=? "
                "WHERE sid=? AND item_db_id=?",
                (new_amt, now, sid, item_db_id),
            )
            item = _row_to_item_dict(row)
            item["amount"] = new_amt
            item["update_date_raw64"] = now
            return {
                "ok": True,
                "result": 0,
                "item_data_id": data_id,
                "changed": [item],
                "deleted": [],
            }

    def move_item(
        self,
        sid: int,
        item_db_id: int,
        to_storage: int,
        amount: int,
        catalog: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        if item_db_id < 0 or item_db_id >= (1 << 63):
            return {"ok": False, "result": 1, "changed": [], "deleted": []}
        now = _now_toz_ticks()
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            if to_storage not in (STORAGE_INVENTORY, STORAGE_WAREHOUSE) or amount <= 0:
                return {"ok": False, "result": 1, "changed": [], "deleted": []}
            row = self.db.execute(
                "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json "
                "FROM vd_inventory_items WHERE sid=? AND item_db_id=?",
                (sid, item_db_id),
            ).fetchone()
            if row is None:
                return {"ok": False, "result": 1, "changed": [], "deleted": []}
            type_id = int(row[1])
            src_storage = int(row[2])
            data_id = int(row[3])
            cur_amt = int(row[4])
            if src_storage == to_storage or cur_amt < amount:
                return {"ok": False, "result": 1, "changed": [], "deleted": []}
            if type_id == OUTFIT_ITEM and row[7] is not None:
                try:
                    ex = json.loads(row[7])
                except (ValueError, TypeError):
                    return {"ok": False, "result": 1, "changed": [], "deleted": []}
                if not isinstance(ex, dict) or int(ex.get("equip_character_type_raw32", 0)) != 0 or int(ex.get("slot_raw32", 0)) != 0:
                    return {"ok": False, "result": 1, "changed": [], "deleted": []}
            meta = catalog.get(str(data_id), {})
            if type_id == OUTFIT_ITEM:
                max_dest = 1
            elif to_storage == STORAGE_WAREHOUSE:
                max_dest = int(meta.get("max_storage_amount", 9999))
            else:
                max_dest = int(meta.get("max_amount", 9999))
            if max_dest <= 0 or amount > max_dest:
                return {"ok": False, "result": 1, "changed": [], "deleted": []}
            if amount == cur_amt:
                self.db.execute(
                    "UPDATE vd_inventory_items SET storage_type=?, update_date_raw64=? "
                    "WHERE sid=? AND item_db_id=?",
                    (to_storage, now, sid, item_db_id),
                )
                moved = _row_to_item_dict(row)
                moved["storage_type_raw32"] = to_storage
                moved["update_date_raw64"] = now
                return {"ok": True, "result": 0, "changed": [moved], "deleted": []}
            cnt_row = self.db.execute(
                "SELECT COUNT(*) FROM vd_inventory_items WHERE sid=?", (sid,)
            ).fetchone()
            if int(cnt_row[0]) >= 1024:
                return {"ok": False, "result": 1, "changed": [], "deleted": []}
            new_src_amt = cur_amt - amount
            self.db.execute(
                "UPDATE vd_inventory_items SET amount=?, update_date_raw64=? "
                "WHERE sid=? AND item_db_id=?",
                (new_src_amt, now, sid, item_db_id),
            )
            src_item = _row_to_item_dict(row)
            src_item["amount"] = new_src_amt
            src_item["update_date_raw64"] = now
            new_db_id = self._next_item_db_id(sid)
            self.db.execute(
                "INSERT INTO vd_inventory_items("
                "sid, item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    sid,
                    new_db_id,
                    type_id,
                    to_storage,
                    data_id,
                    amount,
                    now,
                    now,
                    row[7],
                ),
            )
            dst_item = _row_to_item_dict(
                (new_db_id, type_id, to_storage, data_id, amount, now, now, row[7])
            )
            return {
                "ok": True,
                "result": 0,
                "changed": [src_item, dst_item],
                "deleted": [],
            }

    def delete_item(self, sid: int, item_db_id: int, delete_amount: int) -> dict[str, Any]:
        if item_db_id < 0 or item_db_id >= (1 << 63):
            return {"ok": False, "result": 1, "changed": [], "deleted": []}
        now = _now_toz_ticks()
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            if delete_amount <= 0:
                return {"ok": False, "result": 1, "changed": [], "deleted": []}
            row = self.db.execute(
                "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json "
                "FROM vd_inventory_items WHERE sid=? AND item_db_id=?",
                (sid, item_db_id),
            ).fetchone()
            if row is None or int(row[4]) < delete_amount:
                return {"ok": False, "result": 1, "changed": [], "deleted": []}
            if int(row[3]) == ITEM_FLOVIAN_FLASK:
                return {"ok": False, "result": 1, "changed": [], "deleted": []}
            if int(row[1]) == OUTFIT_ITEM and row[7] is not None:
                try:
                    ex = json.loads(row[7])
                except (ValueError, TypeError):
                    return {"ok": False, "result": 1, "changed": [], "deleted": []}
                if not isinstance(ex, dict) or int(ex.get("equip_character_type_raw32", 0)) != 0 or int(ex.get("slot_raw32", 0)) != 0:
                    return {"ok": False, "result": 1, "changed": [], "deleted": []}
            new_amt = int(row[4]) - delete_amount
            if new_amt == 0:
                self.db.execute(
                    "DELETE FROM vd_inventory_items WHERE sid=? AND item_db_id=?",
                    (sid, item_db_id),
                )
                return {
                    "ok": True,
                    "result": 0,
                    "changed": [],
                    "deleted": [int(item_db_id)],
                }
            self.db.execute(
                "UPDATE vd_inventory_items SET amount=?, update_date_raw64=? "
                "WHERE sid=? AND item_db_id=?",
                (new_amt, now, sid, item_db_id),
            )
            item = _row_to_item_dict(row)
            item["amount"] = new_amt
            item["update_date_raw64"] = now
            return {"ok": True, "result": 0, "changed": [item], "deleted": []}

    def get_ability_pack_override(self, sid: int) -> bytes | None:
        rows = self.db.execute(
            "SELECT character_type, slot_id, create_date_raw64 "
            "FROM vd_ability_slots WHERE sid=? ORDER BY character_type, slot_id",
            (sid,),
        ).fetchall()
        if not rows:
            return None
        by_char: dict[int, list[tuple[int, int]]] = {}
        for char_type, slot_id, create_date in rows:
            by_char.setdefault(int(char_type), []).append(
                (int(slot_id), int(create_date))
            )
        return encode_ability_pack(by_char)

    def _seed_ability_slots_if_needed(self, sid: int, base_ability_pack: bytes) -> None:
        existing = self.db.execute(
            "SELECT 1 FROM vd_ability_slots WHERE sid=? LIMIT 1", (sid,)
        ).fetchone()
        if existing is not None:
            return
        by_char = decode_ability_pack(base_ability_pack)
        for char_type, slots in by_char.items():
            for slot_id, create_date in slots:
                self.db.execute(
                    "INSERT INTO vd_ability_slots("
                    "sid, character_type, slot_id, create_date_raw64) "
                    "VALUES (?, ?, ?, ?)",
                    (sid, int(char_type), int(slot_id), int(create_date)),
                )

    def open_ability_slot(
        self,
        sid: int,
        slot_id: int,
        ability_catalog: dict[str, dict[str, Any]],
        base_ability_pack: bytes,
    ) -> dict[str, Any]:
        meta = ability_catalog.get(str(int(slot_id)))
        if meta is None:
            return {
                "ok": False,
                "result": 1,
                "character_type": None,
                "slots": None,
                "changed_items": [],
                "deleted_item_db_ids": [],
            }
        char_type = int(meta["character_type"])
        req_pts = int(meta.get("required_point", 0))
        conditions = [int(c) for c in meta.get("conditions", [])]
        now = _now_toz_ticks()
        with self._write_tx():
            self._seed_ability_slots_if_needed(sid, base_ability_pack)
            rows = self.db.execute(
                "SELECT slot_id, create_date_raw64 FROM vd_ability_slots "
                "WHERE sid=? AND character_type=? ORDER BY slot_id",
                (sid, char_type),
            ).fetchall()
            owned = [(int(r[0]), int(r[1])) for r in rows]
            owned_ids = {s for s, _ in owned}
            if int(slot_id) in owned_ids or not all(c in owned_ids for c in conditions):
                return {
                    "ok": False,
                    "result": 1,
                    "character_type": char_type,
                    "slots": owned,
                    "changed_items": [],
                    "deleted_item_db_ids": [],
                }
            changed_items: list[dict[str, Any]] = []
            deleted_ids: list[int] = []
            if req_pts > 0:
                self._seed_inventory_if_needed(sid)
                ap_rows = self.db.execute(
                    "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                    "create_date_raw64, update_date_raw64, extra_json "
                    "FROM vd_inventory_items WHERE sid=? AND data_id=? ORDER BY item_db_id",
                    (sid, ITEM_ABILITY_POINT),
                ).fetchall()
                total_ap = sum(int(r[4]) for r in ap_rows)
                if total_ap < req_pts:
                    return {
                        "ok": False,
                        "result": 1,
                        "character_type": char_type,
                        "slots": owned,
                        "changed_items": [],
                        "deleted_item_db_ids": [],
                    }
                remaining = req_pts
                for ap_row in ap_rows:
                    if remaining <= 0:
                        break
                    db_id = int(ap_row[0])
                    cur_amt = int(ap_row[4])
                    take = min(remaining, cur_amt)
                    new_amt = cur_amt - take
                    if new_amt == 0:
                        self.db.execute(
                            "DELETE FROM vd_inventory_items WHERE sid=? AND item_db_id=?",
                            (sid, db_id),
                        )
                        deleted_ids.append(db_id)
                    else:
                        self.db.execute(
                            "UPDATE vd_inventory_items SET amount=?, update_date_raw64=? "
                            "WHERE sid=? AND item_db_id=?",
                            (new_amt, now, sid, db_id),
                        )
                        item = _row_to_item_dict(ap_row)
                        item["amount"] = new_amt
                        item["update_date_raw64"] = now
                        changed_items.append(item)
                    remaining -= take
            self.db.execute(
                "INSERT INTO vd_ability_slots("
                "sid, character_type, slot_id, create_date_raw64) "
                "VALUES (?, ?, ?, ?)",
                (sid, char_type, int(slot_id), 0),
            )
            updated = sorted(owned + [(int(slot_id), 0)], key=lambda x: x[0])
            return {
                "ok": True,
                "result": 0,
                "character_type": char_type,
                "slots": updated,
                "changed_items": changed_items,
                "deleted_item_db_ids": deleted_ids,
            }

    def get_perk_item_max_bonus(self, sid: int, item_id: int) -> int:
        data_dir = Path(__file__).resolve().parent / "data"
        sp_path = data_dir / "ability_slot_perks.json"
        pk_path = data_dir / "perks.json"
        if not (sp_path.exists() and pk_path.exists()):
            return 0
        slot_perks = json.loads(sp_path.read_text(encoding="utf-8"))
        perks_by_key = {
            (int(p["group"]), int(p["level"])): p
            for p in json.loads(pk_path.read_text(encoding="utf-8"))
        }
        best_lv: dict[int, int] = {}
        for (slot_id,) in self.db.execute(
            "SELECT slot_id FROM vd_ability_slots WHERE sid=? AND character_type=255",
            (sid,),
        ).fetchall():
            pair = slot_perks.get(str(int(slot_id)))
            if not pair:
                continue
            grp, lv = int(pair[0]), int(pair[1])
            if lv > best_lv.get(grp, 0):
                best_lv[grp] = lv
        bonus = 0
        target = str(int(item_id))
        for grp, lv in best_lv.items():
            p = perks_by_key.get((grp, lv))
            if not p or int(p.get("action_type", 0)) != 1:
                continue
            args = p.get("args") or []
            if len(args) >= 2 and str(args[0]) == target:
                try:
                    bonus += int(args[1])
                except ValueError:
                    pass
        return bonus

    def ensure_flovian_flask(
        self, sid: int, catalog: dict[str, dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], dict[int, int], bool]:
        now = _now_toz_ticks()
        flask_max = max(int(catalog.get(str(ITEM_FLOVIAN_FLASK), {}).get("max_amount", 2)), 1) + self.get_perk_item_max_bonus(sid, ITEM_FLOVIAN_FLASK)
        changed_items: list[dict[str, Any]] = []
        quick_changed = False
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            base_rows = self.db.execute(
                "SELECT item_db_id, data_id FROM vd_inventory_items WHERE sid=? AND type_id=?",
                (sid, ITEM_BASE),
            ).fetchall()
            for db_id, did in base_rows:
                if _item_type_id(int(did), catalog) == BATTLE_ITEM:
                    self.db.execute(
                        "UPDATE vd_inventory_items SET type_id=? WHERE sid=? AND item_db_id=?",
                        (BATTLE_ITEM, sid, int(db_id)),
                    )
            existing_flask = self.db.execute(
                "SELECT 1 FROM vd_inventory_items WHERE sid=? AND data_id=? LIMIT 1",
                (sid, ITEM_FLOVIAN_FLASK),
            ).fetchone()
            if existing_flask is None:
                db_id = self._next_item_db_id(sid)
                self.db.execute(
                    "INSERT INTO vd_inventory_items("
                    "sid, item_db_id, type_id, storage_type, data_id, amount, "
                    "create_date_raw64, update_date_raw64, extra_json) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)",
                    (sid, db_id, BATTLE_ITEM, STORAGE_INVENTORY, ITEM_FLOVIAN_FLASK, flask_max, now, now),
                )
                changed_items.append(
                    {
                        "type": ITEM_TYPE_BATTLE,
                        "item_db_id": db_id,
                        "storage_type_raw32": STORAGE_INVENTORY,
                        "data_id": ITEM_FLOVIAN_FLASK,
                        "amount": flask_max,
                        "create_date_raw64": now,
                        "update_date_raw64": now,
                    }
                )
            qs_rows = self.db.execute(
                "SELECT slot_idx, item_data_id FROM vd_quick_slots WHERE sid=? ORDER BY slot_idx",
                (sid,),
            ).fetchall()
            if not qs_rows:
                self.db.execute(
                    "INSERT INTO vd_quick_slots(sid, slot_idx, item_data_id) VALUES (?, 1, ?)",
                    (sid, ITEM_FLOVIAN_FLASK),
                )
                qslots = {1: ITEM_FLOVIAN_FLASK}
                quick_changed = True
            else:
                qslots = {int(r[0]): int(r[1]) for r in qs_rows}
        return changed_items, qslots, quick_changed

    def refill_battle_items(
        self, sid: int, catalog: dict[str, dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[int]]:
        now = _now_toz_ticks()
        flask_max = max(int(catalog.get(str(ITEM_FLOVIAN_FLASK), {}).get("max_amount", 2)), 1) + self.get_perk_item_max_bonus(sid, ITEM_FLOVIAN_FLASK)
        changed_by_id: dict[int, dict[str, Any]] = {}
        deleted_set: set[int] = set()
        deleted_order: list[int] = []
        def _mark_changed(item_dict: dict[str, Any]) -> None:
            iid = int(item_dict["item_db_id"])
            if iid not in deleted_set:
                changed_by_id[iid] = item_dict
        def _mark_deleted(iid: int) -> None:
            iid = int(iid)
            changed_by_id.pop(iid, None)
            if iid not in deleted_set:
                deleted_set.add(iid)
                deleted_order.append(iid)
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            fl_row = self.db.execute(
                "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json "
                "FROM vd_inventory_items WHERE sid=? AND storage_type=? AND data_id=?",
                (sid, STORAGE_INVENTORY, ITEM_FLOVIAN_FLASK),
            ).fetchone()
            if fl_row is not None:
                if int(fl_row[4]) < flask_max:
                    db_id = int(fl_row[0])
                    self.db.execute(
                        "UPDATE vd_inventory_items SET type_id=?, amount=?, update_date_raw64=? "
                        "WHERE sid=? AND item_db_id=?",
                        (BATTLE_ITEM, flask_max, now, sid, db_id),
                    )
                    item = _row_to_item_dict(fl_row)
                    item["type"] = ITEM_TYPE_BATTLE
                    item["amount"] = flask_max
                    item["update_date_raw64"] = now
                    _mark_changed(item)
            else:
                any_fl = self.db.execute(
                    "SELECT 1 FROM vd_inventory_items WHERE sid=? AND data_id=? LIMIT 1",
                    (sid, ITEM_FLOVIAN_FLASK),
                ).fetchone()
                srow = self.db.execute(
                    "SELECT contents_json FROM vd_story_state WHERE sid=?", (sid,)
                ).fetchone()
                if any_fl is None and srow is not None and 6 in json.loads(srow[0]):
                    db_id = self._next_item_db_id(sid)
                    self.db.execute(
                        "INSERT INTO vd_inventory_items("
                        "sid, item_db_id, type_id, storage_type, data_id, amount, "
                        "create_date_raw64, update_date_raw64, extra_json) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)",
                        (sid, db_id, BATTLE_ITEM, STORAGE_INVENTORY, ITEM_FLOVIAN_FLASK, flask_max, now, now),
                    )
                    _mark_changed(
                        {
                            "type": ITEM_TYPE_BATTLE,
                            "item_db_id": db_id,
                            "storage_type_raw32": STORAGE_INVENTORY,
                            "data_id": ITEM_FLOVIAN_FLASK,
                            "amount": flask_max,
                            "create_date_raw64": now,
                            "update_date_raw64": now,
                        }
                    )

            inv_rows = self.db.execute(
                "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json "
                "FROM vd_inventory_items WHERE sid=? AND storage_type=? AND data_id!=? ORDER BY item_db_id",
                (sid, STORAGE_INVENTORY, ITEM_FLOVIAN_FLASK),
            ).fetchall()
            for inv_row in inv_rows:
                data_id = int(inv_row[3])
                meta = catalog.get(str(data_id), {})
                if int(meta.get("category", 0)) != 1:
                    continue
                max_amt = max(int(meta.get("max_amount", 1)), 1)
                cur_amt = int(inv_row[4])
                if cur_amt >= max_amt:
                    continue
                need = max_amt - cur_amt
                wh_rows = self.db.execute(
                    "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                    "create_date_raw64, update_date_raw64, extra_json "
                    "FROM vd_inventory_items WHERE sid=? AND storage_type=? AND data_id=? ORDER BY item_db_id",
                    (sid, STORAGE_WAREHOUSE, data_id),
                ).fetchall()
                taken = 0
                for wh_row in wh_rows:
                    if taken >= need:
                        break
                    wh_id = int(wh_row[0])
                    wh_amt = int(wh_row[4])
                    take = min(need - taken, wh_amt)
                    if take <= 0:
                        continue
                    taken += take
                    new_wh = wh_amt - take
                    if new_wh == 0:
                        self.db.execute(
                            "DELETE FROM vd_inventory_items WHERE sid=? AND item_db_id=?",
                            (sid, wh_id),
                        )
                        _mark_deleted(wh_id)
                    else:
                        self.db.execute(
                            "UPDATE vd_inventory_items SET type_id=?, amount=?, update_date_raw64=? "
                            "WHERE sid=? AND item_db_id=?",
                            (BATTLE_ITEM, new_wh, now, sid, wh_id),
                        )
                        wh_item = _row_to_item_dict(wh_row)
                        wh_item["type"] = ITEM_TYPE_BATTLE
                        wh_item["amount"] = new_wh
                        wh_item["update_date_raw64"] = now
                        _mark_changed(wh_item)
                if taken > 0:
                    inv_id = int(inv_row[0])
                    new_inv = cur_amt + taken
                    self.db.execute(
                        "UPDATE vd_inventory_items SET type_id=?, amount=?, update_date_raw64=? "
                        "WHERE sid=? AND item_db_id=?",
                        (BATTLE_ITEM, new_inv, now, sid, inv_id),
                    )
                    inv_item = _row_to_item_dict(inv_row)
                    inv_item["type"] = ITEM_TYPE_BATTLE
                    inv_item["amount"] = new_inv
                    inv_item["update_date_raw64"] = now
                    _mark_changed(inv_item)
        return list(changed_by_id.values()), deleted_order

    def get_quick_slots(self, sid: int) -> dict[int, int]:
        rows = self.db.execute(
            "SELECT slot_idx, item_data_id FROM vd_quick_slots WHERE sid=? ORDER BY slot_idx",
            (sid,),
        ).fetchall()
        return {int(r[0]): int(r[1]) for r in rows}

    def update_quick_slots(self, sid: int, delta: dict[int, int]) -> dict[int, int]:
        for idx in delta:
            if not 1 <= int(idx) <= 5:
                raise ValueError("QuickSlot index must be within 1..5")
        with self._write_tx():
            for raw_idx, raw_did in delta.items():
                idx, did = int(raw_idx), int(raw_did)
                if did <= 0:
                    self.db.execute(
                        "DELETE FROM vd_quick_slots WHERE sid=? AND slot_idx=?",
                        (sid, idx),
                    )
                else:
                    self.db.execute(
                        "INSERT OR REPLACE INTO vd_quick_slots(sid, slot_idx, item_data_id) "
                        "VALUES (?, ?, ?)",
                        (sid, idx, did),
                    )
            rows = self.db.execute(
                "SELECT slot_idx, item_data_id FROM vd_quick_slots WHERE sid=? ORDER BY slot_idx",
                (sid,),
            ).fetchall()
        return {int(r[0]): int(r[1]) for r in rows}

    def get_owned_skill_ids(
        self,
        sid: int,
        base_ability_pack: bytes,
        ability_catalog: dict[str, dict[str, Any]],
    ) -> list[int]:
        rows = self.db.execute(
            "SELECT slot_id FROM vd_ability_slots WHERE sid=?", (sid,)
        ).fetchall()
        if rows:
            slot_ids = [int(r[0]) for r in rows]
        else:
            by_char = decode_ability_pack(base_ability_pack)
            slot_ids = [int(s) for slots in by_char.values() for s, _ in slots]
        skill_ids: set[int] = set()
        for slot_id in slot_ids:
            meta = ability_catalog.get(str(slot_id))
            if meta is not None and int(meta.get("reference_type", -1)) == 0:
                skill_ids.add(int(meta["reference_id"]))
        return sorted(skill_ids)

    def record_complete_guide(self, sid: int, guide_id: int) -> bool:
        gid = int(guide_id)
        if gid <= 0:
            return False
        with self._write_tx():
            cnt = int(self.db.execute(
                "SELECT COUNT(*) FROM vd_complete_guides WHERE sid=?", (sid,)
            ).fetchone()[0])
            if cnt >= 1024:
                return False
            cur = self.db.execute(
                "INSERT OR IGNORE INTO vd_complete_guides(sid, guide_id) VALUES (?, ?)",
                (sid, gid),
            )
            return cur.rowcount > 0

    def get_complete_guides(self, sid: int) -> list[int]:
        rows = self.db.execute(
            "SELECT guide_id FROM vd_complete_guides WHERE sid=? ORDER BY guide_id",
            (sid,),
        ).fetchall()
        return [int(r[0]) for r in rows]

    def set_fellow_companion(self, sid: int, companion_type: int | None) -> None:
        val = 0 if not companion_type else int(companion_type)
        with self._write_tx():
            self.db.execute(
                "INSERT INTO vd_fellow_state(sid, companion_type, updated_utc) VALUES (?, ?, ?) "
                "ON CONFLICT(sid) DO UPDATE SET companion_type=excluded.companion_type, updated_utc=excluded.updated_utc",
                (sid, val, _now()),
            )

    def get_fellow_companion(self, sid: int) -> int | None:
        row = self.db.execute(
            "SELECT companion_type FROM vd_fellow_state WHERE sid=?", (sid,)
        ).fetchone()
        return None if row is None else int(row[0])

    def set_main_and_fellow(
        self, sid: int, main_type: int, companion_type: int | None
    ) -> None:
        val = 0 if not companion_type else int(companion_type)
        with self._write_tx():
            if main_type in (1, 2, 3, 4):
                row = self.db.execute(
                    "SELECT slot FROM local_characters WHERE sid=?", (sid,)
                ).fetchone()
                if row is None:
                    raise ValueError(f"Character not found for sid={sid}")
                parsed = parse_slot_settings(row[0])
                new_slot = encode_slot(
                    sid=parsed["sid"],
                    character_type=int(main_type),
                    name=parsed["name"],
                    level=parsed["level"],
                    account_code=parsed["account_code"],
                    difficulty=parsed["difficulty"],
                    story_auto_progress=parsed["story_auto_progress"],
                    control_key_json=parsed["control_key_json"],
                    account_options=parsed["account_options"],
                )
                self.db.execute(
                    "UPDATE local_characters SET character_type=?, slot=? WHERE sid=?",
                    (int(main_type), new_slot, sid),
                )
                self.db.execute(
                    "UPDATE fw2_heads SET slot_sha=? WHERE sid=?",
                    (hashlib.sha256(new_slot).hexdigest(), sid),
                )
            self.db.execute(
                "INSERT INTO vd_fellow_state(sid, companion_type, updated_utc) VALUES (?, ?, ?) "
                "ON CONFLICT(sid) DO UPDATE SET companion_type=excluded.companion_type, updated_utc=excluded.updated_utc",
                (sid, val, _now()),
            )

    def update_slot_settings(
        self,
        sid: int,
        *,
        uid: int | None = None,
        difficulty: int | None = None,
        story_auto_progress: bool | None = None,
        control_key_json: str | None = None,
        account_options: dict[int, bool] | None = None,
    ) -> bool:
        with self._write_tx():
            if uid is not None:
                row = self.db.execute(
                    "SELECT slot FROM local_characters WHERE sid=? AND local_uid=?",
                    (sid, uid),
                ).fetchone()
            else:
                row = self.db.execute(
                    "SELECT slot FROM local_characters WHERE sid=?", (sid,)
                ).fetchone()
            if row is None:
                return False
            parsed = parse_slot_settings(row[0])
            new_slot = encode_slot(
                sid=parsed["sid"],
                character_type=parsed["character_type"],
                name=parsed["name"],
                level=parsed["level"],
                account_code=parsed["account_code"],
                difficulty=parsed["difficulty"] if difficulty is None else int(difficulty),
                story_auto_progress=(
                    parsed["story_auto_progress"]
                    if story_auto_progress is None
                    else bool(story_auto_progress)
                ),
                control_key_json=(
                    parsed["control_key_json"]
                    if control_key_json is None
                    else str(control_key_json)
                ),
                account_options=(
                    parsed["account_options"]
                    if account_options is None
                    else dict(account_options)
                ),
            )
            parse_slot_settings(new_slot)
            self.db.execute(
                "UPDATE local_characters SET slot=? WHERE sid=?", (new_slot, sid)
            )
            self.db.execute(
                "UPDATE fw2_heads SET slot_sha=? WHERE sid=?",
                (hashlib.sha256(new_slot).hexdigest(), sid),
            )
        return True

    def ensure_multi_char_defaults(self, sid: int, base_fields: dict[str, bytes]) -> None:
        with self._write_tx():
            self._ensure_multi_char_defaults_in_tx(sid, base_fields)
            self._unlock_safe_starter_outfits_in_tx(sid)

    def _ensure_multi_char_defaults_in_tx(self, sid: int, base_fields: dict[str, bytes]) -> None:
        now = _now_toz_ticks()
        if True:
            # 1. Body shapes & usages across playable 1..4 (prevents NULL+8 crash on char switch)
            has_shapes = self.db.execute(
                "SELECT 1 FROM vd_body_shapes WHERE sid=? LIMIT 1", (sid,)
            ).fetchone()
            if has_shapes is None:
                raw_pack = base_fields.get("CharacterBodyShapePack", b"\x01")
                shapes, usages = decode_character_body_shape_pack(raw_pack)
                for shape_id, (st, lct, tag, skin, opts) in shapes.items():
                    self.db.execute(
                        "INSERT OR IGNORE INTO vd_body_shapes("
                        "sid, shape_id, style_type, limited_character_type, tag, skin_color_data_id, options_json) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (sid, int(shape_id), int(st), int(lct), tag, int(skin), json.dumps({str(k): int(v) for k, v in opts.items()}, separators=(",", ":"))),
                    )
                for ct, shape_id in usages.items():
                    self.db.execute(
                        "INSERT OR IGNORE INTO vd_body_shape_usages(sid, character_type, shape_id) "
                        "VALUES (?, ?, ?)",
                        (sid, int(ct), int(shape_id)),
                    )
            fiona_usage = self.db.execute(
                "SELECT shape_id FROM vd_body_shape_usages WHERE sid=? AND character_type=2",
                (sid,),
            ).fetchone()
            base_skin, base_opts_json = 3, json.dumps({str(k): v for k, v in _FALLBACK_BODY_OPTIONS.items()}, separators=(",", ":"))
            if fiona_usage is not None:
                srow = self.db.execute(
                    "SELECT skin_color_data_id, options_json FROM vd_body_shapes WHERE sid=? AND shape_id=?",
                    (sid, int(fiona_usage[0])),
                ).fetchone()
                if srow is not None:
                    base_skin, base_opts_json = int(srow[0]), str(srow[1])
            for ct in (1, 2, 3, 4):
                existing_u = self.db.execute(
                    "SELECT 1 FROM vd_body_shape_usages WHERE sid=? AND character_type=?",
                    (sid, ct),
                ).fetchone()
                if existing_u is None:
                    new_sid = 100 + ct
                    self.db.execute(
                        "INSERT OR IGNORE INTO vd_body_shapes("
                        "sid, shape_id, style_type, limited_character_type, tag, skin_color_data_id, options_json) "
                        "VALUES (?, ?, 0, 0, '', ?, ?)",
                        (sid, new_sid, base_skin, base_opts_json),
                    )
                    self.db.execute(
                        "INSERT OR IGNORE INTO vd_body_shape_usages(sid, character_type, shape_id) "
                        "VALUES (?, ?, ?)",
                        (sid, ct, new_sid),
                    )

            # 2. Ability slots for 1..4
            self._seed_ability_slots_if_needed(sid, base_fields["AbilityPack"])
            for ct, slot_ids in DEFAULT_CHAR_ABILITIES.items():
                for slot_id in slot_ids:
                    self.db.execute(
                        "INSERT OR IGNORE INTO vd_ability_slots("
                        "sid, character_type, slot_id, create_date_raw64) VALUES (?, ?, ?, 0)",
                        (sid, ct, slot_id),
                    )

            # 3. Inventory weapons & OutfitColorSlotPack for 1..4
            self._seed_inventory_if_needed(sid)
            has_colors = self.db.execute(
                "SELECT 1 FROM vd_outfit_color_slots WHERE sid=? LIMIT 1", (sid,)
            ).fetchone()
            if has_colors is None:
                base_colors = decode_outfit_color_slot_pack(base_fields.get("OutfitColorSlotPack", b"\x01"))
                for did, cslots in base_colors.items():
                    for csid, hex_map in cslots:
                        self.db.execute(
                            "INSERT OR IGNORE INTO vd_outfit_color_slots("
                            "sid, data_id, color_slot_id, hex_colors_json) VALUES (?, ?, ?, ?)",
                            (sid, int(did), int(csid), json.dumps({str(k): v for k, v in hex_map.items()}, separators=(",", ":"))),
                        )
            equipped_pairs: set[tuple[int, int]] = set()
            for (ej,) in self.db.execute(
                "SELECT extra_json FROM vd_inventory_items WHERE sid=? AND type_id=? AND extra_json IS NOT NULL",
                (sid, OUTFIT_ITEM),
            ).fetchall():
                try:
                    ex = json.loads(ej)
                    ect = int(ex.get("equip_character_type_raw32", 0))
                    esl = int(ex.get("slot_raw32", 0))
                    if ect and esl:
                        equipped_pairs.add((ect, esl))
                except Exception:
                    pass
            for ct, weapons in DEFAULT_CHAR_WEAPONS.items():
                for equip_slot, data_id, hex_map in weapons:
                    self.db.execute(
                        "INSERT OR IGNORE INTO vd_outfit_color_slots("
                        "sid, data_id, color_slot_id, hex_colors_json) VALUES (?, ?, 0, ?)",
                        (sid, data_id, json.dumps({str(k): v for k, v in hex_map.items()}, separators=(",", ":"))),
                    )
                    inv_row = self.db.execute(
                        "SELECT item_db_id, extra_json FROM vd_inventory_items WHERE sid=? AND data_id=? LIMIT 1",
                        (sid, data_id),
                    ).fetchone()
                    if inv_row is None:
                        db_id = self._next_item_db_id(sid)
                        extra = _default_outfit_extra(slot=equip_slot, char_type=ct, equip_ts=0)
                        self.db.execute(
                            "INSERT INTO vd_inventory_items("
                            "sid, item_db_id, type_id, storage_type, data_id, amount, "
                            "create_date_raw64, update_date_raw64, extra_json) "
                            "VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)",
                            (sid, db_id, OUTFIT_ITEM, STORAGE_INVENTORY, data_id, now, now, json.dumps(extra, separators=(",", ":"))),
                        )
                        equipped_pairs.add((ct, equip_slot))
                    elif (ct, equip_slot) not in equipped_pairs:
                        try:
                            ex = json.loads(inv_row[1]) if inv_row[1] else _default_outfit_extra()
                        except Exception:
                            ex = _default_outfit_extra()
                        if int(ex.get("equip_character_type_raw32", 0)) == 0 and int(ex.get("slot_raw32", 0)) == 0:
                            ex["equip_character_type_raw32"] = ct
                            ex["slot_raw32"] = equip_slot
                            self.db.execute(
                                "UPDATE vd_inventory_items SET extra_json=? WHERE sid=? AND item_db_id=?",
                                (json.dumps(ex, separators=(",", ":")), sid, int(inv_row[0])),
                            )
                            equipped_pairs.add((ct, equip_slot))

    def get_owned_perks_by_char(
        self, sid: int, ability_catalog: dict[str, dict[str, Any]]
    ) -> dict[int, tuple[list[tuple[int, int]], dict[int, int]]]:
        rows = self.db.execute(
            "SELECT character_type, slot_id FROM vd_ability_slots WHERE sid=? ORDER BY slot_id",
            (sid,),
        ).fetchall()
        per_char_list: dict[int, list[tuple[int, int]]] = {}
        per_char_final: dict[int, dict[int, int]] = {}
        for row_ct, slot_id in rows:
            meta = ability_catalog.get(str(int(slot_id)))
            if meta is None or int(meta.get("reference_type", -1)) != 1:
                continue
            grp = int(meta["reference_id"])
            lvl = int(meta["reference_level"])
            meta_ct = int(meta.get("character_type", 255))
            if meta_ct == 255:
                targets = (1, 2, 3, 4)
            elif meta_ct in (1, 2, 3, 4):
                targets = (meta_ct,)
            elif int(row_ct) in (1, 2, 3, 4):
                targets = (int(row_ct),)
            else:
                continue
            for ct in targets:
                per_char_list.setdefault(ct, []).append((grp, lvl))
                cur = per_char_final.setdefault(ct, {})
                if lvl > cur.get(grp, 0):
                    cur[grp] = lvl
        return {
            ct: (per_char_list[ct], per_char_final[ct])
            for ct in sorted(per_char_list)
        }

    def get_account_exp(self, sid: int) -> int:
        row = self.db.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM vd_inventory_items WHERE sid=? AND data_id=50101001",
            (sid,),
        ).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    def get_account_level(self, sid: int) -> int:
        exp = self.get_account_exp(sid)
        lvl_path = Path(__file__).resolve().parent / "data" / "account_levels.json"
        if not lvl_path.exists():
            return 1
        levels = json.loads(lvl_path.read_text(encoding="utf-8"))
        cur_lvl = 1
        for row in levels:
            lv = int(row.get("level", 1))
            req = int(row.get("require_exp", 0))
            if exp >= req and lv > cur_lvl:
                cur_lvl = lv
        return cur_lvl

    def get_stat_pack_by_char(
        self, sid: int
    ) -> dict[int, tuple[dict[int, int], dict[int, int], dict[int, int]]]:
        lvl_bonus: dict[int, int] = {}
        level = self.get_account_level(sid)
        if level > 1:
            lvl_path = Path(__file__).resolve().parent / "data" / "account_levels.json"
            if lvl_path.exists():
                for row in json.loads(lvl_path.read_text(encoding="utf-8")):
                    lv = int(row.get("level", 1))
                    if 1 < lv <= level:
                        for k, v in (row.get("add_stats") or {}).items():
                            sk = int(k)
                            lvl_bonus[sk] = lvl_bonus.get(sk, 0) + int(v)
        add_vals: dict[int, int] = {}
        add_rates: dict[int, int] = {}
        stat_name_to_id = {
            "Atk": 1,
            "Def": 2,
            "CritRate": 3,
            "CritDmg": 4,
            "CritRes": 5,
            "DefPen": 6,
            "HpPen": 7,
            "Fortitude": 8,
            "Precision": 9,
            "MaxHP": 10,
            "HP": 10,
            "MaxGP": 11,
            "MaxAP": 12,
            "MaxToleranceBurn": 13,
            "MaxToleranceDecay": 14,
            "GroggyBonus": 15,
        }
        data_dir = Path(__file__).resolve().parent / "data"
        sp_path = data_dir / "ability_slot_perks.json"
        pk_path = data_dir / "perks.json"
        if sp_path.exists() and pk_path.exists():
            slot_perks = json.loads(sp_path.read_text(encoding="utf-8"))
            perks_by_key = {
                (int(p["group"]), int(p["level"])): p
                for p in json.loads(pk_path.read_text(encoding="utf-8"))
            }
            # Keep highest unlocked level per perk group (matches PerkPack semantics)
            best_lv: dict[int, int] = {}
            for (slot_id,) in self.db.execute(
                "SELECT slot_id FROM vd_ability_slots WHERE sid=? AND character_type=255",
                (sid,),
            ).fetchall():
                pair = slot_perks.get(str(int(slot_id)))
                if not pair:
                    continue
                grp, lv = int(pair[0]), int(pair[1])
                if lv > best_lv.get(grp, 0):
                    best_lv[grp] = lv
            for grp, lv in best_lv.items():
                p = perks_by_key.get((grp, lv))
                if not p:
                    continue
                act = int(p.get("action_type", 0))
                args = p.get("args") or []
                if len(args) >= 2 and act in (2, 6):
                    sk = stat_name_to_id.get(str(args[0]))
                    if sk is None:
                        continue
                    try:
                        val = int(args[1])
                    except ValueError:
                        continue
                    if act == 2:
                        add_vals[sk] = add_vals.get(sk, 0) + val
                    else:
                        add_rates[sk] = add_rates.get(sk, 0) + val

        out: dict[int, tuple[dict[int, int], dict[int, int], dict[int, int]]] = {}
        for ct in (1, 2, 3, 4):
            base = dict(BASE_CHAR_STATS[ct])
            for sk, delta in lvl_bonus.items():
                base[sk] = base.get(sk, 0) + delta
            out[ct] = (base, dict(add_vals), dict(add_rates))
        return out

    # ---- Weapon Crafting CRUD ----

    def query_weapon_crafting(self, sid: int) -> dict[int, tuple[bool, list[int], int]]:
        rows = self.db.execute(
            "SELECT crafting_data_id, has_red_dot, crafted_db_ids_json, upgrade_level "
            "FROM vd_weapon_crafting WHERE sid=? ORDER BY crafting_data_id",
            (sid,),
        ).fetchall()
        return {
            int(r[0]): (bool(r[1]), [int(x) for x in json.loads(r[2])], int(r[3]))
            for r in rows
        }

    def get_weapon_crafting_levels(self, sid: int) -> dict[int, int]:
        rows = self.db.execute(
            "SELECT character_type, COALESCE(SUM(upgrade_level), 0) "
            "FROM vd_weapon_crafting WHERE sid=? GROUP BY character_type",
            (sid,),
        ).fetchall()
        levels = {ct: 0 for ct in (1, 2, 3, 4)}
        for ct, total in rows:
            levels[int(ct)] = int(total)
        return levels

    def _insert_catalog_item_in_tx(
        self,
        sid: int,
        data_id: int,
        catalog: dict[str, dict[str, Any]],
        now: int,
    ) -> dict[str, Any]:
        self._seed_inventory_if_needed(sid)
        db_id = self._next_item_db_id(sid)
        type_id = _item_type_id(data_id, catalog)
        extra = _default_outfit_extra() if type_id == OUTFIT_ITEM else None
        extra_str = None if extra is None else json.dumps(extra, separators=(",", ":"))
        self.db.execute(
            "INSERT INTO vd_inventory_items("
            "sid, item_db_id, type_id, storage_type, data_id, amount, "
            "create_date_raw64, update_date_raw64, extra_json) "
            "VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)",
            (sid, db_id, type_id, STORAGE_INVENTORY, data_id, now, now, extra_str),
        )
        item: dict[str, Any] = {
            "type": _TYPE_ID_TO_STR[type_id],
            "item_db_id": db_id,
            "storage_type_raw32": STORAGE_INVENTORY,
            "data_id": data_id,
            "amount": 1,
            "create_date_raw64": now,
            "update_date_raw64": now,
        }
        if extra is not None:
            item.update(extra)
        return item

    def craft_weapon(
        self,
        sid: int,
        crafting_data_id: int,
        char_type: int,
        catalog: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        did = int(crafting_data_id)
        now = _now_toz_ticks()
        changed_items: list[dict[str, Any]] = []
        with self._write_tx():
            row = self.db.execute(
                "SELECT crafted_db_ids_json, upgrade_level, character_type "
                "FROM vd_weapon_crafting WHERE sid=? AND crafting_data_id=?",
                (sid, did),
            ).fetchone()
            db_ids = [] if row is None else [int(x) for x in json.loads(row[0])]
            lvl = 0 if row is None else int(row[1])
            ct = int(char_type) if row is None else int(row[2])
            if str(did) in catalog:
                granted = self._insert_catalog_item_in_tx(sid, did, catalog, now)
                db_ids.append(int(granted["item_db_id"]))
                changed_items.append(granted)
            self.db.execute(
                "INSERT INTO vd_weapon_crafting("
                "sid, crafting_data_id, has_red_dot, crafted_db_ids_json, upgrade_level, character_type) "
                "VALUES (?, ?, 0, ?, ?, ?) "
                "ON CONFLICT(sid, crafting_data_id) DO UPDATE SET "
                "has_red_dot=0, crafted_db_ids_json=excluded.crafted_db_ids_json",
                (sid, did, json.dumps(db_ids, separators=(",", ":")), lvl, ct),
            )
            tot_row = self.db.execute(
                "SELECT COALESCE(SUM(upgrade_level), 0) FROM vd_weapon_crafting WHERE sid=? AND character_type=?",
                (sid, ct),
            ).fetchone()
            total_level = 0 if tot_row is None else int(tot_row[0])
        return {
            "result": 0,
            "info": (False, db_ids, lvl),
            "total_level": total_level,
            "changed_items": changed_items,
        }

    def upgrade_weapon(
        self, sid: int, crafting_data_id: int, target_level: int, char_type: int
    ) -> dict[str, Any]:
        did = int(crafting_data_id)
        lvl = int(target_level)
        if not 0 <= lvl <= 255:
            raise ValueError("TargetUpgradeLevel must fit u8")
        with self._write_tx():
            row = self.db.execute(
                "SELECT crafted_db_ids_json, character_type "
                "FROM vd_weapon_crafting WHERE sid=? AND crafting_data_id=?",
                (sid, did),
            ).fetchone()
            db_ids_json = "[]" if row is None else str(row[0])
            ct = int(char_type) if row is None else int(row[1])
            self.db.execute(
                "INSERT INTO vd_weapon_crafting("
                "sid, crafting_data_id, has_red_dot, crafted_db_ids_json, upgrade_level, character_type) "
                "VALUES (?, ?, 0, ?, ?, ?) "
                "ON CONFLICT(sid, crafting_data_id) DO UPDATE SET "
                "has_red_dot=0, upgrade_level=excluded.upgrade_level",
                (sid, did, db_ids_json, lvl, ct),
            )
            tot_row = self.db.execute(
                "SELECT COALESCE(SUM(upgrade_level), 0) FROM vd_weapon_crafting WHERE sid=? AND character_type=?",
                (sid, ct),
            ).fetchone()
            total_level = 0 if tot_row is None else int(tot_row[0])
        return {"result": 0, "target_level": lvl, "total_level": total_level}

    def clear_weapon_red_dots(self, sid: int, data_ids: list[int]) -> list[int]:
        targets = [int(x) for x in data_ids]
        with self._write_tx():
            for did in targets:
                self.db.execute(
                    "UPDATE vd_weapon_crafting SET has_red_dot=0 WHERE sid=? AND crafting_data_id=?",
                    (sid, did),
                )
        return targets

    # ---- Outfit / Dye / Boutique CRUD ----

    def _update_outfit_item_extra_in_tx(
        self, sid: int, row: tuple[Any, ...], extra: dict[str, Any], now: int
    ) -> dict[str, Any]:
        db_id = int(row[0])
        self.db.execute(
            "UPDATE vd_inventory_items SET update_date_raw64=?, extra_json=? "
            "WHERE sid=? AND item_db_id=?",
            (now, json.dumps(extra, separators=(",", ":")), sid, db_id),
        )
        item = _row_to_item_dict(row)
        item["update_date_raw64"] = now
        if "accessory_states" in extra:
            extra = dict(extra)
            extra["accessory_states"] = [(int(k), int(v)) for k, v in extra["accessory_states"]]
        item.update(extra)
        return item

    def apply_outfit_update(
        self,
        sid: int,
        char_type: int,
        wear_infos: dict[int, tuple[int, int] | None],
        take_off_slots: list[int],
    ) -> list[dict[str, Any]]:
        if int(char_type) not in (1, 2, 3, 4):
            raise ValueError(f"Unsupported playable character_type={char_type}")
        char_type = int(char_type)
        now = _now_toz_ticks()
        changed: dict[int, dict[str, Any]] = {}
        assigned_db_ids: set[int] = set()
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            rows = self.db.execute(
                "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json "
                "FROM vd_inventory_items WHERE sid=? AND storage_type=? AND type_id=? ORDER BY item_db_id",
                (sid, STORAGE_INVENTORY, OUTFIT_ITEM),
            ).fetchall()
            parsed_rows: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
            for r in rows:
                ex = _default_outfit_extra() if r[7] is None else json.loads(r[7])
                parsed_rows.append((r, ex))

            def _unequip_slot(target_slot: int) -> None:
                for r, ex in parsed_rows:
                    if int(ex.get("equip_character_type_raw32", 0)) == char_type and int(ex.get("slot_raw32", 0)) == target_slot:
                        ex["slot_raw32"] = 0
                        ex["equip_character_type_raw32"] = 0
                        changed[int(r[0])] = self._update_outfit_item_extra_in_tx(sid, r, ex, now)

            for slot in take_off_slots:
                _unequip_slot(int(slot))
            for raw_slot, info in wear_infos.items():
                if info is None:
                    _unequip_slot(int(raw_slot))
                    continue
                wear_slot, item_data_id = int(info[0]), int(info[1])
                target = None
                for r, ex in parsed_rows:
                    db_id = int(r[0])
                    if int(r[3]) != item_data_id or db_id in assigned_db_ids:
                        continue
                    eq_char = int(ex.get("equip_character_type_raw32", 0))
                    eq_slot = int(ex.get("slot_raw32", 0))
                    if eq_char == char_type and eq_slot == wear_slot:
                        target = (r, ex)
                        break
                    if eq_char in (0, char_type) and target is None:
                        target = (r, ex)
                if target is None:
                    continue
                r, ex = target
                _unequip_slot(wear_slot)
                ex["slot_raw32"] = wear_slot
                ex["equip_character_type_raw32"] = char_type
                ex["equip_datetime_raw64"] = now
                assigned_db_ids.add(int(r[0]))
                changed[int(r[0])] = self._update_outfit_item_extra_in_tx(sid, r, ex, now)
        return [changed[k] for k in sorted(changed)]

    def apply_outfit_option_update(
        self,
        sid: int,
        char_type: int,
        slot: int,
        color_slot_id: int,
        accessory_states: dict[int, int],
    ) -> list[dict[str, Any]]:
        now = _now_toz_ticks()
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            rows = self.db.execute(
                "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json "
                "FROM vd_inventory_items WHERE sid=? AND storage_type=? AND type_id=? ORDER BY item_db_id",
                (sid, STORAGE_INVENTORY, OUTFIT_ITEM),
            ).fetchall()
            for r in rows:
                ex = _default_outfit_extra() if r[7] is None else json.loads(r[7])
                if int(ex.get("equip_character_type_raw32", 0)) == char_type and int(ex.get("slot_raw32", 0)) == int(slot):
                    ex["color_slot_id_raw32"] = int(color_slot_id)
                    merged = {int(k): int(v) for k, v in ex.get("accessory_states", [])}
                    for k, v in accessory_states.items():
                        merged[int(k)] = int(v)
                    ex["accessory_states"] = [[k, v] for k, v in sorted(merged.items())]
                    return [self._update_outfit_item_extra_in_tx(sid, r, ex, now)]
        return []

    def apply_outfit_dye(
        self, sid: int, dye_infos: dict[int, tuple[int, dict[int, str | None]] | None]
    ) -> dict[int, tuple[int, dict[int, str | None]]]:
        modified: dict[int, tuple[int, dict[int, str | None]]] = {}
        with self._write_tx():
            for raw_did, entry in dye_infos.items():
                if entry is None:
                    continue
                did = int(raw_did)
                csid = int(entry[0])
                hex_map = {int(k): v for k, v in entry[1].items()}
                self.db.execute(
                    "INSERT INTO vd_outfit_color_slots(sid, data_id, color_slot_id, hex_colors_json) "
                    "VALUES (?, ?, ?, ?) ON CONFLICT(sid, data_id, color_slot_id) DO UPDATE SET "
                    "hex_colors_json=excluded.hex_colors_json",
                    (sid, did, csid, json.dumps({str(k): v for k, v in hex_map.items()}, separators=(",", ":"))),
                )
                modified[did] = (csid, hex_map)
        return modified

    def buy_outfit_color_slot(
        self, sid: int, item_data_id: int, hex_colors: dict[int, str | None]
    ) -> dict[int, list[tuple[int, dict[int, str | None]]]]:
        did = int(item_data_id)
        hex_map = {int(k): v for k, v in hex_colors.items()}
        with self._write_tx():
            item_cnt = int(self.db.execute(
                "SELECT COUNT(*) FROM vd_outfit_color_slots WHERE sid=? AND data_id=?",
                (sid, did),
            ).fetchone()[0])
            total_cnt = int(self.db.execute(
                "SELECT COUNT(*) FROM vd_outfit_color_slots WHERE sid=?", (sid,)
            ).fetchone()[0])
            if item_cnt >= 32 or total_cnt >= 1024:
                raise ValueError("Outfit color slot capacity limit exceeded")
            row = self.db.execute(
                "SELECT COALESCE(MAX(color_slot_id), 0) FROM vd_outfit_color_slots "
                "WHERE sid=? AND data_id=?",
                (sid, did),
            ).fetchone()
            next_csid = int(row[0]) + 1
            self.db.execute(
                "INSERT INTO vd_outfit_color_slots(sid, data_id, color_slot_id, hex_colors_json) "
                "VALUES (?, ?, ?, ?)",
                (sid, did, next_csid, json.dumps({str(k): v for k, v in hex_map.items()}, separators=(",", ":"))),
            )
        return {did: [(next_csid, hex_map)]}

    def buy_outfit_shop_item(
        self, sid: int, data_id: int, catalog: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        did = int(data_id)
        now = _now_toz_ticks()
        changed_items: list[dict[str, Any]] = []
        color_add: dict[int, list[tuple[int, dict[int, str | None]]]] = {}
        with self._write_tx():
            self.db.execute(
                "INSERT INTO vd_outfit_shop(sid, data_id, buy_count) VALUES (?, ?, 1) "
                "ON CONFLICT(sid, data_id) DO UPDATE SET buy_count=buy_count + 1",
                (sid, did),
            )
            if str(did) in catalog:
                granted = self._insert_catalog_item_in_tx(sid, did, catalog, now)
                changed_items.append(granted)
                crows = self.db.execute(
                    "SELECT color_slot_id, hex_colors_json FROM vd_outfit_color_slots "
                    "WHERE sid=? AND data_id=? ORDER BY color_slot_id",
                    (sid, did),
                ).fetchall()
                if crows:
                    color_add[did] = [
                        (int(r[0]), {int(k): v for k, v in json.loads(r[1]).items()})
                        for r in crows
                    ]
                else:
                    default_hex = {1: "FFFFFFFF", 2: "FFFFFFFF", 3: "FFFFFFFF"}
                    self.db.execute(
                        "INSERT INTO vd_outfit_color_slots(sid, data_id, color_slot_id, hex_colors_json) "
                        "VALUES (?, ?, 0, ?)",
                        (sid, did, json.dumps({str(k): v for k, v in default_hex.items()}, separators=(",", ":"))),
                    )
                    color_add[did] = [(0, default_hex)]
        return {"changed_items": changed_items, "color_add": color_add}

    def get_outfit_color_slots_override(self, sid: int) -> bytes | None:
        rows = self.db.execute(
            "SELECT data_id, color_slot_id, hex_colors_json FROM vd_outfit_color_slots "
            "WHERE sid=? ORDER BY data_id, color_slot_id",
            (sid,),
        ).fetchall()
        if not rows:
            return None
        by_item: dict[int, list[tuple[int, dict[int, str | None]]]] = {}
        for did, csid, hj in rows:
            by_item.setdefault(int(did), []).append(
                (int(csid), {int(k): v for k, v in json.loads(hj).items()})
            )
        return encode_outfit_color_slot_pack(by_item)

    def get_outfit_shop_counts(self, sid: int) -> dict[int, int]:
        rows = self.db.execute(
            "SELECT data_id, buy_count FROM vd_outfit_shop WHERE sid=? ORDER BY data_id",
            (sid,),
        ).fetchall()
        return {int(r[0]): int(r[1]) for r in rows}

    # ---- Gesture Presets & Body Shapes CRUD ----

    def get_gesture_presets(self, sid: int) -> list[tuple[int, str | None, list[int]]]:
        rows = self.db.execute(
            "SELECT preset_id, name, slots_json FROM vd_gesture_presets WHERE sid=? ORDER BY preset_id",
            (sid,),
        ).fetchall()
        return [(int(r[0]), r[1], [int(x) for x in json.loads(r[2])]) for r in rows]

    def update_gesture_presets(
        self, sid: int, changed: list[tuple[int, str | None, list[int]] | None]
    ) -> list[tuple[int, str | None, list[int]]]:
        with self._write_tx():
            for entry in changed:
                if entry is None:
                    continue
                pid, name, slots = int(entry[0]), entry[1], [int(x) for x in entry[2]]
                self.db.execute(
                    "INSERT INTO vd_gesture_presets(sid, preset_id, name, slots_json) "
                    "VALUES (?, ?, ?, ?) ON CONFLICT(sid, preset_id) DO UPDATE SET "
                    "name=excluded.name, slots_json=excluded.slots_json",
                    (sid, pid, name, json.dumps(slots, separators=(",", ":"))),
                )
        return self.get_gesture_presets(sid)

    def _list_body_shapes_in_tx(
        self, sid: int
    ) -> list[tuple[int, int, int, str | None, int, dict[int, int]]]:
        rows = self.db.execute(
            "SELECT shape_id, style_type, limited_character_type, tag, skin_color_data_id, options_json "
            "FROM vd_body_shapes WHERE sid=? ORDER BY shape_id",
            (sid,),
        ).fetchall()
        return [
            (
                int(r[0]),
                int(r[1]),
                int(r[2]),
                r[3],
                int(r[4]),
                {int(k): int(v) for k, v in json.loads(r[5]).items()},
            )
            for r in rows
        ]

    def change_body_shape(self, sid: int, char_type: int, shape_id: int) -> bool:
        shape_int = int(shape_id)
        with self._write_tx():
            exists = self.db.execute(
                "SELECT style_type, limited_character_type FROM vd_body_shapes WHERE sid=? AND shape_id=?",
                (sid, shape_int),
            ).fetchone()
            if exists is None or int(exists[1]) not in (0, int(char_type)):
                return False
            self.db.execute(
                "INSERT INTO vd_body_shape_usages(sid, character_type, shape_id) VALUES (?, ?, ?) "
                "ON CONFLICT(sid, character_type) DO UPDATE SET shape_id=excluded.shape_id",
                (sid, int(char_type), shape_int),
            )
        return True

    def add_body_shapes(
        self,
        sid: int,
        char_type: int,
        add_infos: list[tuple[str | None, int, dict[int, int]] | None],
    ) -> list[tuple[int, int, int, str | None, int, dict[int, int]]]:
        added: list[tuple[int, int, int, str | None, int, dict[int, int]]] = []
        with self._write_tx():
            cnt = int(self.db.execute(
                "SELECT COUNT(*) FROM vd_body_shapes WHERE sid=?", (sid,)
            ).fetchone()[0])
            adding = sum(1 for info in add_infos if info is not None)
            if cnt + adding > 64:
                raise ValueError("Body shape capacity limit exceeded")
            row = self.db.execute(
                "SELECT COALESCE(MAX(shape_id), 0) FROM vd_body_shapes WHERE sid=?", (sid,)
            ).fetchone()
            next_id = max(int(row[0]) + 1, 1)
            for info in add_infos:
                if info is None:
                    continue
                tag, skin_id, opts = info[0], int(info[1]), {int(k): int(v) for k, v in info[2].items()}
                shape_id = next_id
                next_id += 1
                self.db.execute(
                    "INSERT INTO vd_body_shapes("
                    "sid, shape_id, style_type, limited_character_type, tag, skin_color_data_id, options_json) "
                    "VALUES (?, ?, 0, ?, ?, ?, ?)",
                    (sid, shape_id, int(char_type), tag, skin_id, json.dumps({str(k): v for k, v in opts.items()}, separators=(",", ":"))),
                )
                added.append((shape_id, 0, int(char_type), tag, skin_id, opts))
        return added

    def update_body_shapes(
        self,
        sid: int,
        update_infos: dict[int, tuple[int, str | None, int, dict[int, int]] | None],
    ) -> list[tuple[int, int, int, str | None, int, dict[int, int]]]:
        updated: list[tuple[int, int, int, str | None, int, dict[int, int]]] = []
        with self._write_tx():
            for raw_id, info in sorted(update_infos.items()):
                if info is None:
                    continue
                shape_id = int(info[0]) if int(info[0]) > 0 else int(raw_id)
                tag, skin_id, opts = info[1], int(info[2]), {int(k): int(v) for k, v in info[3].items()}
                existing = self.db.execute(
                    "SELECT style_type, limited_character_type FROM vd_body_shapes WHERE sid=? AND shape_id=?",
                    (sid, shape_id),
                ).fetchone()
                if existing is None or skin_id < 0:
                    continue
                st, lct = int(existing[0]), int(existing[1])
                self.db.execute(
                    "UPDATE vd_body_shapes SET tag=?, skin_color_data_id=?, options_json=? "
                    "WHERE sid=? AND shape_id=?",
                    (tag, skin_id, json.dumps({str(k): v for k, v in opts.items()}, separators=(",", ":")), sid, shape_id),
                )
                updated.append((shape_id, st, lct, tag, skin_id, opts))
        return updated

    def get_body_shape_pack_override(self, sid: int) -> bytes | None:
        shapes_list = self._list_body_shapes_in_tx(sid)
        if not shapes_list:
            return None
        shapes = {
            sid_: (st, lct, tag, skin, opts)
            for sid_, st, lct, tag, skin, opts in shapes_list
        }
        usage_rows = self.db.execute(
            "SELECT character_type, shape_id FROM vd_body_shape_usages WHERE sid=? ORDER BY character_type",
            (sid,),
        ).fetchall()
        usages = {int(r[0]): int(r[1]) for r in usage_rows}
        return encode_character_body_shape_pack(shapes=shapes, usages=usages)

    # ---- Character Create / Delete (Fresh Story 110101 Start) ----

    def create_character(self, uid: int, session: str, body: bytes) -> dict[str, Any]:
        req = parse_create(body)
        char_type = int(req["character_type"])
        if char_type not in (1, 2, 3, 4):
            raise ValueError(f"Unsupported playable character_type={char_type}")
        name = str(req["name"])
        raw_add_info = req["body_shape"]
        if raw_add_info and raw_add_info != b"\x01":
            shape_bytes = expand_local_body_shape(
                raw_add_info, shape_id=1, style_type=0, limited_character_type=0
            )
        else:
            shape_bytes = encode_character_body_shape(
                shape_id=1,
                style_type=0,
                limited_character_type=0,
                tag="",
                skin_color_data_id=3,
                options=_FALLBACK_BODY_OPTIONS,
            )
            raw_add_info = b""
        now = _now()
        req_sha = hashlib.sha256(body).hexdigest()
        base_fields = fresh_local_fields(
            character_type=char_type, shape=shape_bytes, local_season_id=1
        )
        with self._write_tx():
            existing = self.db.execute(
                "SELECT sid FROM local_characters WHERE local_uid=?", (str(uid),)
            ).fetchone()
            if existing is not None:
                raise ValueError("UID already owns a character")
            cur = self.db.execute(
                "INSERT INTO local_characters("
                "local_uid, name, character_type, body_shape, request_sha256, slot, created_utc) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (str(uid), name, char_type, raw_add_info, req_sha, b"", now),
            )
            sid = int(cur.lastrowid)
            slot = encode_slot(
                sid=sid,
                character_type=char_type,
                name=name,
                level=1,
                account_code="",
                difficulty=0,
                story_auto_progress=False,
                control_key_json="",
                account_options={},
            )
            self.db.execute("UPDATE local_characters SET slot=? WHERE sid=?", (slot, sid))
            self.db.execute(
                "INSERT INTO vd_base_entry_fields(sid, uid, fields_json, updated_utc) VALUES (?, ?, ?, ?)",
                (
                    sid,
                    str(uid),
                    json.dumps({k: v.hex() for k, v in base_fields.items()}, separators=(",", ":")),
                    now,
                ),
            )
            self.db.execute(
                "INSERT OR REPLACE INTO fw2_heads(sid, uid, session, level, epoch, slot_sha, entry_sha) "
                "VALUES (?, ?, ?, 2001, 0, ?, '')",
                (sid, str(uid), session, hashlib.sha256(slot).hexdigest()),
            )
            start_pos = struct.pack("<3f", 2151.68, 4347.31, -3233.29)
            self.db.execute(
                "INSERT INTO vd_world_state(sid, uid, level_id, epoch, pending_town_marker, "
                "town_baseline_pos, town_baseline_rev, updated_utc) VALUES (?, ?, 2001, 0, NULL, ?, 1, ?)",
                (sid, str(uid), start_pos, now),
            )
            self.db.execute(
                "INSERT OR REPLACE INTO fw2_positions(sid, level_id, epoch, position, revision) "
                "VALUES (?, 2001, 0, ?, 1)",
                (sid, start_pos),
            )
            self.db.execute(
                "INSERT INTO vd_story_state(sid, story_line, current_phase, current_done, "
                "goals_json, stories_json, contents_json, updated_utc) VALUES (?, 110101, 110101010, 0, ?, ?, ?, ?)",
                (
                    sid,
                    json.dumps([[1101010101, 0, False, 0]], separators=(",", ":")),
                    json.dumps([[110101, 1, 110101010]], separators=(",", ":")),
                    json.dumps([3, 10, 11, 12], separators=(",", ":")),
                    now,
                ),
            )
            self._ensure_multi_char_defaults_in_tx(sid, base_fields)
            self._unlock_safe_starter_outfits_in_tx(sid)
            self._ensure_default_gestures_in_tx(sid)
        self._base_fields_cache[sid] = base_fields
        return {"sid": sid, "slot": slot, "character_type": char_type, "name": name}

    def _ensure_default_gestures_in_tx(self, sid: int) -> None:
        default_gestures = (
            70101001,
            70101002,
            70101003,
            70101004,
            70101005,
            70101006,
            70201007,
            70201008,
        )
        owned = {
            int(r[0])
            for r in self.db.execute(
                "SELECT data_id FROM vd_inventory_items WHERE sid=? AND data_id BETWEEN 70000000 AND 71000000",
                (sid,),
            ).fetchall()
        }
        now_ticks = _now_toz_ticks()
        for gid in default_gestures:
            if gid in owned:
                continue
            db_id = self._next_item_db_id(sid)
            self.db.execute(
                "INSERT INTO vd_inventory_items("
                "sid, item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json) "
                "VALUES (?, ?, ?, ?, ?, 1, ?, ?, NULL)",
                (sid, db_id, ITEM_BASE, STORAGE_INVENTORY, gid, now_ticks, now_ticks),
            )

    def _unlock_safe_starter_outfits_in_tx(self, sid: int) -> None:
        cat_path = Path(__file__).resolve().parent / "data" / "item_catalog.json"
        if not cat_path.exists():
            return
        cat = json.loads(cat_path.read_text(encoding="utf-8"))
        def_path = Path(__file__).resolve().parent / "data" / "outfit_default_colors.json"
        default_colors = json.loads(def_path.read_text(encoding="utf-8")) if def_path.exists() else {}
        blocked = {10301043, 10304036, 10305036, 10306008}
        owned = {
            int(r[0])
            for r in self.db.execute(
                "SELECT data_id FROM vd_inventory_items WHERE sid=? AND type_id=?",
                (sid, OUTFIT_ITEM),
            ).fetchall()
        }
        now_ticks = _now_toz_ticks()
        extra = json.dumps(
            {
                "slot_raw32": 0,
                "equip_character_type_raw32": 0,
                "color_slot_id_raw32": 0,
                "accessory_states": [],
                "equip_datetime_raw64": 0,
            },
            separators=(",", ":"),
        )
        for k in sorted(cat, key=lambda x: int(x)):
            meta = cat[k]
            oid = int(k)
            if (
                int(meta.get("category", 0)) != 4
                or oid in blocked
                or oid in owned
            ):
                continue
            db_id = self._next_item_db_id(sid)
            self.db.execute(
                "INSERT INTO vd_inventory_items("
                "sid, item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json) "
                "VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)",
                (sid, db_id, OUTFIT_ITEM, STORAGE_INVENTORY, oid, now_ticks, now_ticks, extra),
            )
            raw_colors = default_colors.get(str(oid))
            colors_json = json.dumps(raw_colors, separators=(",", ":")) if raw_colors else "{}"
            self.db.execute(
                "INSERT OR IGNORE INTO vd_outfit_color_slots("
                "sid, data_id, color_slot_id, hex_colors_json) VALUES (?, ?, 0, ?)",
                (sid, oid, colors_json),
            )

    def delete_character(self, uid: int, sid: int) -> bool:
        target = int(sid)
        tables = (
            "local_characters",
            "fw2_heads",
            "fw2_positions",
            "vd_world_state",
            "vd_story_state",
            "vd_story_guard_hits",
            "vd_consumed_causes",
            "vd_campsite_activations",
            "vd_campsite_rpcs",
            "vd_story_handoffs",
            "vd_inventory_items",
            "vd_inventory_seeded",
            "vd_ability_slots",
            "vd_quick_slots",
            "vd_complete_guides",
            "vd_fellow_state",
            "vd_weapon_crafting",
            "vd_outfit_color_slots",
            "vd_outfit_shop",
            "vd_gesture_presets",
            "vd_body_shapes",
            "vd_body_shape_usages",
            "vd_item_seq",
            "vd_base_entry_fields",
            "vd_inscriptions",
            "vd_battle_pass_missions",
            "vd_battle_pass_rewards",
            "vd_boss_retry_points",
        )
        with self._write_tx():
            owner_row = self.db.execute(
                "SELECT sid FROM local_characters WHERE local_uid=?",
                (str(int(uid)),),
            ).fetchone()
            if owner_row is None or int(owner_row[0]) != target:
                return False
            for tbl in tables:
                if _table_exists(self.db, tbl):
                    self.db.execute(f'DELETE FROM "{tbl}" WHERE sid=?', (target,))
        self._base_fields_cache.pop(target, None)
        return True

    # ---- BossRetry MapPointPack persistence ----

    def record_boss_retry_point(
        self,
        sid: int,
        level_id: int,
        actor_label: str,
        *,
        retry_boss_data_id: int = 0,
        state: int = 2,
        increment_count: bool = False,
    ) -> None:
        with self._write_tx():
            row = self.db.execute(
                "SELECT retry_boss_data_id, retry_count FROM vd_boss_retry_points WHERE sid=? AND actor_label=?",
                (sid, actor_label),
            ).fetchone()
            if row is None:
                self.db.execute(
                    "INSERT INTO vd_boss_retry_points("
                    "sid, level_id, actor_label, retry_boss_data_id, state, retry_count, next_retry_ticks) "
                    "VALUES (?, ?, ?, ?, ?, ?, 0)",
                    (sid, int(level_id), actor_label, int(retry_boss_data_id), int(state), 1 if increment_count else 0),
                )
            else:
                new_count = int(row[1]) + (1 if increment_count else 0)
                boss_id = int(retry_boss_data_id) if retry_boss_data_id else int(row[0])
                self.db.execute(
                    "UPDATE vd_boss_retry_points SET retry_boss_data_id=?, state=?, retry_count=? "
                    "WHERE sid=? AND actor_label=?",
                    (boss_id, int(state), new_count, sid, actor_label),
                )

    def get_boss_retry_points(self, sid: int) -> list[tuple[int, str, int, int, int]]:
        rows = self.db.execute(
            "SELECT retry_boss_data_id, actor_label, state, retry_count, next_retry_ticks "
            "FROM vd_boss_retry_points WHERE sid=? ORDER BY level_id, actor_label",
            (sid,),
        ).fetchall()
        return [(int(r[0]), str(r[1]), int(r[2]), int(r[3]), int(r[4])) for r in rows]

    # ---- Inscription CRUD ----

    def query_inscriptions(self, sid: int) -> dict[int, tuple[int, int, int]]:
        rows = self.db.execute(
            "SELECT ins_id, enhance, equip_slot FROM vd_inscriptions WHERE sid=? ORDER BY ins_id",
            (sid,),
        ).fetchall()
        return {
            idx + 1: (int(r[0]), int(r[1]), int(r[2]))
            for idx, r in enumerate(rows)
        }

    def enhance_inscription(self, sid: int, ins_id: int) -> tuple[int, int, int]:
        iid = int(ins_id)
        with self._write_tx():
            row = self.db.execute(
                "SELECT enhance, equip_slot FROM vd_inscriptions WHERE sid=? AND ins_id=?",
                (sid, iid),
            ).fetchone()
            new_enh = 1 if row is None else int(row[0]) + 1
            eq_slot = 0 if row is None else int(row[1])
            self.db.execute(
                "INSERT INTO vd_inscriptions(sid, ins_id, enhance, equip_slot) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(sid, ins_id) DO UPDATE SET enhance=excluded.enhance",
                (sid, iid, new_enh, eq_slot),
            )
        return (iid, new_enh, eq_slot)

    # ---- BattlePass CRUD ----

    def get_battle_pass_state(
        self, sid: int, season_id: int = 1
    ) -> tuple[list[tuple[int, int]], list[tuple[int, None]]]:
        mrows = self.db.execute(
            "SELECT mission_id, count FROM vd_battle_pass_missions "
            "WHERE sid=? AND season_id=? ORDER BY mission_id",
            (sid, int(season_id)),
        ).fetchall()
        rrows = self.db.execute(
            "SELECT reward_id FROM vd_battle_pass_rewards "
            "WHERE sid=? AND season_id=? ORDER BY reward_id",
            (sid, int(season_id)),
        ).fetchall()
        return (
            [(int(r[0]), int(r[1])) for r in mrows],
            [(int(r[0]), None) for r in rrows],
        )

    def has_battle_pass_state(self, sid: int) -> bool:
        return (
            self.db.execute(
                "SELECT 1 FROM vd_battle_pass_rewards WHERE sid=? LIMIT 1", (sid,)
            ).fetchone()
            is not None
            or self.db.execute(
                "SELECT 1 FROM vd_battle_pass_missions WHERE sid=? LIMIT 1", (sid,)
            ).fetchone()
            is not None
        )

    def receive_battle_pass_reward(
        self, sid: int, reward_id: int, season_id: int = 1
    ) -> tuple[bool, int]:
        rid = int(reward_id)
        with self._write_tx():
            exists = self.db.execute(
                "SELECT 1 FROM vd_battle_pass_rewards WHERE sid=? AND season_id=? AND reward_id=?",
                (sid, int(season_id), rid),
            ).fetchone()
            if exists is not None:
                return False, 241  # FailedBattlePassAlreadyRewarded
            self.db.execute(
                "INSERT INTO vd_battle_pass_rewards(sid, season_id, reward_id, received_utc) "
                "VALUES (?, ?, ?, ?)",
                (sid, int(season_id), rid, _now()),
            )
        return True, 0

    def receive_all_battle_pass_rewards(
        self, sid: int, season_id: int = 1
    ) -> list[tuple[int, None]]:
        _, received = self.get_battle_pass_state(sid, season_id)
        return received
