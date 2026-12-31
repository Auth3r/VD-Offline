"""Clean, fast SQLite game state store with one-time seeding from existing e5 saves."""
from collections import Counter, deque
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from vd_server import DATA
from vd_server.errors import BusinessRejected
from vd_server.rules import (
    BATTLE_PASS, FINAL_PHASE, ICEVALLEY_CHEST_LOOT_ROTATION, LOOT_OBJECTS, MISSION_BOSSES,
    MISSION_CLEAR_BLUEPRINT, PASS_MISSIONS, PASS_OBJECTIVES, PASS_TIERS,
    PHASE_CLEAR_BLUEPRINTS, PHASE_CLEAR_CONTENT_UNLOCKS,
    RETRY_BOSSES, RETRY_BOSS_LOOT_ROTATION, RETRY_IDS, RUINS_LOOT_ROTATION, WEAPON_RECIPES,
)
from vd_server.wire import (
    BATTLE_ITEM,
    CAMP_LOCATIONS,
    ITEM_ABILITY_POINT,
    ITEM_BASE,
    ITEM_FLOVIAN_FLASK,
    MAX_ENTRIES,
    MAX_INVENTORY_ITEMS,
    OUTFIT_ITEM,
    STORAGE_INVENTORY,
    STORAGE_WAREHOUSE,
    decode_ability_pack,
    decode_character_body_shape_pack,
    decode_entry_story_prefix,
    decode_item_query_result,
    decode_outfit_color_slot_pack,
    encode_character_body_shape,
    encode_character_body_shape_pack,
    encode_item_query_result,
    encode_outfit_color_slot_pack,
    encode_slot,
    expand_local_body_shape,
    fresh_local_fields,
    map_point_target_level,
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
        mission_boss_jid INTEGER,
        active_retry_label TEXT,
        ruins_drop_count INTEGER NOT NULL DEFAULT 0,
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
    """CREATE TABLE IF NOT EXISTS vd_collected_loot (
        sid INTEGER NOT NULL,
        level_id INTEGER NOT NULL,
        actor_label TEXT NOT NULL,
        journal_event_id INTEGER NOT NULL,
        PRIMARY KEY (sid, level_id, actor_label)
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
DEFAULT_WEAPON_IDS = tuple(did for weapons in DEFAULT_CHAR_WEAPONS.values() for _, did, _ in weapons)
# DT_OutfitShopData_TEMP joined to its SellItem rows, and the retained
# loaded-outfit-defaults character restrictions, subtypes and equip parts.
OUTFIT_GOODS = {int(k): v for k, v in json.loads((DATA / "outfit_goods.json").read_text(encoding="utf-8")).items()}
OUTFIT_FIT = {int(k): v for k, v in json.loads((DATA / "outfit_fit.json").read_text(encoding="utf-8")).items()}
OUTFIT_COLORS = json.loads((DATA / "outfit_default_colors.json").read_text(encoding="utf-8"))
ACCOUNT_LEVELS = json.loads((DATA / "account_levels.json").read_text(encoding="utf-8"))
ITEM_ACCOUNT_EXP = 50101001
ACCOUNT_MAX_EXP = max(row["require_exp"] for row in ACCOUNT_LEVELS if row["exp_item_id"] == ITEM_ACCOUNT_EXP)

MONSTER_LOOT_ROTATION: tuple[tuple[tuple[int, int], ...], ...] = (
    # Existing local balance for the ruins. The packet has no NPC template or reward-group ID.
    ((30101001, 10), (ITEM_ACCOUNT_EXP, 83), (40202008, 1)),
    ((30101001, 11), (ITEM_ACCOUNT_EXP, 83), (20101003, 1)),
    ((30101001, 45), (ITEM_ACCOUNT_EXP, 166), (40202002, 1)),
    ((30101001, 52), (ITEM_ACCOUNT_EXP, 166), (40202008, 1), (ITEM_ABILITY_POINT, 1)),
)
ICEVALLEY_LOOT_ROTATION: tuple[tuple[tuple[int, int], ...], ...] = (
    # Official DT_RewardData Lv10-12 normal (40010000/41010000/41012000) & elite (50010000/51010000/51012000).
    ((30101001, 14), (ITEM_ACCOUNT_EXP, 122), (40202008, 1)),
    ((30101001, 15), (ITEM_ACCOUNT_EXP, 134), (20101003, 1)),
    ((30101001, 60), (ITEM_ACCOUNT_EXP, 250), (40202002, 1)),
    ((30101001, 68), (ITEM_ACCOUNT_EXP, 275), (40202008, 1), (ITEM_ABILITY_POINT, 1)),
)
ITEM_CATALOG = json.loads((DATA / "item_catalog.json").read_text(encoding="utf-8"))
ABILITY_CATALOG = json.loads((DATA / "ability_catalog.json").read_text(encoding="utf-8"))
SLOT_PERKS = {int(k): tuple(v) for k, v in json.loads((DATA / "ability_slot_perks.json").read_text(encoding="utf-8")).items()}
PERKS = {(row["group"], row["level"]): row for row in json.loads((DATA / "perks.json").read_text(encoding="utf-8"))}
BLOCKED_OUTFITS = {10301043, 10304036, 10305036, 10306008}
GESTURE_IDS = frozenset(
    int(r["ItemData_ID"]) for r in json.loads((DATA / "gestures.json").read_text(encoding="utf-8"))
)
# DT_QuickMenuData_ReservedSlot, preset 1 in SlotNum order. These are also
# the eight starter items in DT_DefaultGiveItemData, never the wire slot IDs.
RESERVED_GESTURES = (70101001, 70101002, 70101003, 70101004, 70101005, 70101006, 70201007, 70201008)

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


def _row_to_item_dict(
    row: tuple[Any, ...], *, extra: dict[str, Any] | None = None
) -> dict[str, Any]:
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
    if extra is not None or extra_json is not None:
        if extra is None:
            extra = json.loads(extra_json)
        item.update(extra)
        if extra.get("accessory_states"):
            # Older option updates could store signed states that cannot be sent as u32.
            states = []
            for key, value in extra["accessory_states"]:
                if (type(key) is not int or type(value) is not int
                        or not 0 <= key <= 0xFFFFFFFF or not 0 <= value <= 0xFFFFFFFF):
                    raise BusinessRejected("Outfit accessory outside inventory range")
                states.append((key, value))
            item["accessory_states"] = states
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
        self.profile_dir = Path(profile_dir).resolve(strict=True)
        self.char_path = self.profile_dir / "characters.sqlite3"
        self.journal_path = self.profile_dir / "gameplay-events.sqlite3"
        if not self.char_path.is_file() or not self.journal_path.is_file():
            raise FileNotFoundError("Profile lacks characters.sqlite3 or gameplay-events.sqlite3")

        self.db = sqlite3.connect(str(self.char_path), timeout=10, isolation_level=None)
        self.jdb = sqlite3.connect(str(self.journal_path), timeout=10, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.jdb.execute("PRAGMA journal_mode=WAL")
        self.jdb.execute("PRAGMA synchronous=NORMAL")
        self.jdb.execute("PRAGMA busy_timeout=5000")

        self.sql_counts: Counter[str] = Counter()
        self.item_catalog = ITEM_CATALOG
        if track_sql:
            self.db.set_trace_callback(self._trace_sql)
            self.jdb.set_trace_callback(self._trace_sql)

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
            world_columns = {c[1] for c in self.db.execute("PRAGMA table_info(vd_world_state)")}
            if "mission_boss_jid" not in world_columns:
                self.db.execute("ALTER TABLE vd_world_state ADD COLUMN mission_boss_jid INTEGER")
            if "active_retry_label" not in world_columns:
                self.db.execute("ALTER TABLE vd_world_state ADD COLUMN active_retry_label TEXT")
            if "ruins_drop_count" not in world_columns:
                self.db.execute("ALTER TABLE vd_world_state ADD COLUMN ruins_drop_count INTEGER NOT NULL DEFAULT 0")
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
        self._upgrade_battle_items(sid, [
            (db_id, data_id) for db_id, data_id in rows if _item_type_id(data_id, catalog) == BATTLE_ITEM
        ])

    def _upgrade_battle_items(self, sid: int, to_upgrade: list[tuple[int, int]]) -> None:
        if not to_upgrade:
            return
        # Flask creation already owns a transaction. An inventory query does not.
        with nullcontext() if self.db.in_transaction else self._write_tx():
            changed = self.db.executemany(
                "UPDATE vd_inventory_items SET type_id=? WHERE sid=? AND item_db_id=? AND type_id=? AND data_id=?",
                ((BATTLE_ITEM, sid, db_id, ITEM_BASE, data_id) for db_id, data_id in to_upgrade),
            )
            if changed.rowcount != len(to_upgrade):
                raise ValueError("Battle item changed during inventory migration")

    def query_owned_inventory(
        self,
        uid: int,
        sid: int,
        item_catalog: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        self.require_owned_sid(uid, sid)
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
            # Reuse the query rows. Migrate legacy types only after the full reply encodes.
            items, to_upgrade = [], []
            try:
                for row in rows:
                    item = _row_to_item_dict(row)
                    if (row[1] == ITEM_BASE and item_catalog is not None
                            and _item_type_id(row[3], item_catalog) == BATTLE_ITEM):
                        item["type"] = ITEM_TYPE_BATTLE
                        to_upgrade.append((row[0], row[3]))
                    items.append(item)
            except BusinessRejected:
                response = encode_item_query_result(
                    sid=sid, result_raw32=1, items=None, selector=1
                )
                return {"response": response, "items_count": None}
            response = encode_item_query_result(
                sid=sid, result_raw32=0, items=items, selector=1
            )
            self._upgrade_battle_items(sid, to_upgrade)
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
        return {k: bytes.fromhex(v) for k, v in raw.items()}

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
                "SELECT level_id, epoch, pending_town_marker, town_baseline_pos, active_retry_label "
                "FROM vd_world_state WHERE sid=?",
                (sid,),
            ).fetchone()
            level_id, epoch, pending_marker, town_baseline_pos, active_retry = wrow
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
            camps = self.get_campsites(sid)
            boss_retries = self.get_boss_retry_points(sid)
            if active_retry is not None and (map_point_target_level(active_retry) != level_id or not any(
                label == active_retry and count > 0 for _, label, _, count, _ in boss_retries
            )):
                raise ValueError("Active retry does not belong to the saved world")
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
            "active_retry_label": active_retry,
        }

    def get_world_state(self, sid: int) -> dict[str, Any]:
        row = self.db.execute(
            "SELECT level_id, epoch, pending_town_marker, town_baseline_pos, town_baseline_rev, mission_boss_jid "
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
            "mission_boss_jid": row[5],
        }

    def get_latest_town_position(self, sid: int) -> bytes | None:
        row = self.db.execute(
            "SELECT position FROM fw2_positions WHERE sid=? AND level_id=2001 ORDER BY epoch DESC LIMIT 1",
            (sid,),
        ).fetchone()
        if row is not None:
            return row[0]
        row = self.db.execute(
            "SELECT town_baseline_pos, town_baseline_rev FROM vd_world_state WHERE sid=?", (sid,)
        ).fetchone()
        return row[0] if row is not None and int(row[1]) > 0 else None

    def current_phase_status(self, sid: int) -> tuple[int, bool]:
        row = self.db.execute(
            "SELECT current_phase, current_done FROM vd_story_state WHERE sid=?", (sid,)
        ).fetchone()
        if row is None or row[1] not in (0, 1):
            raise ValueError("Missing or invalid story phase")
        return int(row[0]), bool(row[1])

    def get_story_state(self, sid: int) -> dict[str, Any]:
        row = self.db.execute(
            "SELECT story_line, current_phase, current_done, goals_json, stories_json, contents_json "
            "FROM vd_story_state WHERE sid=?",
            (sid,),
        ).fetchone()
        if row is None:
            raise ValueError("Story state missing for sid")
        if row[2] not in (0, 1):
            raise ValueError("Invalid story completion flag")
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
                "SELECT w.epoch, w.town_baseline_pos FROM vd_world_state w JOIN fw2_heads h ON h.sid=w.sid "
                "WHERE w.sid=? AND h.session=? AND h.epoch=w.epoch AND h.level=w.level_id AND h.uid=w.uid",
                (sid, session),
            ).fetchone()
            if wrow is None:
                raise ValueError("Level transition requires the current session and world head")
            new_epoch = int(wrow[0]) + 1
            now = _now()
            self.db.execute(
                "UPDATE vd_world_state SET level_id=?, epoch=?, pending_town_marker=?, "
                "mission_boss_jid=NULL, active_retry_label=NULL, updated_utc=? WHERE sid=?",
                (lvl, new_epoch, pending, now, sid),
            )
            self.db.execute(
                "UPDATE fw2_heads SET session=?, level=?, epoch=? WHERE sid=?",
                (session, lvl, new_epoch, sid),
            )
            if marker in CAMP_LOCATIONS.get(lvl, ()):
                self._visit_camp_in_tx(sid, lvl, marker, now, require_existing=True)
        return {"level_id": lvl, "epoch": new_epoch, "town_baseline_pos": wrow[1]}

    def record_mission_events(
        self, sid: int, level_id: int, epoch: int, jid: int, monster_id: int | None,
        guide_ids: tuple[int, ...],
    ) -> tuple[bool, list[dict[str, Any]]]:
        """Save guides with the event, even after this visit's unique boss kill."""
        if level_id not in MISSION_BOSSES or (monster_id is not None and MISSION_BOSSES[level_id] != monster_id):
            raise BusinessRejected("Invalid mission event")
        with self._write_tx():
            if guide_ids:
                if not self.db.execute(
                    "SELECT 1 FROM vd_world_state WHERE sid=? AND level_id=? AND epoch=?", (sid, level_id, epoch)
                ).fetchone():
                    raise BusinessRejected("Stale mission visit")
                self._record_complete_guides_in_tx(sid, guide_ids)
            if monster_id is None:
                return False, []
            first = self.db.execute(
                "UPDATE vd_world_state SET mission_boss_jid=?, updated_utc=? "
                "WHERE sid=? AND level_id=? AND epoch=? AND mission_boss_jid IS NULL",
                (jid, _now(), sid, level_id, epoch),
            )
            if not first.rowcount:
                return False, []
            self.db.execute(
                "INSERT INTO vd_consumed_causes(sid, journal_event_id, kind) VALUES (?, ?, ?)",
                (sid, jid, f"mission_boss_{level_id}_{monster_id}"),
            )
            items = self._pass_progress_in_tx(sid, [(1, str(monster_id), 1)])
            items.extend(self._grant_blueprints_in_tx(sid, [MISSION_CLEAR_BLUEPRINT]))
            return True, items

    def commit_town_return(self, sid: int, session: str, marker: str) -> dict[str, Any]:
        return self.commit_level_transition(sid, session, 2001, marker)

    def save_position(self, sid: int, level_id: int, epoch: int, pos_bytes: bytes, *, session: str) -> dict[str, Any]:
        with self._write_tx():
            head = self.db.execute(
                "SELECT p.position,p.revision,w.pending_town_marker FROM vd_world_state w "
                "JOIN fw2_heads h ON h.sid=w.sid AND h.uid=w.uid AND h.epoch=w.epoch AND h.level=w.level_id "
                "LEFT JOIN fw2_positions p ON p.sid=w.sid AND p.level_id=w.level_id AND p.epoch=w.epoch "
                "WHERE w.sid=? AND w.level_id=? AND w.epoch=? AND h.session=?",
                (sid, level_id, epoch, session),
            ).fetchone()
            if head is None:
                raise ValueError("Position does not belong to the current world and session")
            changed = head[0] != pos_bytes
            revision = 1 if head[1] is None else int(head[1]) + int(changed)
            if changed:
                self.db.execute(
                    "INSERT INTO fw2_positions(sid, level_id, epoch, position, revision) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(sid, level_id, epoch) DO UPDATE SET position=excluded.position, revision=excluded.revision",
                    (sid, level_id, epoch, pos_bytes, revision),
                )
            if level_id == 2001 and head[2] is not None:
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

    def unlock_contents(self, sid: int, content_ids: list[int], *, restore_flask=False):
        """Restore prior milestones without preventing Entry when an old bag is full."""
        with self._write_tx():
            if restore_flask or 6 in content_ids:
                flask = self._ensure_flovian_flask_in_tx(sid)
                if flask is None:
                    content_ids = [cid for cid in content_ids if cid != 6]
            else:
                flask = None
            added = self._unlock_contents_in_tx(sid, content_ids) if content_ids else []
            return added, flask

    def _unlock_contents_in_tx(self, sid: int, targets: list[int] | tuple[int, ...]) -> list[int]:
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
        return bool(self.unlock_contents(sid, [8])[0])

    def commit_goal_events(
        self, sid: int, jid: int, *, phase_id: int | None = None,
        goal_ids: list[int] | tuple[int, ...] = (), phase_goal_ids: list[int] | tuple[int, ...] = (),
        killed: tuple[int, ...] = (), retry: tuple[str, int] | None = None,
        pickup: tuple[int, int, str] | None = None, normal_count: int = 0,
        camp: tuple[int, str, str | None] | None = None,
        guide_ids: tuple[int, ...] = (), guide_unlocks: tuple[int, ...] = (),
    ) -> tuple[list[tuple[int, int, bool, int]], bool, list[dict[str, Any]], tuple | None, tuple | None, bool, list[int]]:
        """Persist the effects of a single accepted goal frame before its first reply."""
        targets = list(dict.fromkeys(int(g) for g in goal_ids))
        if bool(targets) != (phase_id is not None):
            raise ValueError("Story goals require an active phase")
        with self._write_tx():
            goals, all_done = [], False
            if targets:
                goals, all_done = self._complete_goals_in_tx(sid, phase_id, targets, jid, phase_goal_ids)
            elif killed and not retry:
                self.db.execute(
                    "INSERT INTO vd_consumed_causes(sid,journal_event_id,kind) VALUES (?,?,?)",
                    (sid, jid, "field_boss_" + "_".join(map(str, killed))),
                )
            if retry:
                label, epoch = retry
                self._end_retry_in_tx(sid, label, epoch)
                boss = RETRY_BOSSES[label][1]
                if not targets:
                    self.db.execute(
                        "INSERT INTO vd_consumed_causes(sid, journal_event_id, kind) VALUES (?, ?, ?)",
                        (sid, jid, f"retry_boss_{boss}"),
                    )
                killed = tuple(dict.fromkeys((*killed, boss)))
            actions = [(1, str(mid), 1) for mid in killed]
            if normal_count:
                actions.append((16, "Normal", normal_count))
            if all_done:
                actions.append((11, str(phase_id), 1))
            loot = self._collect_loot_in_tx(sid, *pickup, jid, actions) if pickup else None
            # A newly collected item settles all actions once, including any point-item update.
            items = self._pass_progress_in_tx(sid, actions) if loot is None else []
            if all_done and phase_id in PHASE_CLEAR_BLUEPRINTS:
                items.extend(self._grant_blueprints_in_tx(sid, [PHASE_CLEAR_BLUEPRINTS[phase_id]]))
            milestone = None
            if all_done and phase_id in PHASE_CLEAR_CONTENT_UNLOCKS:
                added = self._unlock_contents_in_tx(sid, list(PHASE_CLEAR_CONTENT_UNLOCKS[phase_id]))
                flask = self._ensure_flovian_flask_in_tx(sid) if 6 in added else None
                if 6 in added and flask is None:
                    raise BusinessRejected("No space for the story flask")
                milestone = (added, flask)
            created = False
            if camp is not None:
                level_id, name, receipt = camp
                created = self._visit_camp_in_tx(sid, level_id, name, _now(), require_existing=False, receipt=receipt)
            if guide_ids:
                self._record_complete_guides_in_tx(sid, guide_ids)
            added_guides = self._unlock_contents_in_tx(sid, guide_unlocks) if guide_unlocks else []
            return goals, all_done, items, loot, milestone, created, added_guides

    def _complete_goals_in_tx(self, sid, phase_id, targets, jid, phase_goal_ids):
        row = self.db.execute(
            "SELECT current_phase, current_done, goals_json, stories_json FROM vd_story_state WHERE sid=?",
            (sid,),
        ).fetchone()
        if row is None or int(row[0]) != phase_id or int(row[1]) != 0:
            raise ValueError("Current phase is not pending completion")
        goals = [list(g) for g in json.loads(row[2])]
        by_id = {int(g[0]): g for g in goals}
        for gid in targets:
            g = by_id.get(gid)
            if g is None or g[2] or gid not in phase_goal_ids:
                raise ValueError("Goal is missing, already completed or outside the current phase")
            g[1] = 1
            g[2] = True
        done_set = {int(g[0]) for g in goals if bool(g[2])}
        all_done = all(int(gid) in done_set for gid in phase_goal_ids)
        self.db.execute(
            "INSERT INTO vd_consumed_causes(sid, journal_event_id, kind) VALUES (?, ?, ?)",
            (sid, jid, f"complete_{phase_id}_" + "_".join(map(str, targets))),
        )
        if all_done and phase_id == FINAL_PHASE:
            stories = json.loads(row[3])
            for story in stories:
                if story == [110112, 1, FINAL_PHASE]:
                    story[1] = 2
                    break
            else:
                raise ValueError("Missing active terminal story")
            self.db.execute(
                "UPDATE vd_story_state SET stories_json=? WHERE sid=?",
                (json.dumps(stories, separators=(",", ":")), sid),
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
        goals, done, *_ = self.commit_goal_events(
            sid, jid, phase_id=phase_id, goal_ids=(goal_id,), phase_goal_ids=phase_goal_ids,
        )
        return goals, done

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
            # A failed first send can have delivered bytes. Entry reconciles
            # that handoff without reserving it again or rewriting the receipt.
            return self.db.execute(
                "INSERT INTO vd_story_handoffs(sid, from_story, to_story, frames_sent, outcome, "
                "error_type, created_utc, outcome_utc) VALUES (?, ?, ?, 0, 'uncertain', NULL, ?, NULL) "
                "ON CONFLICT(sid, from_story) DO NOTHING",
                (sid, from_story, to_story, _now()),
            ).rowcount == 1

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
                "SELECT to_story FROM vd_story_handoffs WHERE sid=? AND from_story=?",
                (sid, from_story),
            ).fetchone()
            if existing is not None and int(existing[0]) != int(to_story):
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
            # Preserve any existing receipt, including a failed first frame.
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
            claimed = self.db.execute(
                "UPDATE vd_story_handoffs SET frames_sent=?, outcome=?, error_type=?, outcome_utc=? "
                "WHERE sid=? AND from_story=? AND to_story=? AND outcome='uncertain' "
                "AND frames_sent=0 AND error_type IS NULL AND outcome_utc IS NULL",
                (frames_sent, outcome, error_type, now, sid, from_story, to_story),
            ).rowcount
            if claimed != 1:
                raise ValueError("Story handoff missing or already finalized")
            if outcome == "sent" and not self._advance_story_handoff_in_tx(
                sid, from_story, from_phase=from_phase, to_story=to_story,
                to_phase=to_phase, to_goal_ids=to_goal_ids, now=now,
            ):
                raise ValueError("Completed handoff no longer matches the active phase")
        return outcome

    def reserve_campsite_rpc(self, sid: int, level_id: int, network_id: int) -> str:
        import uuid

        receipt_ref = uuid.uuid4().hex
        now = _now()
        with self._write_tx():
            self.db.execute(
                "INSERT INTO vd_campsite_rpcs(receipt_ref, sid, level_id, campsite_name, "
                "network_id, outcome, error_type, created_utc, outcome_utc) "
                "VALUES (?, ?, ?, ?, ?, 'uncertain', NULL, ?, NULL)",
                (receipt_ref, sid, level_id, "", network_id, now),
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

    def _visit_camp_in_tx(
        self, sid: int, level_id: int, name: str, now: str, *, require_existing: bool, receipt: str | None = None
    ) -> bool:
        if name not in CAMP_LOCATIONS.get(level_id, ()):
            raise ValueError("Unknown campsite for this level")
        if receipt:
            bound = self.db.execute(
                "UPDATE vd_campsite_rpcs SET campsite_name=? WHERE receipt_ref=? AND sid=? AND level_id=? "
                "AND outcome='sent' AND campsite_name=''",
                (name, receipt, sid, level_id),
            )
            if bound.rowcount != 1:
                raise ValueError("Campsite receipt is not pending a name")
        visited = self.db.execute(
            "UPDATE vd_campsite_activations SET created_utc=? WHERE sid=? AND level_id=? AND campsite_name=?",
            (now, sid, level_id, name),
        )
        if visited.rowcount:
            return False
        if require_existing:
            raise ValueError("Travel requires an activated campsite")
        self.db.execute(
            "INSERT INTO vd_campsite_activations(sid, level_id, campsite_name, created_utc) VALUES (?, ?, ?, ?)",
            (sid, level_id, name, now),
        )
        return True

    def record_campsite_activation(
        self, sid: int, level_id: int, campsite_name: str, *,
        receipt: str | None = None, require_existing: bool = False,
    ) -> bool:
        with self._write_tx():
            return self._visit_camp_in_tx(sid, level_id, campsite_name, _now(),
                                          require_existing=require_existing, receipt=receipt)

    def get_campsites(self, sid: int) -> list[str]:
        return [name for level, name in self.db.execute(
            "SELECT level_id, campsite_name FROM vd_campsite_activations WHERE sid=? ORDER BY level_id, campsite_name",
            (sid,),
        ) if name in CAMP_LOCATIONS.get(level, ())]

    def get_latest_campsite(self, sid: int, level_id: int) -> str | None:
        rows = self.db.execute(
            "SELECT campsite_name FROM vd_campsite_activations "
            "WHERE sid=? AND level_id=? ORDER BY created_utc DESC, rowid DESC",
            (sid, level_id),
        )
        return next((name for name, in rows if name in CAMP_LOCATIONS.get(level_id, ())), None)

    def enter_campsite(self, sid: int, level_id: int, name: str) -> list[dict[str, Any]]:
        with self._write_tx():
            if not self.db.execute(
                "SELECT 1 FROM vd_campsite_activations WHERE sid=? AND level_id=? AND campsite_name=?",
                (sid, level_id, name),
            ).fetchone():
                raise BusinessRejected("Campsite has not been activated")
            return self._pass_progress_in_tx(sid, [(27, "", 1)])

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

    def _reserve_item_ids_in_tx(self, sid: int, count: int = 1) -> int | None:
        """Reserve a contiguous range, keeping deleted IDs retired and the bag encodable."""
        if count < 1 or not self.db.in_transaction:
            raise ValueError("Item IDs require a positive count in a write transaction")
        row = self.db.execute(
            "INSERT INTO vd_item_seq(sid,next_db_id) "
            "SELECT :sid, COALESCE(MAX(item_db_id),0)+1+:count FROM vd_inventory_items "
            "WHERE sid=:sid HAVING COUNT(*)+:count <= :capacity "
            "ON CONFLICT(sid) DO UPDATE SET next_db_id=max(next_db_id+:count,excluded.next_db_id) "
            "RETURNING next_db_id-:count",
            {"sid": sid, "count": count, "capacity": MAX_INVENTORY_ITEMS},
        ).fetchone()
        return None if row is None else row[0]

    def get_collected_loot(self, sid: int, level_id: int) -> set[str]:
        return {label for label, in self.db.execute(
            "SELECT actor_label FROM vd_collected_loot WHERE sid=? AND level_id=?", (sid, level_id)
        )}

    def collect_loot(self, sid: int, level_id: int, epoch: int, label: str):
        with self._write_tx():
            return self._collect_loot_in_tx(sid, level_id, epoch, label, 0, [])

    def _collect_loot_in_tx(self, sid: int, level_id: int, epoch: int, label: str, jid: int, actions):
        point = LOOT_OBJECTS.get(label)
        if point is None or point[0] != level_id:
            return None
        first = self.db.execute(
            "INSERT INTO vd_collected_loot(sid, level_id, actor_label, journal_event_id) "
            "SELECT sid, level_id, ?, ? FROM vd_world_state WHERE sid=? AND level_id=? AND epoch=? "
            "ON CONFLICT(sid, level_id, actor_label) DO NOTHING",
            (label, jid, sid, level_id, epoch),
        )
        if not first.rowcount:
            return None
        grants = ()
        if level_id in (1001, 1002):
            rotation = ICEVALLEY_CHEST_LOOT_ROTATION if level_id == 1002 else RUINS_LOOT_ROTATION
            count, = self.db.execute(
                "SELECT count(*) FROM vd_collected_loot WHERE sid=? AND level_id=?", (sid, level_id)
            ).fetchone()
            grants = rotation[(count - 1) % len(rotation)]
        actions.append((20, str(level_id), 1))
        return self._grant_drops_in_tx(sid, grants, actions)

    def grant_ruins_drop(self, sid: int, epoch: int, jid: int):
        # Advance the existing local drop rotation only when all rewards commit.
        # Legacy profiles have no durable counter. Do not infer it from unrelated kills.
        with self._write_tx():
            row = self.db.execute(
                "UPDATE vd_world_state SET ruins_drop_count=ruins_drop_count+(active_retry_label IS NULL), updated_utc=? "
                "WHERE sid=? AND level_id IN (1001, 1002) AND epoch=? "
                "RETURNING ruins_drop_count, level_id, active_retry_label", (_now(), sid, epoch),
            ).fetchone()
            if row is None:
                raise ValueError("Ruins drop no longer belongs to the active world")
            self.db.execute(
                "INSERT INTO vd_consumed_causes(sid,journal_event_id,kind) VALUES (?,?,?)",
                (sid, jid, "ruins_drop"),
            )
            count, level_id, retry = row
            if retry is not None:
                # Use this rift's persisted attempt number without shifting normal drops.
                count, = self.db.execute(
                    "SELECT retry_count FROM vd_boss_retry_points WHERE sid=? AND level_id=? AND actor_label=?",
                    (sid, level_id, retry),
                ).fetchone()
                rotation = RETRY_BOSS_LOOT_ROTATION[level_id]
            else:
                rotation = ICEVALLEY_LOOT_ROTATION if level_id == 1002 else MONSTER_LOOT_ROTATION
            grants = rotation[(count - 1) % len(rotation)]
            previous = self.get_account_exp(sid)
            # Account XP has a single level cap. Never spill into a second
            # inventory stack or adjust an existing over-cap save downwards.
            room = ACCOUNT_MAX_EXP - previous
            grants = [(did, min(amount, room) if did == ITEM_ACCOUNT_EXP else amount)
                      for did, amount in grants if did != ITEM_ACCOUNT_EXP or room > 0]
            changed, rewards, unlocked = self._grant_drops_in_tx(sid, grants, [])
            current = previous + rewards[STORAGE_INVENTORY].get(ITEM_ACCOUNT_EXP, 0)
            return changed, rewards, unlocked, self._level_for_exp(previous), self._level_for_exp(current)

    def _grant_drops_in_tx(self, sid, grants, actions):
        changed, rewards, unlocked = [], {}, []
        if grants:
            changed, rewards = self._grant_items_in_tx(sid, grants, self.item_catalog)
            if ITEM_ABILITY_POINT in rewards.get(STORAGE_INVENTORY, {}):
                unlocked = self._unlock_contents_in_tx(sid, [9])
            actions.extend((23, str(did), count) for did, count in grants)
        changed.extend(self._pass_progress_in_tx(sid, actions))
        return changed, rewards, unlocked

    def _grant_items_in_tx(
        self,
        sid: int,
        grants: list[tuple[int, int]],
        catalog: dict[str, dict[str, Any]],
        storage_type: int = STORAGE_INVENTORY,
    ) -> tuple[list[dict[str, Any]], dict[int, dict[int, int]]]:
        now = _now_toz_ticks()
        changed_by_id: dict[int, dict[str, Any]] = {}
        rewards_group: dict[int, int] = {}
        self._seed_inventory_if_needed(sid)
        for raw_data_id, raw_amount in grants:
            data_id = int(raw_data_id)
            remaining = int(raw_amount)
            if remaining <= 0:
                raise ValueError("Grant amount must be positive")
            meta = catalog.get(str(data_id))
            if not meta:
                raise BusinessRejected("Missing item definition")
            max_amt = int(meta["max_amount"])
            if max_amt <= 0:
                max_amt = 1
            if storage_type == STORAGE_WAREHOUSE:
                max_amt = int(meta.get("max_storage_amount", max_amt))
                if max_amt <= 0:
                    raise ValueError("Item cannot be placed in warehouse")
            target_type = _item_type_id(data_id, catalog)
            if target_type == OUTFIT_ITEM:
                max_amt = 1
            existing_rows = [] if max_amt == 1 else self.db.execute(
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
            batches = (remaining + max_amt - 1) // max_amt
            if batches:
                first = self._reserve_item_ids_in_tx(sid, batches)
                if first is None:
                    raise BusinessRejected("Inventory capacity limit exceeded")
            for offset in range(batches):
                chunk = min(remaining, max_amt)
                db_id = first + offset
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
        with self._write_tx():
            return self._consume_item_in_tx(sid, item_db_id, amount, battle_only=True)

    def _consume_item_in_tx(
        self, sid: int, item_db_id: int, amount: int, *, battle_only: bool = False
    ) -> dict[str, Any] | None:
        now = _now_toz_ticks()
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
            or (battle_only and type_id != BATTLE_ITEM)
        ):
            return {
                "ok": False,
                "result": 1,
                "item_data_id": data_id,
                "changed": [],
                "deleted": [],
            }
        new_amt = cur_amt - amount
        progress = self._pass_progress_in_tx(sid, [(24, str(data_id), amount)])
        if new_amt == 0 and data_id != ITEM_FLOVIAN_FLASK:
            self.db.execute(
                "DELETE FROM vd_inventory_items WHERE sid=? AND item_db_id=?",
                (sid, item_db_id),
            )
            return {
                "ok": True,
                "result": 0,
                "item_data_id": data_id,
                "changed": progress,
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
            "changed": [item, *progress],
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
            return self._move_item_in_tx(sid, row, to_storage, amount, catalog, now)

    def _move_item_in_tx(self, sid, row, to_storage, amount, catalog, now):
        item_db_id = row[0]
        type_id = int(row[1])
        src_storage = int(row[2])
        data_id = int(row[3])
        cur_amt = int(row[4])
        if src_storage == to_storage or cur_amt < amount:
            return {"ok": False, "result": 1, "changed": [], "deleted": []}
        ex = None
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
            moved = _row_to_item_dict(row, extra=ex)
            self.db.execute(
                "UPDATE vd_inventory_items SET storage_type=?, update_date_raw64=? "
                "WHERE sid=? AND item_db_id=?",
                (to_storage, now, sid, item_db_id),
            )
            moved["storage_type_raw32"] = to_storage
            moved["update_date_raw64"] = now
            return {"ok": True, "result": 0, "changed": [moved], "deleted": []}
        new_db_id = self._reserve_item_ids_in_tx(sid)
        if new_db_id is None:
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
            if int(row[3]) in (ITEM_FLOVIAN_FLASK, BATTLE_PASS["point_item"], ITEM_ACCOUNT_EXP):
                return {"ok": False, "result": 1, "changed": [], "deleted": []}
            if row[3] in GESTURE_IDS and any(item_db_id in slots for _, _, slots in self.get_gesture_presets(sid)):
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

    def get_ability_slots(self, sid: int, base_pack: bytes | None = None) -> dict[int, list[tuple[int, int]]]:
        rows = self.db.execute(
            "SELECT character_type, slot_id, create_date_raw64 "
            "FROM vd_ability_slots WHERE sid=? ORDER BY character_type, slot_id",
            (sid,),
        ).fetchall()
        if not rows and base_pack is not None:
            return decode_ability_pack(base_pack)
        by_char: dict[int, list[tuple[int, int]]] = {}
        for char_type, slot_id, create_date in rows:
            by_char.setdefault(int(char_type), []).append(
                (int(slot_id), int(create_date))
            )
        return by_char

    def _seed_ability_slots_if_needed(
        self, sid: int, base_ability_pack: bytes | None = None, *, uid: int | None = None
    ) -> dict[int, list[tuple[int, int]]]:
        existing = self.get_ability_slots(sid)
        if existing:
            return existing
        if base_ability_pack is None:
            if uid is None:
                raise ValueError("Missing owner for initial ability pack")
            base_ability_pack = self.load_base_entry_fields(uid, sid)["AbilityPack"]
        initial = decode_ability_pack(base_ability_pack)
        self.db.executemany(
            "INSERT INTO vd_ability_slots(sid, character_type, slot_id, create_date_raw64) VALUES (?, ?, ?, ?)",
            ((sid, ct, slot, created) for ct, slots in initial.items() for slot, created in slots),
        )
        return initial

    def open_ability_slot(
        self,
        sid: int,
        slot_id: int,
        ability_catalog: dict[str, dict[str, Any]],
        *,
        uid: int,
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
        material_id = meta["required_item_id"]
        material_count = meta["required_item_count"]
        conditions = [int(c) for c in meta.get("conditions", [])]
        now = _now_toz_ticks()
        with self._write_tx():
            by_char = self._seed_ability_slots_if_needed(sid, uid=uid)
            owned = by_char.get(char_type, [])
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
            if req_pts or material_count:
                self._seed_inventory_if_needed(sid)
            if req_pts > 0:
                ap_rows = self.db.execute(
                    "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                    "create_date_raw64, update_date_raw64, extra_json "
                    "FROM vd_inventory_items WHERE sid=? AND storage_type=? AND data_id=? ORDER BY item_db_id",
                    (sid, STORAGE_INVENTORY, ITEM_ABILITY_POINT),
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
            # DT_AbilitySlotData can require both AP and a material. The debit,
            # slot and any season progress must commit in the same transaction.
            if material_count:
                changed_items, deleted_ids = self._pay_materials_in_tx(sid, [(material_id, material_count)])
            if req_pts > 0:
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
            by_char[char_type] = updated
            actions = [(19, str(slot_id), 1)]
            if char_type in DEFAULT_CHAR_ABILITIES:
                actions.append((18, "ALL_CHARACTER", 1))
            changed_items.extend(self._pass_progress_in_tx(sid, actions))
            return {
                "ok": True,
                "result": 0,
                "character_type": char_type,
                "slots": updated,
                "abilities": by_char,
                "changed_items": changed_items,
                "deleted_item_db_ids": deleted_ids,
            }

    def _account_perks(self, sid: int):
        # Resolve each account-wide perk once, at its highest acquired level.
        best = {}
        for slot_id, in self.db.execute(
            "SELECT slot_id FROM vd_ability_slots WHERE sid=? AND character_type=255", (sid,),
        ):
            pair = SLOT_PERKS.get(slot_id)
            if pair is not None:
                group, level = pair
                best[group] = max(level, best.get(group, 0))
        return (PERKS[group, level] for group, level in best.items())

    def get_perk_item_max_bonus(self, sid: int, item_id: int) -> int:
        bonus = 0
        target = str(int(item_id))
        for p in self._account_perks(sid):
            if not p or int(p.get("action_type", 0)) != 1:
                continue
            args = p.get("args") or []
            if len(args) >= 2 and str(args[0]) == target:
                try:
                    bonus += int(args[1])
                except ValueError:
                    pass
        return bonus

    def _ensure_flovian_flask_in_tx(self, sid: int) -> tuple[list[dict[str, Any]], dict[int, int], bool] | None:
        catalog = self.item_catalog
        self._seed_inventory_if_needed(sid)
        self.normalize_battle_items(sid, catalog)
        if self.db.execute(
            "SELECT 1 FROM vd_inventory_items WHERE sid=? AND data_id=? LIMIT 1", (sid, ITEM_FLOVIAN_FLASK)
        ).fetchone():
            # Do not refill a spent flask or rebind a shortcut the player cleared.
            return [], {}, False
        now = _now_toz_ticks()
        changed_items = []
        flask_max = max(int(catalog[str(ITEM_FLOVIAN_FLASK)]["max_amount"]), 1)
        flask_max += self.get_perk_item_max_bonus(sid, ITEM_FLOVIAN_FLASK)
        db_id = self._reserve_item_ids_in_tx(sid)
        if db_id is None:
            return None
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
        if self.db.execute("SELECT 1 FROM vd_quick_slots WHERE sid=? LIMIT 1", (sid,)).fetchone():
            return changed_items, {}, False
        self.db.execute(
            "INSERT INTO vd_quick_slots(sid, slot_idx, item_data_id) VALUES (?, 1, ?)", (sid, ITEM_FLOVIAN_FLASK)
        )
        return changed_items, {1: ITEM_FLOVIAN_FLASK}, True

    def refill_battle_items(
        self, sid: int, catalog: dict[str, dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[int]]:
        now = _now_toz_ticks()
        changed = {}
        amount_updates = {}
        deleted = []
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            carried, stock = {}, {}
            for row in self.db.execute(
                "SELECT item_db_id,type_id,storage_type,data_id,amount,create_date_raw64,update_date_raw64,extra_json "
                "FROM vd_inventory_items WHERE sid=? AND type_id=? ORDER BY item_db_id", (sid, BATTLE_ITEM)
            ):
                did = row[3]
                if catalog.get(str(did), {}).get("category") != 1:
                    continue
                if row[2] == STORAGE_INVENTORY:
                    carried.setdefault(did, []).append(_row_to_item_dict(row))
                elif row[2] == STORAGE_WAREHOUSE and row[4] > 0:
                    stock.setdefault(did, deque()).append(row)

            if ITEM_FLOVIAN_FLASK in carried:
                flask = carried[ITEM_FLOVIAN_FLASK][0]
                capacity = catalog[str(ITEM_FLOVIAN_FLASK)]["max_amount"]
                capacity += self.get_perk_item_max_bonus(sid, ITEM_FLOVIAN_FLASK)
                if flask["amount"] < capacity:
                    flask["amount"] = capacity
                    amount_updates[flask["item_db_id"]] = flask
            elif ITEM_FLOVIAN_FLASK not in stock:
                story = self.db.execute("SELECT contents_json FROM vd_story_state WHERE sid=?", (sid,)).fetchone()
                if story and 6 in json.loads(story[0]):
                    flask_info = self._ensure_flovian_flask_in_tx(sid)
                    if flask_info is not None:
                        changed.update((it["item_db_id"], it) for it in flask_info[0])

            # Keep the player's bindings after depletion. Only a bound consumable
            # can pull a first stack from storage when none is left in the bag.
            bound = {did for did, in self.db.execute(
                "SELECT item_data_id FROM vd_quick_slots WHERE sid=?", (sid,),
            )} if stock.keys() - carried.keys() else set()
            for did, rows in stock.items():
                if did == ITEM_FLOVIAN_FLASK:
                    continue
                maximum = int(catalog[str(did)]["max_amount"])
                if did not in carried:
                    if did not in bound:
                        continue
                    first = rows.popleft()
                    move = self._move_item_in_tx(sid, first, STORAGE_INVENTORY, min(first[4], maximum), catalog, now)
                    if not move["ok"]:
                        continue
                    changed.update((item["item_db_id"], item) for item in move["changed"])
                    carried[did] = [move["changed"][-1]]
                reserves = deque(_row_to_item_dict(row) for row in rows)
                for item in carried[did]:
                    while reserves and item["amount"] < maximum:
                        source = reserves[0]
                        take = min(maximum - item["amount"], source["amount"])
                        item["amount"] += take
                        source["amount"] -= take
                        amount_updates[item["item_db_id"]] = item
                        source_id = source["item_db_id"]
                        if source["amount"]:
                            amount_updates[source_id] = source
                        else:
                            reserves.popleft()
                            amount_updates.pop(source_id, None)
                            deleted.append(source_id)
            for iid in deleted:
                self.db.execute("DELETE FROM vd_inventory_items WHERE sid=? AND item_db_id=?", (sid, iid))
            for iid, item in amount_updates.items():
                item["update_date_raw64"] = now
                self.db.execute(
                    "UPDATE vd_inventory_items SET amount=?,update_date_raw64=? WHERE sid=? AND item_db_id=?",
                    (item["amount"], now, sid, iid),
                )
            changed.update(amount_updates)
        return list(changed.values()), deleted

    def get_quick_slots(self, sid: int) -> dict[int, int]:
        rows = self.db.execute(
            "SELECT slot_idx,item_data_id FROM vd_quick_slots WHERE sid=? AND item_data_id IN ("
            "SELECT data_id FROM vd_inventory_items WHERE sid=? AND storage_type=? AND type_id=? "
            "AND (amount>0 OR data_id=?)) ORDER BY slot_idx",
            (sid, sid, STORAGE_INVENTORY, BATTLE_ITEM, ITEM_FLOVIAN_FLASK),
        )
        return dict(rows)

    def update_quick_slots(self, sid: int, delta: dict[int, int]) -> dict[int, int]:
        if not delta:
            return self.get_quick_slots(sid)
        if any(not 1 <= idx <= 5 or not 0 <= did < 1 << 63 for idx, did in delta.items()):
            raise BusinessRejected("Invalid quick slot or item")
        with self._write_tx():
            targets = set(delta.values()) - {0}
            if targets:
                available = {did for did, in self.db.execute(
                    "SELECT data_id FROM vd_inventory_items WHERE sid=? AND storage_type=? AND type_id=? "
                    "AND (amount>0 OR data_id=?)", (sid, STORAGE_INVENTORY, BATTLE_ITEM, ITEM_FLOVIAN_FLASK),
                )}
                if not targets <= available:
                    raise BusinessRejected("Quick slots require owned battle items")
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
            return self.get_quick_slots(sid)

    @staticmethod
    def get_owned_skill_ids(
        by_char: dict[int, list[tuple[int, int]]], ability_catalog: dict[str, dict[str, Any]]
    ) -> list[int]:
        slot_ids = (slot for slots in by_char.values() for slot, _ in slots)
        skill_ids: set[int] = set()
        for slot_id in slot_ids:
            meta = ability_catalog.get(str(slot_id))
            if meta is not None and int(meta.get("reference_type", -1)) == 0:
                skill_ids.add(int(meta["reference_id"]))
        return sorted(skill_ids)

    def _record_complete_guides_in_tx(self, sid: int, guide_ids: tuple[int, ...]) -> None:
        count, = self.db.execute("SELECT COUNT(*) FROM vd_complete_guides WHERE sid=?", (sid,)).fetchone()
        for gid in dict.fromkeys(guide_ids):
            count += self.db.execute(
                "INSERT OR IGNORE INTO vd_complete_guides(sid, guide_id) VALUES (?, ?)", (sid, gid)
            ).rowcount
            if count > 1024:
                raise BusinessRejected("CompleteGuides exceeds wire capacity")

    def get_complete_guides(self, sid: int) -> list[int]:
        rows = self.db.execute(
            "SELECT guide_id FROM vd_complete_guides WHERE sid=? ORDER BY guide_id",
            (sid,),
        ).fetchall()
        return [int(r[0]) for r in rows]

    def playable_characters(self, sid: int) -> set[int]:
        slots = set(self.db.execute(
            "SELECT a.character_type,a.slot_id FROM vd_ability_slots a "
            "JOIN vd_body_shape_usages u USING(sid,character_type) "
            "JOIN vd_body_shapes b USING(sid,shape_id) "
            "WHERE a.sid=? AND b.limited_character_type IN (0,a.character_type)", (sid,),
        ))
        return {ct for ct, defaults in DEFAULT_CHAR_ABILITIES.items()
                if all((ct, slot) in slots for slot in defaults)}

    def get_fellow_companion(self, sid: int, playable: set[int]) -> int | None:
        row = self.db.execute(
            "SELECT companion_type,character_type FROM vd_fellow_state JOIN local_characters USING(sid) WHERE sid=?",
            (sid,),
        ).fetchone()
        if row is None:
            return None
        return int(row[0]) if row[0] in playable and row[1] in playable and row[0] != row[1] else 0

    def set_main_and_fellow(
        self, sid: int, main_type: int | None, companion_type: int | None
    ) -> bool:
        val = 0 if companion_type is None else companion_type
        if (type(val) is not int or val not in (0, 1, 2, 3, 4)
                or (main_type is not None and (type(main_type) is not int or main_type not in DEFAULT_CHAR_ABILITIES))):
            return False
        with self._write_tx():
            row = self.db.execute(
                "SELECT c.slot, c.character_type, h.slot_sha FROM local_characters c "
                "JOIN fw2_heads h ON c.sid=h.sid AND c.local_uid=h.uid "
                "WHERE c.sid=?", (sid,),
            ).fetchone()
            if row is None or hashlib.sha256(row[0]).hexdigest() != row[2]:
                raise ValueError("Fellow change requires an intact current Slot")
            parsed = parse_slot_settings(row[0])
            if parsed["sid"] != sid or parsed["character_type"] != row[1]:
                raise ValueError("Fellow change Slot mismatch")
            if main_type is None:
                main_type = row[1]
            if val == main_type:
                return False
            if val or main_type != row[1]:
                playable = self.playable_characters(sid)
                if main_type not in playable or (val and val not in playable):
                    return False
            if main_type != row[1]:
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
        return True

    def set_fellow_companion(self, sid: int, companion_type: int | None) -> bool:
        return self.set_main_and_fellow(sid, None, companion_type)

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
                    (sid, str(uid)),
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

    def ensure_multi_char_defaults(
        self, sid: int, base_fields: dict[str, bytes]
    ) -> dict[int, list[tuple[int, int]]]:
        with self._write_tx():
            return self._ensure_multi_char_defaults_in_tx(sid, base_fields)

    def _ensure_multi_char_defaults_in_tx(
        self, sid: int, base_fields: dict[str, bytes], *, fresh=False
    ) -> dict[int, list[tuple[int, int]]]:
        now = _now_toz_ticks()
        # A switch requires every advertised character's shape and base skills.
        # Preserve custom shapes and never link a missing usage to an occupied ID.
        usages = {}
        for ct, shape_id, limited in self.db.execute(
            "SELECT u.character_type,u.shape_id,b.limited_character_type FROM vd_body_shape_usages u "
            "LEFT JOIN vd_body_shapes b USING(sid,shape_id) WHERE u.sid=?", (sid,),
        ):
            if limited not in (0, ct):
                raise ValueError("Incompatible saved body shape usage")
            usages[ct] = shape_id
        if not DEFAULT_CHAR_ABILITIES.keys() <= usages.keys():
            shapes = {shape[0]: shape[1:] for shape in self._list_body_shapes_in_tx(sid)}
            if not shapes:
                shapes, usages = decode_character_body_shape_pack(base_fields.get("CharacterBodyShapePack", b"\x01"))
                if any(shape_id not in shapes or shapes[shape_id][1] not in (0, ct) for ct, shape_id in usages.items()):
                    raise ValueError("Incompatible initial body shape usage")
                for shape_id, (st, lct, tag, skin, opts) in shapes.items():
                    self.db.execute(
                        "INSERT INTO vd_body_shapes("
                        "sid, shape_id, style_type, limited_character_type, tag, skin_color_data_id, options_json) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (sid, shape_id, st, lct, tag, skin, json.dumps(opts, separators=(",", ":"))),
                    )
                self.db.executemany(
                    "INSERT INTO vd_body_shape_usages(sid, character_type, shape_id) VALUES (?, ?, ?)",
                    ((sid, ct, shape_id) for ct, shape_id in usages.items()),
                )
            missing = DEFAULT_CHAR_ABILITIES.keys() - usages.keys()
            if missing:
                base_skin, base_opts = (shapes[usages[2]][3:] if 2 in usages else (3, _FALLBACK_BODY_OPTIONS))
                options = json.dumps(base_opts, separators=(",", ":"))
                for ct in sorted(missing):
                    shape_id = 100 + ct
                    if shape_id in shapes:
                        shape_id = max(shapes) + 1
                    shapes[shape_id] = (0, 0, "", base_skin, base_opts)
                    self.db.execute(
                        "INSERT INTO vd_body_shapes("
                        "sid, shape_id, style_type, limited_character_type, tag, skin_color_data_id, options_json) "
                        "VALUES (?, ?, 0, 0, '', ?, ?)",
                        (sid, shape_id, base_skin, options),
                    )
                    self.db.execute(
                        "INSERT INTO vd_body_shape_usages(sid, character_type, shape_id) VALUES (?, ?, ?)",
                        (sid, ct, shape_id),
                    )

        abilities = self._seed_ability_slots_if_needed(sid, base_fields["AbilityPack"])
        for ct, defaults in DEFAULT_CHAR_ABILITIES.items():
            owned = abilities.setdefault(ct, [])
            missing_slots = set(defaults).difference(slot for slot, _ in owned)
            if missing_slots:
                self.db.executemany(
                    "INSERT INTO vd_ability_slots(sid, character_type, slot_id, create_date_raw64) VALUES (?, ?, ?, 0)",
                    ((sid, ct, slot) for slot in sorted(missing_slots)),
                )
                owned.extend((slot, 0) for slot in missing_slots)
                owned.sort()

        # 3. Inventory weapons & OutfitColorSlotPack for 1..4
        self._seed_inventory_if_needed(sid)
        has_colors = self.db.execute(
            "SELECT 1 FROM vd_outfit_color_slots WHERE sid=? LIMIT 1", (sid,)
        ).fetchone()
        seeded = set()
        if has_colors is None:
            base_colors = decode_outfit_color_slot_pack(base_fields.get("OutfitColorSlotPack", b"\x01"))
            for did, cslots in base_colors.items():
                for csid, hex_map in cslots:
                    self.db.execute(
                        "INSERT OR IGNORE INTO vd_outfit_color_slots("
                        "sid, data_id, color_slot_id, hex_colors_json) VALUES (?, ?, ?, ?)",
                        (sid, int(did), int(csid), json.dumps({str(k): v for k, v in hex_map.items()}, separators=(",", ":"))),
                    )
                    if not fresh and csid == 0:
                        seeded.add(did)
        else:
            # Default colour slots survive unequipping, storage and deletion.
            places = ",".join("?" for _ in DEFAULT_WEAPON_IDS)
            seeded = {r[0] for r in self.db.execute(
                "SELECT data_id FROM vd_outfit_color_slots WHERE sid=? AND color_slot_id=0 "
                f"AND data_id IN ({places})", (sid, *DEFAULT_WEAPON_IDS)
            )}
        if seeded.issuperset(DEFAULT_WEAPON_IDS):
            return abilities
        equipped_pairs = set(self.db.execute(
            "SELECT json_extract(extra_json,'$.equip_character_type_raw32'), json_extract(extra_json,'$.slot_raw32') "
            "FROM vd_inventory_items WHERE sid=? AND storage_type=? AND type_id=? AND extra_json IS NOT NULL "
            "AND json_extract(extra_json,'$.slot_raw32') IN (1,2)",
            (sid, STORAGE_INVENTORY, OUTFIT_ITEM),
        ))
        for ct, weapons in DEFAULT_CHAR_WEAPONS.items():
            for equip_slot, data_id, hex_map in weapons:
                if data_id in seeded:
                    continue
                inv_row = self.db.execute(
                    "SELECT item_db_id, extra_json, storage_type FROM vd_inventory_items "
                    "WHERE sid=? AND data_id=? AND type_id=? ORDER BY item_db_id LIMIT 1", (sid, data_id, OUTFIT_ITEM),
                ).fetchone()
                occupied = (ct, equip_slot) in equipped_pairs
                if not occupied and inv_row is None:
                    db_id = self._reserve_item_ids_in_tx(sid)
                    if db_id is None:
                        continue
                self.db.execute(
                    "INSERT OR IGNORE INTO vd_outfit_color_slots("
                    "sid, data_id, color_slot_id, hex_colors_json) VALUES (?, ?, 0, ?)",
                    (sid, data_id, json.dumps({str(k): v for k, v in hex_map.items()}, separators=(",", ":"))),
                )
                if occupied:
                    continue
                if inv_row is None:
                    extra = _default_outfit_extra(slot=equip_slot, char_type=ct, equip_ts=0)
                    self.db.execute(
                        "INSERT INTO vd_inventory_items("
                        "sid, item_db_id, type_id, storage_type, data_id, amount, "
                        "create_date_raw64, update_date_raw64, extra_json) "
                        "VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)",
                        (sid, db_id, OUTFIT_ITEM, STORAGE_INVENTORY, data_id, now, now, json.dumps(extra, separators=(",", ":"))),
                    )
                    equipped_pairs.add((ct, equip_slot))
                elif inv_row[2] == STORAGE_INVENTORY:
                    ex = json.loads(inv_row[1]) if inv_row[1] else _default_outfit_extra()
                    if int(ex.get("equip_character_type_raw32", 0)) == 0 and int(ex.get("slot_raw32", 0)) == 0:
                        ex["equip_character_type_raw32"] = ct
                        ex["slot_raw32"] = equip_slot
                        self.db.execute(
                            "UPDATE vd_inventory_items SET extra_json=? WHERE sid=? AND item_db_id=?",
                            (json.dumps(ex, separators=(",", ":")), sid, int(inv_row[0])),
                        )
                        equipped_pairs.add((ct, equip_slot))
        return abilities

    @staticmethod
    def get_owned_perks_by_char(
        by_char: dict[int, list[tuple[int, int]]], ability_catalog: dict[str, dict[str, Any]]
    ) -> dict[int, tuple[list[tuple[int, int]], dict[int, int]]]:
        rows = ((ct, slot) for ct, slots in by_char.items() for slot, _ in slots)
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
            "SELECT COALESCE(SUM(amount), 0) FROM vd_inventory_items WHERE sid=? AND data_id=?",
            (sid, ITEM_ACCOUNT_EXP),
        ).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    @staticmethod
    def _level_for_exp(exp: int) -> int:
        return max((row["level"] for row in ACCOUNT_LEVELS if exp >= row["require_exp"]), default=1)

    def get_account_level(self, sid: int) -> int:
        return self._level_for_exp(self.get_account_exp(sid))

    def get_stat_pack_by_char(
        self, sid: int
    ) -> dict[int, tuple[dict[int, int], dict[int, int], dict[int, int]]]:
        lvl_bonus: dict[int, int] = {}
        level = self.get_account_level(sid)
        for row in ACCOUNT_LEVELS:
            if 1 < row["level"] <= level:
                for k, v in row["add_stats"].items():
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
        for p in self._account_perks(sid):
            act = int(p.get("action_type", 0))
            args = p.get("args") or []
            if len(args) < 2 or act not in (2, 6):
                continue
            sk = stat_name_to_id.get(str(args[0]))
            if sk is None:
                continue
            values = add_vals if act == 2 else add_rates
            values[sk] = values.get(sk, 0) + int(args[1])

        out: dict[int, tuple[dict[int, int], dict[int, int], dict[int, int]]] = {}
        for ct in (1, 2, 3, 4):
            base = dict(BASE_CHAR_STATS[ct])
            for sk, delta in lvl_bonus.items():
                base[sk] = base.get(sk, 0) + delta
            out[ct] = (base, dict(add_vals), dict(add_rates))
        return out

    # ---- Weapon Crafting CRUD ----

    def _owned_blueprints(self, sid: int) -> set[int]:
        return {did for did, in self.db.execute(
            "SELECT data_id FROM vd_inventory_items WHERE sid=? AND storage_type IN (?, ?) AND amount>0 "
            "AND data_id BETWEEN 40201001 AND 40201005", (sid, STORAGE_INVENTORY, STORAGE_WAREHOUSE),
        )}

    def _grant_blueprints_in_tx(self, sid: int, earned: list[int], *, restore_mission=False):
        self._seed_inventory_if_needed(sid)
        owned = self._owned_blueprints(sid)
        if restore_mission and MISSION_CLEAR_BLUEPRINT not in owned and self.db.execute(
            "SELECT 1 FROM vd_consumed_causes WHERE sid=? AND kind IN (?, ?) LIMIT 1",
            (sid, *(f"mission_boss_{level}_{boss}" for level, boss in MISSION_BOSSES.items())),
        ).fetchone():
            earned.append(MISSION_CLEAR_BLUEPRINT)
        missing = [(did, 1) for did in earned if did not in owned]
        if not missing:
            return []
        # One slot per blueprint. Leave any overflow for a later Entry.
        used, = self.db.execute("SELECT count(*) FROM vd_inventory_items WHERE sid=?", (sid,)).fetchone()
        if used >= MAX_INVENTORY_ITEMS:
            return []
        changed, _ = self._grant_items_in_tx(sid, missing[:MAX_INVENTORY_ITEMS - used], self.item_catalog)
        return changed

    def ensure_earned_blueprints(self, sid: int, done_goal_ids: set[int], rules):
        earned = [
            did for phase, did in PHASE_CLEAR_BLUEPRINTS.items()
            if all(g["goal_id"] in done_goal_ids for g in rules.rules_by_phase[phase]["goals"])
        ]
        with self._write_tx():
            return self._grant_blueprints_in_tx(sid, earned, restore_mission=True)

    def query_weapon_crafting(self, sid: int) -> dict[int, tuple[bool, list[int], int]]:
        unlocked = self._owned_blueprints(sid)
        info = {did: (True, [], 0) for did, recipe in WEAPON_RECIPES.items()
                if recipe["unlock_item"] in unlocked}
        rows = self.db.execute(
            "SELECT crafting_data_id, has_red_dot, crafted_db_ids_json, upgrade_level, character_type "
            "FROM vd_weapon_crafting WHERE sid=? ORDER BY crafting_data_id", (sid,),
        )
        for did, red, ids_json, lvl, character in rows:
            recipe = WEAPON_RECIPES.get(did)
            if recipe is None or recipe["character_type"] != character or (lvl and str(lvl) not in recipe["levels"]):
                continue
            # Preserve historical unlocks without treating a garment or another class's
            # weapon as a product of this recipe. Keep the stored order and history.
            ids = []
            if ids_json != "[]":
                products = self.db.execute(
                    "SELECT i.item_db_id,i.data_id FROM json_each(CASE WHEN json_valid(?1) "
                    "THEN CASE WHEN json_type(?1)='array' THEN ?1 END END) j "
                    "JOIN vd_inventory_items i ON i.item_db_id=j.value "
                    "WHERE j.type='integer' AND i.sid=?2 AND i.type_id=?3 AND i.amount=1 "
                    "AND i.item_db_id>0 ORDER BY j.key", (ids_json, sid, OUTFIT_ITEM),
                )
                ids = list(dict.fromkeys(
                    db_id for db_id, template in products
                    if (fit := OUTFIT_FIT.get(template)) and character in fit["characters"]
                    and fit["slots"] in ([1], [2])
                ))
            if did in info or ids or lvl:
                info[did] = (bool(red), ids, lvl)
        return info

    def get_weapon_crafting_levels(self, sid: int, *, info=None) -> dict[int, int]:
        levels = {ct: 0 for ct in DEFAULT_CHAR_ABILITIES}
        if info is None:
            info = self.query_weapon_crafting(sid)
        for did, (_, _, level) in info.items():
            recipe = WEAPON_RECIPES[did]
            levels[recipe["character_type"]] += sum(
                increase for stage, increase in recipe["levels"].items() if int(stage) <= level
            )
        return levels

    def _pay_materials_in_tx(
        self, sid: int, materials: list[list[int]]
    ) -> tuple[list[dict[str, Any]], list[int]]:
        changed, deleted = {}, []
        for data_id, amount in materials:
            if amount <= 0 or str(data_id) not in self.item_catalog:
                raise BusinessRejected("Unknown recipe material")
            rows = self.db.execute(
                "SELECT item_db_id, amount FROM vd_inventory_items WHERE sid=? AND storage_type=? "
                "AND data_id=? AND amount>0 ORDER BY item_db_id",
                (sid, STORAGE_INVENTORY, data_id),
            ).fetchall()
            for db_id, qty in rows:
                take = min(amount, qty)
                spent = self._consume_item_in_tx(sid, db_id, take)
                if not spent or not spent["ok"]:
                    raise BusinessRejected("Material cannot be consumed")
                changed.update((x["item_db_id"], x) for x in spent["changed"])
                deleted.extend(spent["deleted"])
                amount -= take
                if not amount:
                    break
            if amount:
                raise BusinessRejected("Insufficient crafting materials")
        for item_id in deleted:
            changed.pop(item_id, None)
        return list(changed.values()), deleted

    def craft_weapon(
        self, sid: int, crafting_data_id: int, char_type: int, catalog: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        return self._apply_weapon_recipe(sid, crafting_data_id, char_type, catalog, None)

    def upgrade_weapon(
        self, sid: int, crafting_data_id: int, target_level: int, char_type: int
    ) -> dict[str, Any]:
        return self._apply_weapon_recipe(sid, crafting_data_id, char_type, self.item_catalog, target_level)

    def _apply_weapon_recipe(self, sid, did, char_type, catalog, target_level):
        reject = {"result": 1, "info": None, "target_level": target_level, "total_level": 0,
                  "changed_items": [], "deleted": [], "color_add": {}}
        recipe = WEAPON_RECIPES.get(did)
        if not recipe or recipe["character_type"] != char_type:
            return reject
        if target_level is None:
            costs, output = recipe.get("materials"), recipe.get("results")
            if not output or any(qty != 1 or _item_type_id(item, catalog) != OUTFIT_ITEM for item, qty in output):
                return reject
        else:
            if str(target_level) not in recipe["levels"]:
                return reject
            costs = recipe.get("upgrade_materials", {}).get(str(target_level))
            output = []
        if not costs:
            # A TArray header provides neither the item IDs nor the quantities.
            return reject
        try:
            with self._write_tx():
                info = self.query_weapon_crafting(sid)
                if did not in info:
                    return reject
                _, ids, level = info[did]
                if target_level is None:
                    if ids:
                        return reject
                elif not ids or target_level != level + 1:
                    return reject
                changed, deleted = self._pay_materials_in_tx(sid, costs)
                color_add = {}
                if output:
                    color_add = self._add_default_colors_in_tx(sid, output)
                    created, _ = self._grant_items_in_tx(sid, output, catalog)
                    ids = [it["item_db_id"] for it in created]
                    changed.extend(created)
                    changed.extend(self._pass_progress_in_tx(sid, [(21, str(did), 1)]))
                else:
                    level = target_level
                self.db.execute(
                    "INSERT INTO vd_weapon_crafting(sid, crafting_data_id, has_red_dot, crafted_db_ids_json, "
                    "upgrade_level, character_type) VALUES (?, ?, 0, ?, ?, ?) "
                    "ON CONFLICT(sid,crafting_data_id) DO UPDATE SET has_red_dot=0, "
                    "crafted_db_ids_json=excluded.crafted_db_ids_json, upgrade_level=excluded.upgrade_level",
                    (sid, did, json.dumps(ids, separators=(",", ":")), level, char_type),
                )
                info[did] = (False, ids, level)
                total = self.get_weapon_crafting_levels(sid, info=info)[char_type]
                return {"result": 0, "info": info[did], "target_level": level, "total_level": total,
                        "changed_items": changed, "deleted": deleted, "color_add": color_add}
        except BusinessRejected:
            return reject

    def clear_weapon_red_dots(self, sid: int, data_ids: list[int]) -> list[int]:
        with self._write_tx():
            unlocked = self.query_weapon_crafting(sid)
            targets = [did for did in dict.fromkeys(data_ids) if did in unlocked]
            self.db.executemany(
                "INSERT INTO vd_weapon_crafting(sid, crafting_data_id, has_red_dot, crafted_db_ids_json, "
                "upgrade_level, character_type) VALUES (?, ?, 0, '[]', 0, ?) "
                "ON CONFLICT(sid,crafting_data_id) DO UPDATE SET has_red_dot=0",
                [(sid, did, WEAPON_RECIPES[did]["character_type"]) for did in targets],
            )
            return targets

    # ---- Outfit / Dye / Boutique CRUD ----

    def _update_outfit_item_extra_in_tx(
        self, sid: int, row: tuple[Any, ...], extra: dict[str, Any], now: int
    ) -> dict[str, Any]:
        # Check the final state so a complete, explicit correction can replace a bad value.
        item = _row_to_item_dict(row, extra=extra)
        item["update_date_raw64"] = now
        self.db.execute(
            "UPDATE vd_inventory_items SET update_date_raw64=?, extra_json=? "
            "WHERE sid=? AND item_db_id=?",
            (now, json.dumps(extra, separators=(",", ":")), sid, row[0]),
        )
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
        if (any(s <= 0 for s in take_off_slots)
                or any(s <= 0 or info is None or info[0] != s for s, info in wear_infos.items())):
            raise BusinessRejected("Invalid or contradictory outfit slot")
        now = _now_toz_ticks()
        changed: dict[int, dict[str, Any]] = {}
        item_ids = set()
        for slot, info in wear_infos.items():
            fit = OUTFIT_FIT.get(info[1])
            if not fit or char_type not in fit["characters"] or slot not in fit["slots"]:
                raise BusinessRejected("Outfit does not fit this character and slot")
            item_ids.add(info[1])
        slots = set(take_off_slots).union(wear_infos)
        if not slots:
            return []
        # Pull only requested instances and the items occupying this actor's target slots.
        terms = ("json_extract(extra_json,'$.equip_character_type_raw32')=? "
                 f"AND json_extract(extra_json,'$.slot_raw32') IN ({','.join('?' for _ in slots)})")
        if item_ids:
            terms += f" OR data_id IN ({','.join('?' for _ in item_ids)})"
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            rows = self.db.execute(
                "SELECT item_db_id, type_id, storage_type, data_id, amount, "
                "create_date_raw64, update_date_raw64, extra_json "
                "FROM vd_inventory_items WHERE sid=? AND storage_type=? AND type_id=? "
                f"AND ({terms}) ORDER BY item_db_id",
                (sid, STORAGE_INVENTORY, OUTFIT_ITEM, char_type, *slots, *item_ids),
            ).fetchall()
            # Resolve the whole batch against the original instances. A take-off
            # and re-wear of the same item must keep its dyes and accessories.
            requested = {slot: info[1] for slot, info in wear_infos.items()}
            available = {}
            worn = {}
            for row in rows:
                extra = _default_outfit_extra() if row[7] is None else json.loads(row[7])
                owner = int(extra.get("equip_character_type_raw32", 0))
                slot = int(extra.get("slot_raw32", 0))
                if owner == char_type and slot in slots:
                    if slot in worn:
                        raise BusinessRejected("More than one outfit in the same slot")
                    worn[slot] = row[0]
                    if requested.get(slot) == row[3]:
                        del requested[slot]
                        continue
                elif (owner, slot) != (0, 0):
                    continue
                available[row[0]] = (row, extra)
            destinations = {}
            for slot, did in requested.items():
                target = next((iid for iid, (row, _) in available.items()
                               if row[3] == did and iid not in destinations), None)
                if target is None:
                    raise BusinessRejected("No available inventory instance for outfit")
                destinations[target] = slot
            for iid, (row, extra) in available.items():
                dest = destinations.get(iid, 0)
                if not dest and iid not in worn.values():
                    continue
                extra["slot_raw32"] = dest
                extra["equip_character_type_raw32"] = char_type if dest else 0
                if dest:
                    extra["equip_datetime_raw64"] = now
                changed[iid] = self._update_outfit_item_extra_in_tx(sid, row, extra, now)
        return [changed[k] for k in sorted(changed)]

    def apply_outfit_option_update(
        self,
        sid: int,
        char_type: int,
        slot: int,
        color_slot_id: int,
        accessory_states: dict[int, int],
    ) -> list[dict[str, Any]]:
        # The option request uses i32, but the inventory item contains u32 states.
        if any(value < 0 for value in accessory_states.values()):
            return []
        now = _now_toz_ticks()
        with self._write_tx():
            self._seed_inventory_if_needed(sid)
            # The request identifies a worn slot only. A missing colour must not hide a second occupant.
            rows = self.db.execute(
                "SELECT i.item_db_id, i.type_id, i.storage_type, i.data_id, i.amount, "
                "i.create_date_raw64, i.update_date_raw64, i.extra_json, c.color_slot_id "
                "FROM vd_inventory_items i LEFT JOIN vd_outfit_color_slots c "
                "ON c.sid=i.sid AND c.data_id=i.data_id AND c.color_slot_id=? "
                "WHERE i.sid=? AND i.storage_type=? AND i.type_id=? "
                "AND json_extract(i.extra_json,'$.equip_character_type_raw32')=? "
                "AND json_extract(i.extra_json,'$.slot_raw32')=? LIMIT 2",
                (color_slot_id, sid, STORAGE_INVENTORY, OUTFIT_ITEM, char_type, slot),
            ).fetchall()
            if len(rows) != 1 or rows[0][8] is None:
                return []
            row = rows[0][:8]
            ex = json.loads(row[7])
            ex["color_slot_id_raw32"] = int(color_slot_id)
            merged = {int(k): int(v) for k, v in ex.get("accessory_states", [])}
            merged.update(accessory_states)
            if len(merged) > MAX_INVENTORY_ITEMS:
                return []
            ex["accessory_states"] = [[k, v] for k, v in sorted(merged.items())]
            return [self._update_outfit_item_extra_in_tx(sid, row, ex, now)]

    def _merged_outfit_colors_in_tx(self, sid, did, csid, delta):
        # A default colour can be present even if all eight dye flags are zero.
        if did not in OUTFIT_FIT or not OUTFIT_FIT[did]["dyeable"]:
            raise BusinessRejected("Outfit unavailable for dyeing")
        row = self.db.execute(
            "SELECT c.hex_colors_json FROM vd_outfit_color_slots c WHERE c.sid=? AND c.data_id=? "
            "AND c.color_slot_id=? AND EXISTS(SELECT 1 FROM vd_inventory_items i "
            "WHERE i.sid=c.sid AND i.data_id=c.data_id AND i.type_id=? AND i.storage_type=? AND i.amount=1)",
            (sid, did, csid, OUTFIT_ITEM, STORAGE_INVENTORY),
        ).fetchone()
        if not row:
            raise BusinessRejected("Missing outfit or colour slot")
        colors = {int(k): v for k, v in json.loads(row[0]).items()}
        for section, value in delta.items():
            if (str(section) not in OUTFIT_COLORS[str(did)] or not isinstance(value, str)
                    or len(value) not in (6, 8) or any(c not in "0123456789abcdefABCDEF" for c in value)):
                raise BusinessRejected("Invalid colour section or value")
            colors[section] = value
        return colors

    def apply_outfit_dye(
        self, sid: int, dye_infos: dict[int, tuple[int, dict[int, str | None]] | None]
    ) -> dict[int, tuple[int, dict[int, str | None]]]:
        if not dye_infos:
            raise BusinessRejected("Empty dye request")
        modified = {}
        with self._write_tx():
            for did, entry in dye_infos.items():
                if not entry or not entry[1]:
                    raise BusinessRejected("Missing dye information")
                csid, delta = entry
                colors = self._merged_outfit_colors_in_tx(sid, did, csid, delta)
                self.db.execute(
                    "UPDATE vd_outfit_color_slots SET hex_colors_json=? "
                    "WHERE sid=? AND data_id=? AND color_slot_id=?",
                    (json.dumps(colors, separators=(",", ":")), sid, did, csid),
                )
                modified[did] = (csid, colors)
        return modified

    def buy_outfit_color_slot(self, sid: int, did: int, hex_colors: dict[int, str | None]):
        with self._write_tx():
            colors = self._merged_outfit_colors_in_tx(sid, did, 0, hex_colors)
            item_count, max_id = self.db.execute(
                "SELECT COUNT(*), MAX(color_slot_id) FROM vd_outfit_color_slots WHERE sid=? AND data_id=?",
                (sid, did),
            ).fetchone()
            total_count, = self.db.execute(
                "SELECT COUNT(*) FROM vd_outfit_color_slots WHERE sid=?", (sid,)
            ).fetchone()
            if not colors or item_count >= 32 or total_count >= 1024:
                raise BusinessRejected("Outfit colour slot unavailable")
            next_csid = max_id + 1
            self.db.execute(
                "INSERT INTO vd_outfit_color_slots(sid, data_id, color_slot_id, hex_colors_json) VALUES (?, ?, ?, ?)",
                (sid, did, next_csid, json.dumps(colors, separators=(",", ":"))),
            )
            return {did: [(next_csid, colors)]}, self._pass_progress_in_tx(sid, [(26, "", 1)])

    def _add_default_colors_in_tx(self, sid, grants):
        color_add = {}
        for did, _ in grants:
            if did not in OUTFIT_FIT:
                continue
            colors = OUTFIT_COLORS[str(did)]
            added = self.db.execute(
                "INSERT INTO vd_outfit_color_slots(sid,data_id,color_slot_id,hex_colors_json) "
                "VALUES(?,?,0,?) ON CONFLICT(sid,data_id,color_slot_id) DO NOTHING",
                (sid, did, json.dumps(colors, separators=(",", ":"))),
            )
            if added.rowcount:
                color_add[did] = [(0, {int(k): v for k, v in colors.items()})]
        return color_add

    def buy_outfit_shop_item(self, sid: int, goods_id: int) -> dict[str, Any]:
        goods = OUTFIT_GOODS.get(goods_id)
        if goods is None or any(did in BLOCKED_OUTFITS for did, _ in goods["items"]):
            raise BusinessRejected("Unavailable shop listing")
        with self._write_tx():
            row = self.db.execute(
                "SELECT c.character_type, COALESCE(s.buy_count, 0) FROM local_characters c "
                "LEFT JOIN vd_outfit_shop s ON s.sid=c.sid AND s.data_id=? WHERE c.sid=?",
                (goods_id, sid),
            ).fetchone()
            if row is None or row[0] not in goods["characters"] or row[1] >= goods["limit"]:
                raise BusinessRejected("Character restriction or purchase limit")
            # A listing may contain mutually exclusive variants of the same outfit.
            grants = [(did, qty) for did, qty in goods["items"]
                      if did not in OUTFIT_FIT or row[0] in OUTFIT_FIT[did]["characters"]]
            if not grants:
                raise BusinessRejected("No matching outfit variant")
            changed, deleted = self._pay_materials_in_tx(sid, [(goods["cost_item"], goods["cost"])])
            created, _ = self._grant_items_in_tx(sid, grants, self.item_catalog)
            changed.extend(created)
            color_add = self._add_default_colors_in_tx(sid, grants)
            self.db.execute(
                "INSERT INTO vd_outfit_shop(sid, data_id, buy_count) VALUES (?, ?, 1) "
                "ON CONFLICT(sid, data_id) DO UPDATE SET buy_count=buy_count + 1",
                (sid, goods_id),
            )
            return {"changed_items": changed, "deleted": deleted, "color_add": color_add}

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
        return {did: count for did, count in rows if did in OUTFIT_GOODS}

    # ---- Gesture Presets & Body Shapes CRUD ----

    def owned_gestures(self, sid: int) -> dict[int, int]:
        return {db_id: did for db_id, did in self.db.execute(
            "SELECT item_db_id, data_id FROM vd_inventory_items WHERE sid=? AND type_id=? "
            "AND storage_type=? AND amount=1 AND item_db_id>0 AND data_id BETWEEN 70000000 AND 70999999",
            (sid, ITEM_BASE, STORAGE_INVENTORY),
        ) if did in GESTURE_IDS}

    def use_gesture(self, sid: int, item_id: int) -> tuple[bool, list[dict[str, Any]]]:
        with self._write_tx():
            if item_id not in self.owned_gestures(sid):
                return False, []
            return True, self._pass_progress_in_tx(sid, [(25, "", 1)])

    @staticmethod
    def _valid_gesture_preset(pid: int, name: str | None, slots: list[int], owned: dict[int, int]) -> bool:
        # Requests and saved slots refer to inventory instances, not item templates.
        return (type(pid) is int and 0 < pid < 1 << 63
                and (name is None or (type(name) is str and len(name.encode("utf-8")) <= 1024))
                and type(slots) is list and 1 <= len(slots) <= 8
                and all(type(i) is int and i in owned for i in slots))

    @staticmethod
    def _reserved_preset(owned: dict[int, int]) -> list[tuple[int, str, list[int]]]:
        # No item grants. Resolve each reserved slot to exactly one owned instance.
        instances = {}
        for instance, template in owned.items():
            if template in RESERVED_GESTURES:
                if template in instances:
                    return []
                instances[template] = instance
        if len(instances) != len(RESERVED_GESTURES):
            return []
        return [(1, "", [instances[template] for template in RESERVED_GESTURES])]

    def get_gesture_presets(self, sid: int, *, owned: dict[int, int] | None = None) -> list[tuple[int, str | None, list[int]]]:
        rows = self.db.execute(
            "SELECT preset_id, name, slots_json FROM vd_gesture_presets WHERE sid=? ORDER BY preset_id",
            (sid,),
        ).fetchall()
        if len(rows) > MAX_ENTRIES:
            return []
        if owned is None:
            owned = self.owned_gestures(sid)
        if not rows:
            return self._reserved_preset(owned)
        presets = []
        for pid, name, raw in rows:
            try:
                slots = json.loads(raw)
            except (ValueError, TypeError):
                continue
            if self._valid_gesture_preset(pid, name, slots, owned):
                presets.append((pid, name, slots))
        return presets

    def update_gesture_presets(
        self, sid: int, changed: list[tuple[int, str | None, list[int]] | None]
    ) -> list[tuple[int, str | None, list[int]]]:
        if not changed or len(changed) > MAX_ENTRIES:
            raise BusinessRejected("Missing or oversized preset update")
        with self._write_tx():
            owned = self.owned_gestures(sid)
            ids = set()
            for entry in changed:
                if entry is None or not self._valid_gesture_preset(*entry, owned) or entry[0] in ids:
                    raise BusinessRejected("Invalid or duplicate gesture preset")
                ids.add(entry[0])
            saved = {r[0] for r in self.db.execute("SELECT preset_id FROM vd_gesture_presets WHERE sid=?", (sid,))}
            if not saved and 1 not in ids:
                # Preserve the visible first preset on a first edit to a different set.
                initial = self._reserved_preset(owned)
                if initial:
                    changed = initial + changed
                    ids.add(1)
            ids.update(saved)
            if len(ids) > MAX_ENTRIES:
                raise BusinessRejected("Merged gesture presets exceed the wire count")
            for pid, name, slots in changed:
                self.db.execute(
                    "INSERT INTO vd_gesture_presets(sid, preset_id, name, slots_json) "
                    "VALUES (?, ?, ?, ?) ON CONFLICT(sid, preset_id) DO UPDATE SET "
                    "name=excluded.name, slots_json=excluded.slots_json",
                    (sid, pid, name, json.dumps(slots, separators=(",", ":"))),
                )
            return self.get_gesture_presets(sid, owned=owned)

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
        if char_type not in DEFAULT_CHAR_ABILITIES or not 0 < shape_id < 1 << 63:
            return False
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
        if (char_type not in DEFAULT_CHAR_ABILITIES or not add_infos or
                any(info is None or not 0 <= info[1] < 1 << 63 for info in add_infos)):
            raise BusinessRejected("Invalid body shape addition")
        added: list[tuple[int, int, int, str | None, int, dict[int, int]]] = []
        with self._write_tx():
            count, maximum = self.db.execute(
                "SELECT COUNT(*), COALESCE(MAX(shape_id), 0) FROM vd_body_shapes WHERE sid=?", (sid,)
            ).fetchone()
            if count + len(add_infos) > 64 or maximum + len(add_infos) >= 1 << 63:
                raise BusinessRejected("Body shape capacity limit exceeded")
            next_id = max(maximum + 1, 1)
            for info in add_infos:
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
        char_type: int,
        update_infos: dict[int, tuple[int, str | None, int, dict[int, int]] | None],
    ) -> list[tuple[int, int, int, str | None, int, dict[int, int]]]:
        if (char_type not in DEFAULT_CHAR_ABILITIES or not update_infos or any(
            info is None or info[0] != key or not 0 < key < 1 << 63 or not 0 <= info[2] < 1 << 63
            for key, info in update_infos.items()
        )):
            raise BusinessRejected("Invalid body shape update")
        updated: list[tuple[int, int, int, str | None, int, dict[int, int]]] = []
        with self._write_tx():
            for shape_id, info in sorted(update_infos.items()):
                tag, skin_id, opts = info[1], int(info[2]), {int(k): int(v) for k, v in info[3].items()}
                existing = self.db.execute(
                    "SELECT style_type, limited_character_type FROM vd_body_shapes WHERE sid=? AND shape_id=?",
                    (sid, shape_id),
                ).fetchone()
                if existing is None or existing[1] not in (0, char_type):
                    raise BusinessRejected("Body shape unavailable to this character")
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
            self.db.execute(
                "INSERT INTO vd_world_state(sid, uid, level_id, epoch, pending_town_marker, "
                "town_baseline_pos, town_baseline_rev, updated_utc) VALUES (?, ?, 2001, 0, ?, ?, 0, ?)",
                (sid, str(uid), None, bytes(12), now),
            )
            self.db.execute(
                "INSERT INTO vd_story_state(sid, story_line, current_phase, current_done, "
                "goals_json, stories_json, contents_json, updated_utc) VALUES (?, 110101, 110101010, 0, ?, ?, ?, ?)",
                (
                    sid,
                    json.dumps([[1101010101, 0, False, 0]], separators=(",", ":")),
                    json.dumps([[110101, 1, 110101010]], separators=(",", ":")),
                    "[]",
                    now,
                ),
            )
            self._ensure_multi_char_defaults_in_tx(sid, base_fields, fresh=True)
            self._seed_starter_items_in_tx(sid)
        return {"sid": sid, "slot": slot, "character_type": char_type, "name": name}

    def _seed_starter_items_in_tx(self, sid: int) -> None:
        # Fresh Create only. Keep the two-copy policy, existing equipped items,
        # the four known exclusions, and the original order of allocated IDs.
        owned = Counter(did for did, in self.db.execute(
            "SELECT data_id FROM vd_inventory_items WHERE sid=? AND (type_id=? OR data_id BETWEEN 70000000 AND 71000000)",
            (sid, OUTFIT_ITEM),
        ))
        outfits, colors = [], {}
        for key in sorted(self.item_catalog, key=int):
            did = int(key)
            if self.item_catalog[key]["category"] != 4 or did in BLOCKED_OUTFITS or owned[did] >= 2:
                continue
            outfits.extend([did] * (2 - owned[did]))
            colors[key] = OUTFIT_COLORS.get(key) or {}
        gestures = [did for did in RESERVED_GESTURES if not owned[did]]
        if not outfits and not gestures:
            return
        now = _now_toz_ticks()
        first = self._reserve_item_ids_in_tx(sid, len(outfits) + len(gestures))
        if first is None:
            raise BusinessRejected("Insufficient capacity for starter items")
        extra = json.dumps(_default_outfit_extra(), separators=(",", ":"))
        for items, type_id, start, detail in ((outfits, OUTFIT_ITEM, first, extra),
                                              (gestures, ITEM_BASE, first + len(outfits), None)):
            if items:
                self.db.execute(
                    "INSERT INTO vd_inventory_items(sid,item_db_id,type_id,storage_type,data_id,amount,"
                    "create_date_raw64,update_date_raw64,extra_json) "
                    "SELECT ?,?+key,?,?,value,1,?,?,? FROM json_each(?)",
                    (sid, start, type_id, STORAGE_INVENTORY, now, now, detail, json.dumps(items)),
                )
        self.db.execute(
            "INSERT OR IGNORE INTO vd_outfit_color_slots(sid,data_id,color_slot_id,hex_colors_json) "
            "SELECT ?,CAST(key AS INTEGER),0,value FROM json_each(?)",
            (sid, json.dumps(colors, separators=(",", ":"))),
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
            "vd_collected_loot",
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
        return True

    # ---- BossRetry MapPointPack persistence ----

    def record_boss_retry_point(
        self,
        sid: int,
        level_id: int,
        actor_label: str,
        *,
        retry_boss_data_id: int | None = None,
    ) -> None:
        expected = RETRY_IDS.get(actor_label)
        if not expected or retry_boss_data_id not in (None, expected) or map_point_target_level(actor_label) != level_id:
            raise ValueError("Unregistered boss retry point")
        with self._write_tx():
            self.db.execute(
                "INSERT INTO vd_boss_retry_points "
                "(sid, level_id, actor_label, retry_boss_data_id, state, retry_count, next_retry_ticks) "
                "VALUES (?, ?, ?, ?, 2, 0, 0) "
                "ON CONFLICT(sid, actor_label) DO UPDATE SET "
                "level_id=excluded.level_id, retry_boss_data_id=excluded.retry_boss_data_id",
                (sid, level_id, actor_label, expected),
            )

    def start_retry(self, sid: int, epoch: int, label: str) -> None:
        level_id = map_point_target_level(label)
        with self._write_tx():
            used = self.db.execute(
                "UPDATE vd_world_state SET active_retry_label=?, updated_utc=? "
                "WHERE sid=? AND epoch=? AND level_id=? AND active_retry_label IS NULL",
                (label, _now(), sid, epoch, level_id),
            )
            if not used.rowcount or not self.db.execute(
                "UPDATE vd_boss_retry_points SET retry_count=retry_count+1 "
                "WHERE sid=? AND level_id=? AND actor_label=? AND retry_boss_data_id=? AND state=2",
                (sid, level_id, label, RETRY_IDS[label]),
            ).rowcount:
                raise BusinessRejected("Retry unavailable or already in progress")

    def _end_retry_in_tx(self, sid: int, label: str, epoch: int) -> None:
        if not self.db.execute(
            "UPDATE vd_world_state SET active_retry_label=NULL, updated_utc=? "
            "WHERE sid=? AND level_id=? AND epoch=? AND active_retry_label=?",
            (_now(), sid, map_point_target_level(label), epoch, label),
        ).rowcount:
            raise ValueError("Retry no longer belongs to the active world")

    def end_retry(self, sid: int, label: str, epoch: int) -> None:
        with self._write_tx():
            self._end_retry_in_tx(sid, label, epoch)

    def get_boss_retry_points(self, sid: int) -> list[tuple[int, str, int, int, int]]:
        rows = self.db.execute(
            "SELECT retry_boss_data_id, actor_label, state, retry_count, next_retry_ticks, level_id "
            "FROM vd_boss_retry_points WHERE sid=? ORDER BY level_id, actor_label",
            (sid,),
        ).fetchall()
        return [(int(r[0]), str(r[1]), int(r[2]), int(r[3]), int(r[4])) for r in rows
                if RETRY_IDS.get(r[1]) == r[0] and map_point_target_level(r[1]) == r[5]]

    # ---- Inscription CRUD ----

    def query_inscriptions(self, sid: int) -> dict[int, tuple[int, int, int]]:
        rows = self.db.execute(
            "SELECT ins_id, enhance, equip_slot FROM vd_inscriptions WHERE sid=? ORDER BY rowid",
            (sid,),
        ).fetchall()
        return {
            idx + 1: (int(r[0]), int(r[1]), int(r[2]))
            for idx, r in enumerate(rows)
        }

    def enhance_inscription(self, sid: int, ins_id: int) -> tuple[int, int, int] | None:
        if type(ins_id) is not int or not 0 < ins_id < 1 << 63:
            return None
        # Enhance is not an acquisition request. Preserve legacy owned records;
        # an ID alone cannot tell us the owner, an unlock condition or an effect.
        with self._write_tx():
            return self.db.execute(
                "UPDATE vd_inscriptions SET enhance=enhance+1 "
                "WHERE sid=? AND ins_id=? AND enhance BETWEEN 0 AND 4294967294 "
                "AND equip_slot BETWEEN 0 AND 4294967295 RETURNING ins_id, enhance, equip_slot",
                (sid, ins_id),
            ).fetchone()

    # ---- Battle Pass ----

    def _pass_progress_in_tx(self, sid: int, actions: list[tuple[int, str, int]]) -> list[dict[str, Any]]:
        """Advance only observed actions, in the transaction that accepted them."""
        points = 0
        for command, argument, amount in actions:
            for mid in PASS_OBJECTIVES.get((command, argument), ()):
                spec = PASS_MISSIONS[mid]
                limit = spec["count"]
                # Capped missions do not update or return a row. Only the
                # transition that reaches the threshold awards season points.
                advanced = self.db.execute(
                    "INSERT INTO vd_battle_pass_missions(sid, season_id, mission_id, count) VALUES(?, ?, ?, ?) "
                    "ON CONFLICT(sid, season_id, mission_id) DO UPDATE SET count=min(count+excluded.count, ?) "
                    "WHERE count<? RETURNING count",
                    (sid, BATTLE_PASS["season"], mid, min(amount, limit), limit, limit),
                ).fetchone()
                if advanced and advanced[0] == limit:
                    points += spec["points"]
        if not points:
            return []
        changed, _ = self._grant_items_in_tx(sid, [(BATTLE_PASS["point_item"], points)], self.item_catalog)
        return changed

    def get_battle_pass_state(
        self, sid: int, season_id: int = 1
    ) -> tuple[list[tuple[int, int]], list[tuple[int, None]]]:
        if season_id != BATTLE_PASS["season"]:
            return [], []
        counts = dict(self.db.execute(
            "SELECT mission_id, count FROM vd_battle_pass_missions WHERE sid=? AND season_id=?",
            (sid, season_id),
        ))
        rewards = self.db.execute(
            "SELECT reward_id FROM vd_battle_pass_rewards WHERE sid=? AND season_id=? ORDER BY reward_id",
            (sid, season_id),
        )
        # Project the catalog without manufacturing completed tasks or rewriting legacy rows.
        return (
            [(mid, min(spec["count"], max(0, counts.get(mid, 0)))) for mid, spec in PASS_MISSIONS.items()],
            [(rid, None) for rid, in rewards if rid in PASS_TIERS],
        )

    def receive_battle_pass_reward(
        self, sid: int, reward_id: int, season_id: int = 1
    ) -> tuple[bool, int]:
        if season_id != BATTLE_PASS["season"] or reward_id not in PASS_TIERS:
            return False, 1
        if self.db.execute(
            "SELECT 1 FROM vd_battle_pass_rewards WHERE sid=? AND season_id=? AND reward_id=?",
            (sid, season_id, reward_id),
        ).fetchone():
            return False, 241
        # DT_BattlePassRewardData contains only array headers in this build's dump.
        # Without item IDs and amounts a claim must not consume the tier.
        return False, 1

    def receive_all_battle_pass_rewards(self, sid: int, season_id: int = 1) -> tuple[int, list]:
        # The result is for newly issued rewards, never a replay of old claims.
        return 1, []
