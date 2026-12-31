"""Pure wire encoders/decoders reusing tools/toz_* codecs without runtime bloat."""
import struct
import sys

from vd_server import TOOLS
from vd_server.rules import RETRY_IDS

if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from toz_auth_codec import (  # noqa: E402
    CLIENT_STATE_UPDATE,
    GAME_CIPHER_IDS,
    INFO_AUTHENTICATE,
    INFO_AUTHENTICATE_COMPLETE,
    client_state_metadata,
    decode_payload,
    encode_auth_complete,
    encode_client_state_result,
    initial_auth_metadata,
)
from toz_body_codec import (  # noqa: E402
    encode_engine_string,
    encode_name_reservation_result,
    inspect_name_reservation,
)
from toz_character_codec import (  # noqa: E402
    Reader,
    CREATE as USER_SLOT_CREATE,
    CREATE_RESULT as USER_SLOT_CREATE_RESULT,
    encode_create_result,
    expand_local_body_shape,
    encode_query_result,
    encode_slot,
    parse_create,
    parse_slot_settings,
)
from toz_contents_unlock_codec import (  # noqa: E402
    CONTENTS_UNLOCKED_NOTICE,
    encode_contents_unlock_pack,
    encode_contents_unlocked_notice,
)
from toz_crypto_session import PerMessageCipher, derive_key_iv  # noqa: E402
from toz_entry_codec import (  # noqa: E402
    ENTER,
    ENTER_RESULT,
    FIELDS,
    encode_enter_result,
    fresh_local_fields,
    parse_enter,
    validate_enter_result_identity,
)
from toz_frame_codec import (  # noqa: E402
    GENERAL_HEADER,
    MAGIC,
    FrameDecoder,
    encode_general,
    encode_hello,
)

CAP = 262144
from toz_gameplay_journal import GOAL_EVENT_UPDATE, MONSTER_KILLED  # noqa: E402
from toz_gameplay_minimum_markers import guarded_gameplay_metadata  # noqa: E402
from toz_hello_codec import decode_initial_hello_data  # noqa: E402
from toz_inventory_codec import ITEM_QUERY, ITEM_QUERY_RESULT, parse_item_query  # noqa: E402
from toz_item_update_codec import (  # noqa: E402
    BATTLE_ITEM,
    ITEM_BASE,
    ITEM_UPDATE,
    MAX_ENTRIES as MAX_INVENTORY_ITEMS,
    OUTFIT_ITEM,
    decode_item_query_result,
    encode_item_query_result,
    encode_item_update,
)
from toz_map_point_teleport_wire import (  # noqa: E402
    REQUEST_OUTER as MAP_REQUEST,
    RESULT_OUTER as MAP_RESULT,
    decode_request as decode_map_request,
    encode_result as encode_map_result,
)
from toz_non_town_level_wire import (  # noqa: E402
    decode_non_town_result,
    encode_battle_info,
    encode_non_town_result,
)
from toz_position_codec import (  # noqa: E402
    POSITION_RESULT,
    POSITION_UPDATE,
    encode_position_result,
    parse_position_update,
)
from toz_rsa_session import RsaSession  # noqa: E402
from toz_story_codec import (  # noqa: E402
    GOAL_PROGRESS_NOTICE,
    STORY_PACK,
    STORY_PHASE_CHANGE,
    encode_story_goal_notification,
    encode_story_goal_progress,
    encode_story_goal_progress_pack,
    encode_story_line,
    encode_story_phase_change,
)
from toz_story_snapshot import MAX_ENTRIES, decode_entry_story_prefix  # noqa: E402
from toz_story_terminal_codec import (  # noqa: E402
    STORY_LINE_COMPLETE,
    STORY_LINE_OPEN,
    StoryLineFields,
    encode_story_line_complete,
    encode_story_line_open,
)
from toz_welcome_codec import encode_welcome_engine_data  # noqa: E402
from toz_world_codec import (  # noqa: E402
    LEVEL_ENTER,
    LEVEL_ENTER_RESULT,
    encode_initial_town_result,
    encode_saved_town_result,
    parse_level_enter,
)

CLIENT_STATE_RESULT = 0x0C320F9D
ROLE_QUERY = 0x04C2B42F
ROLE_QUERY_RESULT = 0x2A25E895
NAME_RESERVE = 0xC29C22FA
NAME_RESERVE_RESULT = 0xB5F7344C
NAME_CANCEL = 0x74F291D8
NAME_CANCEL_RESULT = 0x5250EBD0
MONSTER_KILLED_RESULT = 0x5C39CBDF
GOAL_EVENT_ACK = 0xB93F7289

CAMP_ACTIVATE = 0x74147FF5
CAMP_ACTIVATE_RESULT = 0x09B003E6
CAMP_ENTER = 0x89BC6DDA
CAMP_ENTER_RESULT = 0xB56A1A2E
CAMP_REST = 0xB1FB4F31
CAMP_REST_RESULT = 0x271034F4
CAMP_LEAVE = 0x84312D90
CAMP_LEAVE_RESULT = 0xFECE7D6E
BOSS_BATTLE_START = 0x9F2F3E3B
BOSS_BATTLE_START_RESULT = 0x6E5E627B
BOSS_RETRY_ENTER = 0xFD9B4C32
BOSS_RETRY_ENTER_RESULT = 0x0AF90B26
BOSS_RETRY_LEAVE = 0x8D3CE893
BOSS_RETRY_LEAVE_RESULT = 0xA0338124
BOSS_RETRY_USE = 0x224397A5
BOSS_RETRY_USE_RESULT = 0x119A97F7
PLAYER_DEAD = 0x54021A87
PLAYER_DEAD_RESULT = 0xEDD14A09
ENTITY_INTERACT = 0x4D053C46
ENTITY_INTERACT_RESULT = 0x33060468
REWARD_ITEM_NOTICE_DATA_PACK = 0xFCA158B2
REWARD_ITEM_NOTICE_DATA = 0x0BCD1208
ITEM_MOVE = 0x1456C615
ITEM_MOVE_RESULT = 0x06EDDC39
ITEM_DELETE = 0xB4AAA657
ITEM_DELETE_RESULT = 0xD145AD51
STORAGE_INVENTORY = 0
STORAGE_WAREHOUSE = 1
SET_TRIGGER = 0x9D894C28
SET_TRIGGER_RESULT = 0xBDB49C4C
RED_DOT_OFF = 0x189922EB
RED_DOT_OFF_RESULT = 0x8308D6FC
STORY_AUTO_PROGRESS_CHANGE = 0x1DFEC205
STORY_AUTO_PROGRESS_CHANGE_RESULT = 0xC346338D
DIFFICULTY_CHANGE = 0xA701DF8F
DIFFICULTY_CHANGE_RESULT = 0xB7485247
NPC_GREETING = 0xEECFC7E9
NPC_GREETING_RESULT = 0xA7F89DC8
CONTROL_KEY_SET = 0xBE6FA5EA
CONTROL_KEY_SET_RESULT = 0x2A6CE13A
QUICK_SLOT_UPDATE = 0x7188707E
QUICK_SLOT_UPDATE_RESULT = 0x6D997244
FELLOW_CHANGE = 0x994B619C
FELLOW_CHANGE_RESULT = 0xA2797E51
FELLOW_CLEAR = 0xE1E4BF67
FELLOW_CLEAR_RESULT = 0x711B38AB
ITEM_USE = 0xF0C0E266
ITEM_USE_RESULT = 0xC54C331A
GESTURE_USE = 0xF0619367
GESTURE_USE_RESULT = 0x3D3C8477
ACCOUNT_OPTION_SET = 0x845890EC
ACCOUNT_OPTION_SET_RESULT = 0x76E556D9
USER_SLOT_EXIT = 0x5E67251D
USER_SLOT_EXIT_RESULT = 0xAD3BC2F6
USER_SLOT_DELETE = 0xB4AD0558
USER_SLOT_DELETE_RESULT = 0xA4F25AF6

INSCRIPTION_INFO = 0xE8134DDD
INSCRIPTION_QUERY = 0x60D0416B
INSCRIPTION_QUERY_RESULT = 0x0534EF2F
INSCRIPTION_ENHANCE = 0x8EA92D37
INSCRIPTION_ENHANCE_RESULT = 0x7C7B87A2

BATTLE_PASS_MISSION_INFO = 0xE1EC161F
BATTLE_PASS_REWARD_INFO = 0xF0EA36F9
BATTLE_PASS_PACK = 0xE1F7574A
BATTLE_PASS_SEASON_INFO_QUERY = 0xA4DE0333
BATTLE_PASS_SEASON_INFO_QUERY_RESULT = 0x8B4F2D17
BATTLE_PASS_RECEIVE_REWARD = 0x1BF327A2
BATTLE_PASS_RECEIVE_REWARD_RESULT = 0xF8FA425C
BATTLE_PASS_RECEIVE_ALL_REWARDS = 0xDA94D624
BATTLE_PASS_RECEIVE_ALL_REWARDS_RESULT = 0x8906DDF8
BATTLE_PASS_MISSION_COMPLETE = 0x8A9C97AB

ACCOUNT_LEVEL_QUERY = 0xDB3FD0D9
ACCOUNT_LEVEL_QUERY_RESULT = 0xC8460D13
ACCOUNT_LEVEL_CHANGE = 0x2CD10422

MISSION_MATCHING_START = 0x258C9670
MISSION_MATCHING_START_RESULT = 0x6D443DBE
MISSION_MATCHING_SYNC = 0xECE5C04E
MISSION_GAME_START = 0xA572C710
MISSION_END = 0x2403B73B
MISSION_MATCHING_CANCEL = 0xBB561A89
MISSION_MATCHING_CANCEL_RESULT = 0x18FA7175
MISSION_LEAVE = 0x74BF7047
MISSION_LEAVE_RESULT = 0xD984C63A
MATCH_MMO = 0x4DBEB5A1
MATCH_MMO_RESULT = 0xE7E9036D
NGS_TO_SERVER_MESSAGE = 0x0711A2CA
NGS_TO_SERVER_MESSAGE_RESULT = 0x33AE02FA

ABILITY_PACK = 0x5AE5E587
CHARACTER_ABILITY_INFO = 0x38811C34
ABILITY_INFO = 0x59F18A42
ABILITY_SLOT_OPEN = 0xDB596515
ABILITY_SLOT_OPEN_RESULT = 0xBD884936
ITEM_ABILITY_POINT = 90101001
ITEM_FLOVIAN_FLASK = 20101001

SKILL_SYNC = 0xC9F9C3FA
SKILL_PACK = 0xB9953493
BATTLE_ITEM_USE_SYNC = 0x534BC709
QUICK_SLOT_INFO = 0x00564A57
PLAYABLE_CHARACTER_TYPE_INFO = 0xC347E3D1
FELLOW_INFO = 0x2F17F8D1

MAP_POINT_PACK = 0xB42DE08B
BOSS_RETRY_MAP_POINT_INFO = 0x62BF319A
MAP_POINT_PACK_SYNC = 0xEB4FCF2E
DEFAULT_SPAWNS = {
    2001: "Colhen_PlayerStartArea",
    1001: "PlayerStart_Northruin01",
    1002: "PlayerStart_Icevalley01",
    1501: "PlayerStart_IceValley_Hidden_01",
    1502: "PlayerStart_Ainle_Hidden01",
}
# DT_MapPointData (current-map-points-v3-20261124), excluding disabled gaps.
# Hidden battle entrances are reached via matching, never ordinary map travel.
CAMP_LOCATIONS = {
    1001: frozenset(f"Campsite_Northruin{i:02}" for i in (1, 2, 3, 4, 5, 7, 8, 9, 10, 12, 13)),
    1002: frozenset(f"Campsite_Icevalley{i:02}" for i in (1, 2, 3, 4, 5, 7, 9, 10, 11, 12, 14, 15, 16, 17)),
}
TOWN_MARKERS = frozenset({
    "ColhenPlayerStart", "Colhen_PlayerStartArea", "Colhen_PlayerStartArea2",
    "StoryStartPoint_Colhen_SL_C1EP1_05_01", "VinLandmark_Colhen_Blacksmith",
    "VinLandmark_Colhen_church", "VinLandmark_Colhen_inn", "VinLandmark_Colhen_office",
    "VinLandmark_Colhen_Shop", *(f"StoryPlayerStart{i:02}" for i in range(1, 7)),
})
BATTLE_MARKERS = {
    label.lower(): (label, level_id)
    for level_id, camps in CAMP_LOCATIONS.items()
    for label in (*camps, DEFAULT_SPAWNS[level_id])
}
BATTLE_MARKERS.update({
    label.lower(): (label, 1001 if label.startswith("BP_Retry_Northruin") else 1002)
    for label in RETRY_IDS
})
COLHEN_POINTS = (b"Colhen_PlayerStartArea", b"Colhen_PlayerStartArea2")

PERK_GROUP_LEVEL = 0x5EBC6424
PERK_INFO = 0x6C1EC6CD
PERK_PACK = 0xE6C291E5
PERK_SYNC = 0xF6911C18

UTILITY_STAT_INFO = 0xF11A74A0
UTILITY_STAT_PACK = 0x5715296A
UTILITY_STAT_SYNC = 0xC5FFED14

STAT_INFO = 0xCEB85BA8
STAT_PACK = 0xAFE15E89
STAT_SYNC = 0x40590918
STAT_QUERY = 0xB1BA1A4C
STAT_QUERY_RESULT = 0xFA7F58F5

WEAPON_CRAFTING_INFO = 0x68CDDFC2
WEAPON_CRAFTING_PACK = 0xA8FB1069
WEAPON_CRAFTING_UNLOCKED = 0x41E9AC65
WEAPON_CRAFTING_QUERY = 0x812476C7
WEAPON_CRAFTING_QUERY_RESULT = 0xB389A754
WEAPON_CRAFTING_CRAFT = 0x404CB620
WEAPON_CRAFTING_CRAFT_RESULT = 0x66DD0903
WEAPON_CRAFTING_UPGRADE = 0x406A2F53
WEAPON_CRAFTING_UPGRADE_RESULT = 0x3004DFFC
WEAPON_CRAFTING_RED_DOT_OFF = 0xFF9A9336
WEAPON_CRAFTING_RED_DOT_OFF_RESULT = 0xBB7E3974

OUTFIT_WEAR_INFO = 0x60D06DB8
OUTFIT_DYE_INFO = 0x65358891
OUTFIT_COLOR_SLOT_INFO = 0x98B8B6AD
OUTFIT_COLOR_SLOT_PACK = 0x14F73C8B
OUTFIT_COLOR_SLOT_ADD_SYNC = 0xF9F2051D
OUTFIT_SHOP_INFO = 0x183F452C
OUTFIT_SHOP_INFO_PACK = 0x3AA7EF99

OUTFIT_UPDATE = 0xDFA76A2D
OUTFIT_UPDATE_RESULT = 0xFF90A76B
OUTFIT_OPTION_UPDATE = 0x20BE43B2
OUTFIT_OPTION_UPDATE_RESULT = 0x06258B9D
OUTFIT_DYE = 0xD0A32FCD
OUTFIT_DYE_RESULT = 0xA8F3DF23
OUTFIT_COLOR_SLOT_BUY = 0xA357C68D
OUTFIT_COLOR_SLOT_BUY_RESULT = 0xD39FF24C
OUTFIT_SHOP_BUY = 0x74C876FB
OUTFIT_SHOP_BUY_RESULT = 0xE62EACEF

GESTURE_PRESET_INFO = 0x2D744E1C
GESTURE_PRESET_UPDATE = 0xFFA5F7E4
GESTURE_PRESET_UPDATE_RESULT = 0xEEDE24FC

CHARACTER_BODY_SHAPE = 0x36E86CE5
CHARACTER_BODY_SHAPE_ADD_INFO = 0x86E854E6
CHARACTER_BODY_SHAPE_UPDATE_INFO = 0xE72C262C
CHARACTER_BODY_SHAPE_PACK = 0x92600017

CHARACTER_BODY_SHAPE_CHANGE = 0x4488871C
CHARACTER_BODY_SHAPE_CHANGE_RESULT = 0xCCE10BD1
CHARACTER_BODY_SHAPE_SLOT_ADD = 0x898DD9C9
CHARACTER_BODY_SHAPE_SLOT_ADD_RESULT = 0x2A337D0B
CHARACTER_BODY_SHAPE_SLOT_UPDATE = 0x5EA0AC02
CHARACTER_BODY_SHAPE_SLOT_UPDATE_RESULT = 0x29B4E4D7


def wrap_general(outer_id: int, body: bytes) -> bytes:
    """Encode a plaintext-confirmed general Toz frame."""
    return encode_general(
        body,
        writer_r9_argument=0xFFFFFFFF,
        message_type_id=outer_id,
        auxiliary_context_id=0xFFFFFFFF,
        max_frame_bytes=CAP,
        plaintext_confirmed=True,
    )


def _require_u32(value: int) -> int:
    if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
        raise ValueError("Explicit uint32 value required")
    return value


def _require_u64(value: int) -> int:
    if type(value) is not int or not 0 <= value <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError("Explicit uint64 value required")
    return value


def _read_nullable_string(reader: Reader, *, max_bytes: int = CAP) -> str | None:
    marker = reader.take(1)
    if marker == b"\x01":
        return None
    if marker != b"\x00":
        raise ValueError("Unsupported string null marker")
    count = reader.u32()
    if count > max_bytes:
        raise ValueError("String exceeds local support bound")
    try:
        return reader.take(count).decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise ValueError("Invalid UTF-8 string") from None


def _read_bool(reader: Reader) -> bool:
    b = reader.take(1)[0]
    if b not in (0, 1):
        raise ValueError("Canonical boolean 00/01 required")
    return bool(b)


def decode_empty_request(body: bytes, expected_id: int) -> None:
    reader = Reader(body)
    reader.typed(expected_id)
    reader.finish()


def decode_u32_request(body: bytes, expected_id: int) -> int:
    reader = Reader(body)
    reader.typed(expected_id)
    value = reader.u32()
    reader.finish()
    return value


def decode_u32_u32_request(body: bytes, expected_id: int) -> tuple[int, int]:
    reader = Reader(body)
    reader.typed(expected_id)
    first = reader.u32()
    second = reader.u32()
    reader.finish()
    return first, second


def decode_u64_request(body: bytes, expected_id: int) -> int:
    reader = Reader(body)
    reader.typed(expected_id)
    value = reader.u64()
    reader.finish()
    return value


def decode_bool_request(body: bytes, expected_id: int) -> bool:
    reader = Reader(body)
    reader.typed(expected_id)
    flag = _read_bool(reader)
    reader.finish()
    return flag


def decode_string_request(body: bytes, expected_id: int) -> str | None:
    reader = Reader(body)
    reader.typed(expected_id)
    value = _read_nullable_string(reader)
    reader.finish()
    return value


def decode_player_dead(body: bytes) -> dict[str, int | str | None]:
    reader = Reader(body)
    reader.typed(PLAYER_DEAD)
    sid = reader.u64()
    reason = reader.u32()
    source_id = _read_nullable_string(reader)
    reader.finish()
    return {"sid": sid, "reason": reason, "source_id": source_id}


def decode_entity_interact(body: bytes) -> tuple[int, str | None]:
    reader = Reader(body)
    reader.typed(ENTITY_INTERACT)
    network_id = reader.u32()
    tag = _read_nullable_string(reader)
    reader.finish()
    return network_id, tag


def decode_set_trigger(body: bytes) -> tuple[int, bool]:
    reader = Reader(body)
    reader.typed(SET_TRIGGER)
    network_id = reader.u32()
    is_disabled = _read_bool(reader)
    reader.finish()
    return network_id, is_disabled


def decode_item_use(body: bytes) -> tuple[int, int]:
    reader = Reader(body)
    reader.typed(ITEM_USE)
    item_db_id = reader.u64()
    amount = reader.u32()
    reader.finish()
    return item_db_id, amount


def decode_gesture_use(body: bytes) -> tuple[int, str | None]:
    reader = Reader(body)
    reader.typed(GESTURE_USE)
    item_db_id = reader.u64()
    montage_tag = _read_nullable_string(reader)
    reader.finish()
    return item_db_id, montage_tag


def decode_nullable_collection_tail(body: bytes, expected_id: int) -> bytes:
    reader = Reader(body)
    reader.typed(expected_id)
    tail_start = reader.position
    marker = reader.take(1)
    if marker == b"\x01":
        reader.finish()
        return body[tail_start:]
    if marker != b"\x00":
        raise ValueError("Canonical collection marker 00/01 required")
    count = reader.u32()
    if count > 1024:
        raise ValueError("Collection count exceeds local bound")
    return body[tail_start:]


def decode_account_option_set(
    body: bytes, expected_id: int = ACCOUNT_OPTION_SET
) -> tuple[bytes, dict[int, bool]]:
    reader = Reader(body)
    reader.typed(expected_id)
    tail_start = reader.position
    marker = reader.take(1)
    if marker == b"\x01":
        reader.finish()
        return body[tail_start:], {}
    if marker != b"\x00":
        raise ValueError("Canonical collection marker 00/01 required")
    count = reader.u32()
    if count > 1024:
        raise ValueError("Collection count exceeds local bound")
    opts: dict[int, bool] = {}
    for _ in range(count):
        key = reader.u32()
        flag = reader.take(1)
        if flag not in (b"\x00", b"\x01"):
            raise ValueError("Canonical bool byte 00/01 required")
        if key in opts:
            raise ValueError(f"Duplicate account option key={key}")
        opts[key] = flag == b"\x01"
    reader.finish()
    return body[tail_start:], opts


def encode_u32_result(result_id: int, value: int) -> bytes:
    return b"\0" + struct.pack("<II", _require_u32(result_id), _require_u32(value))


def encode_u32_u32_result(result_id: int, first: int, second: int) -> bytes:
    return b"\0" + struct.pack(
        "<III", _require_u32(result_id), _require_u32(first), _require_u32(second)
    )


def encode_u32_bool_result(result_id: int, result: int, flag: bool) -> bytes:
    return b"\0" + struct.pack(
        "<IIB", _require_u32(result_id), _require_u32(result), int(bool(flag))
    )


def encode_u32_u64_result(result_id: int, result: int, value: int) -> bytes:
    return b"\0" + struct.pack(
        "<IIQ", _require_u32(result_id), _require_u32(result), _require_u64(value)
    )


def encode_campsite_rest_result(*, result: int = 0, battle_json: bytes = b"{}") -> bytes:
    return (
        b"\0"
        + struct.pack("<II", CAMP_REST_RESULT, _require_u32(result))
        + encode_battle_info(payload_utf8=battle_json, selector=1)
    )


def encode_boss_retry_enter_result(
    *,
    result: int = 0,
    network_id: int,
    retry_count: int = 0,
    dt_kind: int = 0,
    dt_ticks: int = 0,
) -> bytes:
    return b"\0" + struct.pack(
        "<IIIIIQ",
        BOSS_RETRY_ENTER_RESULT,
        _require_u32(result),
        _require_u32(network_id),
        _require_u32(retry_count),
        _require_u32(dt_kind),
        _require_u64(dt_ticks),
    )


def encode_player_dead_result(
    *, result: int = 0, revive_map_point: str, battle_json: bytes = b"{}"
) -> bytes:
    return (
        b"\0"
        + struct.pack("<II", PLAYER_DEAD_RESULT, _require_u32(result))
        + encode_engine_string(revive_map_point)
        + encode_battle_info(payload_utf8=battle_json, selector=1)
    )


def encode_reward_item_notice_pack(
    rewards: dict[int, dict[int, int]] | None = None,
) -> bytes:
    """Encode RewardItemNoticeDataPack (0xFCA158B2): map<ETozItemStorageType, RewardItemNoticeData>."""
    if not rewards:
        return b"\0" + struct.pack("<IBI", REWARD_ITEM_NOTICE_DATA_PACK, 0, 0)
    groups: list[tuple[int, dict[int, int]]] = [
        (int(storage_type), dict(items))
        for storage_type, items in rewards.items()
        if items
    ]
    out = bytearray(
        b"\0" + struct.pack("<IBI", REWARD_ITEM_NOTICE_DATA_PACK, 0, len(groups))
    )
    for storage_type, items in groups:
        out += struct.pack("<iBI", storage_type, 0, REWARD_ITEM_NOTICE_DATA)
        out += struct.pack("<BI", 0, len(items))
        for data_id, amount in items.items():
            out += struct.pack(
                "<QQ", _require_u64(int(data_id)), _require_u64(int(amount))
            )
    return bytes(out)


def decode_reward_item_notice_pack(body: bytes) -> dict[int, dict[int, int]]:
    reader = Reader(body)
    reader.typed(REWARD_ITEM_NOTICE_DATA_PACK)
    if reader.take(1) != b"\0":
        raise ValueError("Nonnull RewardItemNoticeDataPack map required")
    group_count = reader.u32()
    if group_count > 16:
        raise ValueError("RewardItemNoticeDataPack group count exceeds limit")
    out: dict[int, dict[int, int]] = {}
    for _ in range(group_count):
        storage_type = struct.unpack("<i", reader.take(4))[0]
        reader.typed(REWARD_ITEM_NOTICE_DATA)
        if reader.take(1) != b"\0":
            raise ValueError("Nonnull RewardItemNoticeData map required")
        item_count = reader.u32()
        if item_count > 256:
            raise ValueError("RewardItemNoticeData count exceeds limit")
        group: dict[int, int] = {}
        for _ in range(item_count):
            data_id, amount = struct.unpack("<QQ", reader.take(16))
            group[data_id] = amount
        out[storage_type] = group
    reader.finish()
    return out


def encode_entity_interact_result(
    *,
    result: int = 0,
    network_id: int,
    tag: str | None,
    rewards: dict[int, dict[int, int]] | None = None,
) -> bytes:
    tag_bytes = b"\1" if tag is None else encode_engine_string(tag)
    rewards_bytes = encode_reward_item_notice_pack(rewards)
    return (
        b"\0"
        + struct.pack(
            "<III",
            ENTITY_INTERACT_RESULT,
            _require_u32(result),
            _require_u32(network_id),
        )
        + tag_bytes
        + rewards_bytes
    )


def decode_item_move(body: bytes) -> tuple[int, int, int]:
    """Decode ItemMove_C (0x1456C615): To (i32 ETozItemStorageType), ItemDbID (u64), Amount (u64)."""
    reader = Reader(body)
    reader.typed(ITEM_MOVE)
    to_storage = struct.unpack("<i", reader.take(4))[0]
    item_db_id, amount = struct.unpack("<QQ", reader.take(16))
    reader.finish()
    return to_storage, item_db_id, amount


def encode_item_move_result(*, result: int = 0, item_db_id: int) -> bytes:
    """Encode ItemMoveResult_S (0x06EDDC39): Result (u32), ItemDbID (u64)."""
    return encode_u32_u64_result(ITEM_MOVE_RESULT, result, item_db_id)


def decode_item_delete(body: bytes) -> tuple[int, int]:
    """Decode ItemDelete_C (0xB4AAA657): ItemDbID (u64), DeleteAmount (u32)."""
    reader = Reader(body)
    reader.typed(ITEM_DELETE)
    item_db_id, delete_amount = struct.unpack("<QI", reader.take(12))
    reader.finish()
    return item_db_id, delete_amount


def encode_item_delete_result(*, result: int = 0) -> bytes:
    """Encode ItemDeleteResult_S (0xD145AD51): Result (u32)."""
    return encode_u32_result(ITEM_DELETE_RESULT, result)


def encode_set_trigger_result(
    *, result: int = 0, network_id: int, is_disabled: bool
) -> bytes:
    return b"\0" + struct.pack(
        "<IIIB",
        SET_TRIGGER_RESULT,
        _require_u32(result),
        _require_u32(network_id),
        int(bool(is_disabled)),
    )


def encode_fellow_change_result(
    *, main_type: int, companion_type: int, result: int = 0
) -> bytes:
    """Messages.UserApp.FellowChangeResult_S encodes Result third, after both character types."""
    return b"\0" + struct.pack(
        "<IIII",
        FELLOW_CHANGE_RESULT,
        _require_u32(main_type),
        _require_u32(companion_type),
        _require_u32(result),
    )


def encode_item_use_result(
    *,
    result: int = 0,
    item_db_id: int,
    amount: int,
    item_data_id: int | None = None,
) -> bytes:
    opt = b"\1" if item_data_id is None else (b"\0" + struct.pack("<Q", _require_u64(item_data_id)))
    return (
        b"\0"
        + struct.pack(
            "<IIQI",
            ITEM_USE_RESULT,
            _require_u32(result),
            _require_u64(item_db_id),
            _require_u32(amount),
        )
        + opt
    )


def decode_campsite_activate(body: bytes, *, selector: int = 1) -> int:
    if selector not in (1, 2, 3) or type(body) is not bytes:
        raise ValueError("Exact registered campsite request required")
    return decode_u32_request(body, CAMP_ACTIVATE)


def encode_campsite_activate_result(*, result: int, network_id: int, selector: int = 1) -> bytes:
    if selector not in (1, 2, 3):
        raise ValueError("Exact registered campsite selector required")
    if not (0 <= result <= 0xFFFFFFFF and 0 <= network_id <= 0xFFFFFFFF):
        raise ValueError("Explicit uint32 result and network_id required")
    return encode_u32_u32_result(CAMP_ACTIVATE_RESULT, result, network_id)


def encode_boss_retry_map_point_info(
    *,
    retry_boss_data_id: int,
    actor_label: str,
    state: int = 2,
    retry_count: int = 0,
    next_retry_ticks: int = 0,
) -> bytes:
    return (
        b"\0"
        + struct.pack("<IQ", BOSS_RETRY_MAP_POINT_INFO, _require_u64(int(retry_boss_data_id)))
        + encode_engine_string(actor_label)
        + struct.pack(
            "<iiIq",
            _require_i32(int(state)),
            _require_i32(int(retry_count)),
            1,
            int(next_retry_ticks),
        )
    )


def merge_map_point_pack(
    raw: bytes,
    activated_names: list[str] | tuple[str, ...],
    *,
    selector: int = 1,
    boss_retry_infos: list[tuple[int, str, int, int, int]] | tuple[tuple[int, str, int, int, int], ...] = (),
) -> bytes:
    """Merge campsites and current retry data by actor label, preserving unrelated entries."""
    if selector not in (1, 2, 3) or type(raw) is not bytes:
        raise ValueError("Original MapPointPack and valid selector required")
    if raw == b"\1":
        if activated_names or boss_retry_infos:
            raise ValueError("Cannot invent a nonnull MapPointPack from a null component")
        return raw

    reader = Reader(raw)
    reader.typed(MAP_POINT_PACK)
    if reader.take(1) != b"\0":
        raise ValueError("Nonnull ActivatedCampsites array required")
    count_pos = reader.position
    count = reader.u32()
    names_start = reader.position
    if count > (len(raw) - names_start - 5) // 5:
        raise ValueError("ActivatedCampsites cannot fit before BossRetry array")
    seen = {reader.text() for _ in range(count)}
    names_end = reader.position
    if reader.take(1) != b"\0":
        raise ValueError("Nonnull BossRetry array required")
    boss_count = reader.u32()
    boss_entries = {}
    for _ in range(boss_count):
        start = reader.position
        reader.typed(BOSS_RETRY_MAP_POINT_INFO)
        reader.u64()
        label = reader.text()
        reader.take(20)
        if label in boss_entries:
            raise ValueError("Duplicate BossRetry actor label")
        boss_entries[label] = raw[start:reader.position]
    reader.finish()

    additions = []
    output_size = len(raw)
    for name in activated_names:
        if type(name) is not str:
            raise ValueError("Campsite name must be str")
        if name in seen:
            continue
        payload = name.encode("utf-8", errors="strict")
        if len(payload) > 4096:
            raise ValueError("Campsite name exceeds limit")
        encoded = encode_engine_string(name)
        if encoded[5:] != payload:
            raise ValueError("Campsite name normalization mismatch")
        output_size += len(encoded)
        if output_size > 65536:
            raise ValueError("Merged MapPointPack exceeds limit")
        additions.append(encoded)
        seen.add(name)

    for data_id, label, state, count_used, ticks in boss_retry_infos:
        if not data_id and label in boss_entries:
            continue
        encoded = encode_boss_retry_map_point_info(
            retry_boss_data_id=data_id, actor_label=label, state=state,
            retry_count=count_used, next_retry_ticks=ticks,
        )
        output_size += len(encoded) - len(boss_entries.get(label, b""))
        if output_size > 65536:
            raise ValueError("Merged MapPointPack exceeds limit")
        boss_entries[label] = encoded

    if not additions and not boss_retry_infos:
        return raw
    boss_tail = b"\0" + struct.pack("<I", len(boss_entries)) + b"".join(boss_entries.values())
    return (
        raw[:count_pos]
        + struct.pack("<I", count + len(additions))
        + raw[names_start:names_end]
        + b"".join(additions)
        + boss_tail
    )


def encode_map_point_pack_sync(pack: bytes) -> bytes:
    return b"\0" + struct.pack("<I", MAP_POINT_PACK_SYNC) + pack


def map_point_target_level(point: str | bytes) -> int | None:
    text = point.decode("utf-8", errors="strict") if type(point) is bytes else point
    if text in TOWN_MARKERS:
        return 2001
    canonical = BATTLE_MARKERS.get(text.lower())
    return None if canonical is None else canonical[1]


def encode_non_town_level_reply(
    level_id: int,
    label: bytes | str,
    battle_json: bytes = b"{}",
    *,
    result: int = 0,
) -> bytes:
    label_bytes = label.encode("utf-8") if type(label) is str else label
    battle = encode_battle_info(payload_utf8=battle_json, selector=1)
    return encode_non_town_result(
        result_raw=result,
        level_id_raw=int(level_id),
        label_utf8=label_bytes,
        battle_info_body=battle,
        selector=1,
    )


def encode_ruins_level_reply(
    label: bytes = b"PlayerStart_Northruin01", battle_json: bytes = b"{}"
) -> bytes:
    return encode_non_town_level_reply(1001, label, battle_json)


def encode_town_level_reply(position: bytes, marker: str | bytes | None = None) -> bytes:
    saved = encode_saved_town_result(level_id=2001, town_data_id=1, position=position)
    if marker is None:
        return saved
    point = marker.decode("utf-8") if type(marker) is bytes else str(marker)
    if map_point_target_level(point) != 2001:
        raise ValueError(f"Unsupported Colhen return marker: {point!r}")
    if (
        len(saved) != 49
        or saved[:13] != bytes.fromhex("003ce663a800000000d1070000")
        or saved[13:18] != bytes(5)
        or saved[18:27] != bytes.fromhex("00e12f3c5b01000000")
    ):
        raise ValueError("Unexpected saved Town reply shape")
    return saved[:13] + encode_engine_string(point) + saved[18:]


def build_entry_bytes(
    *,
    sid: int,
    level_id: int,
    base_fields: dict[str, bytes],
    goals: list[tuple[int, int, bool, int]] | tuple[tuple[int, int, bool, int], ...],
    stories: list[tuple[int, int, int]] | tuple[tuple[int, int, int], ...],
    contents_ids: list[int] | tuple[int, ...],
    campsite_names: list[str] | tuple[str, ...],
    ability_pack_bytes: bytes | None = None,
    quick_slots_bytes: bytes | None = None,
    complete_guides_bytes: bytes | None = None,
    playable_char_info_bytes: bytes | None = None,
    fellow_info_bytes: bytes | None = None,
    perk_pack_bytes: bytes | None = None,
    utility_stat_pack_bytes: bytes | None = None,
    stat_pack_bytes: bytes | None = None,
    weapon_crafting_pack_bytes: bytes | None = None,
    outfit_color_slot_pack_bytes: bytes | None = None,
    outfit_shop_info_pack_bytes: bytes | None = None,
    gesture_presets_bytes: bytes | None = None,
    body_shape_pack_bytes: bytes | None = None,
    battle_pass_pack_bytes: bytes | None = None,
    boss_retry_infos: list[tuple[int, str, int, int, int]] | tuple[tuple[int, str, int, int, int], ...] = (),
) -> bytes:
    fields = dict(base_fields)
    fields["GoalEventProgressPack"] = encode_story_goal_progress_pack(
        [
            encode_story_goal_progress(
                goal_id=g, count=c, is_done=bool(d), expire_date_raw=e
            )
            for g, c, d, e in goals
        ]
    )
    if len(stories) > MAX_ENTRIES:
        raise ValueError("Story list exceeds Entry limit")
    fields["StoryLinePack"] = (
        b"\0"
        + struct.pack("<IBI", STORY_PACK, 0, len(stories))
        + b"".join(
            encode_story_line(story_id=s, state=st, phase_id=p)
            for s, st, p in stories
        )
    )
    fields["ContentsUnlockPack"] = encode_contents_unlock_pack(list(contents_ids), selector=1)
    fields["MapPointPack"] = merge_map_point_pack(
        base_fields["MapPointPack"],
        list(campsite_names),
        selector=1,
        boss_retry_infos=boss_retry_infos,
    )
    overrides = {
        "AbilityPack": ability_pack_bytes,
        "QuickSlots": quick_slots_bytes,
        "CompleteGuides": complete_guides_bytes,
        "PlayableCharacterTypeInfo": playable_char_info_bytes,
        "FellowInfo": fellow_info_bytes,
        "PerkPack": perk_pack_bytes,
        "UtilityStatPack": utility_stat_pack_bytes,
        "StatPack": stat_pack_bytes,
        "WeaponCraftingPack": weapon_crafting_pack_bytes,
        "OutfitColorSlotPack": outfit_color_slot_pack_bytes,
        "OutfitShopInfoPack": outfit_shop_info_pack_bytes,
        "GesturePresets": gesture_presets_bytes,
        "CharacterBodyShapePack": body_shape_pack_bytes,
        "BattlePassPack": battle_pass_pack_bytes,
    }
    for key, val in overrides.items():
        if val is not None:
            fields[key] = val
    entry = encode_enter_result(sid=sid, latest_connected_level_id=level_id, fields=fields)
    validate_enter_result_identity(entry, sid=sid, level_id=level_id)
    return entry


def decode_ability_slot_open(body: bytes) -> int:
    return decode_u64_request(body, ABILITY_SLOT_OPEN)


def _read_character_ability_info(reader: Reader) -> tuple[int, list[tuple[int, int]]]:
    reader.typed(CHARACTER_ABILITY_INFO)
    char_type = reader.u32()
    if reader.take(1) != b"\x00":
        raise ValueError("Nonnull AbilityInfos list required")
    slot_count = reader.u32()
    if slot_count > MAX_ENTRIES:
        raise ValueError("AbilityInfos count exceeds limit")
    slots: list[tuple[int, int]] = []
    for _ in range(slot_count):
        reader.typed(ABILITY_INFO)
        slot_id = struct.unpack("<Q", reader.take(8))[0]
        if reader.u32() != 1:
            raise ValueError("Expected AbilityInfo CreateDate marker=1")
        create_date = struct.unpack("<Q", reader.take(8))[0]
        slots.append((slot_id, create_date))
    return char_type, slots


def encode_character_ability_info(
    character_type: int, slots: list[tuple[int, int]] | tuple[tuple[int, int], ...]
) -> bytes:
    if len(slots) > MAX_ENTRIES:
        raise ValueError("AbilityInfos count exceeds limit")
    out = bytearray(
        b"\0" + struct.pack("<IIBI", CHARACTER_ABILITY_INFO, _require_u32(character_type), 0, len(slots))
    )
    for slot_id, create_date in slots:
        out += b"\0" + struct.pack(
            "<IQIQ", ABILITY_INFO, _require_u64(int(slot_id)), 1, _require_u64(int(create_date))
        )
    return bytes(out)


def decode_ability_pack(raw: bytes) -> dict[int, list[tuple[int, int]]]:
    reader = Reader(raw)
    reader.typed(ABILITY_PACK)
    if reader.take(1) != b"\x00":
        raise ValueError("Nonnull CharacterAbilityInfos list required")
    char_count = reader.u32()
    if char_count > 32:
        raise ValueError("CharacterAbilityInfos count exceeds limit")
    by_char: dict[int, list[tuple[int, int]]] = {}
    for _ in range(char_count):
        char_type, slots = _read_character_ability_info(reader)
        by_char[char_type] = slots
    reader.finish()
    return by_char


def encode_ability_pack(
    by_char: dict[int, list[tuple[int, int]] | tuple[tuple[int, int], ...]]
) -> bytes:
    items = sorted(by_char.items())
    out = bytearray(b"\0" + struct.pack("<IBI", ABILITY_PACK, 0, len(items)))
    for char_type, slots in items:
        out += encode_character_ability_info(char_type, slots)
    return bytes(out)


def encode_ability_slot_open_result(
    *,
    result: int = 0,
    character_type: int | None,
    slots: list[tuple[int, int]] | tuple[tuple[int, int], ...] | None,
    changed_slot_id: int,
) -> bytes:
    info_bytes = (
        b"\x01"
        if character_type is None or slots is None
        else encode_character_ability_info(character_type, slots)
    )
    return (
        b"\0"
        + struct.pack("<II", ABILITY_SLOT_OPEN_RESULT, _require_u32(result))
        + info_bytes
        + struct.pack("<Q", _require_u64(changed_slot_id))
    )


def decode_ability_slot_open_result(
    body: bytes,
) -> tuple[int, tuple[int, list[tuple[int, int]]] | None, int]:
    reader = Reader(body)
    reader.typed(ABILITY_SLOT_OPEN_RESULT)
    result = reader.u32()
    marker = reader.take(1)
    if marker == b"\x01":
        info = None
    elif marker == b"\x00":
        reader.position -= 1
        info = _read_character_ability_info(reader)
    else:
        raise ValueError("Invalid CharacterAbilityInfo null marker")
    changed_slot_id = struct.unpack("<Q", reader.take(8))[0]
    reader.finish()
    return result, info, changed_slot_id


def encode_goal_notice_body(goals: list | tuple) -> bytes:
    return encode_story_goal_notification(
        [
            encode_story_goal_progress(
                goal_id=g, count=c, is_done=bool(d), expire_date_raw=e
            )
            for g, c, d, e in goals
        ]
    )


def encode_phase_notice_body(story_id: int, phase_id: int) -> bytes:
    return encode_story_phase_change(
        encode_story_line(story_id=story_id, state=1, phase_id=phase_id),
        selector=1,
    )


def encode_terminal_complete_body(
    story_id: int = 110102, phase_id: int = 110102090
) -> bytes:
    return encode_story_line_complete(
        story_id=int(story_id), state_raw=2, phase_id=int(phase_id), selector=1
    )


def encode_terminal_open_body(
    story_id: int = 110103, phase_id: int = 110103010
) -> bytes:
    return encode_story_line_open(
        [StoryLineFields(int(story_id), 1, int(phase_id))], selector=1
    )


def encode_contents_unlocked_body(content_ids: list[int]) -> bytes:
    return encode_contents_unlocked_notice(content_ids, selector=1)


def encode_skill_pack(skill_ids: list[int] | tuple[int, ...]) -> bytes:
    ids = [int(x) for x in skill_ids]
    if len(ids) > MAX_ENTRIES:
        raise ValueError("SkillPack count exceeds limit")
    return (
        b"\0"
        + struct.pack("<IBI", SKILL_PACK, 0, len(ids))
        + b"".join(struct.pack("<Q", _require_u64(x)) for x in ids)
    )


def encode_skill_sync(skill_ids: list[int] | tuple[int, ...]) -> bytes:
    return b"\0" + struct.pack("<I", SKILL_SYNC) + encode_skill_pack(skill_ids)


def decode_skill_sync(body: bytes) -> list[int]:
    reader = Reader(body)
    reader.typed(SKILL_SYNC)
    reader.typed(SKILL_PACK)
    if reader.take(1) != b"\x00":
        raise ValueError("Nonnull SkillIDs list required")
    count = reader.u32()
    if count > MAX_ENTRIES:
        raise ValueError("SkillPack count exceeds limit")
    out = [struct.unpack("<Q", reader.take(8))[0] for _ in range(count)]
    reader.finish()
    return out


def encode_battle_item_use_sync(
    entries: list[tuple[int, int]] | tuple[tuple[int, int], ...] = ()
) -> bytes:
    items = [(int(d), int(t)) for d, t in entries]
    if len(items) > MAX_ENTRIES:
        raise ValueError("BattleItemUseSync count exceeds limit")
    return (
        b"\0"
        + struct.pack("<IBI", BATTLE_ITEM_USE_SYNC, 0, len(items))
        + b"".join(
            struct.pack("<QIQ", _require_u64(d), 1, _require_u64(t))
            for d, t in items
        )
    )


def encode_quick_slots_map(slots: dict[int, int]) -> bytes:
    entries = sorted((int(k), int(v)) for k, v in slots.items() if int(v) > 0)
    if len(entries) > 16:
        raise ValueError("QuickSlots count exceeds limit")
    return (
        b"\0"
        + struct.pack("<i", len(entries))
        + b"".join(
            struct.pack("<iBIiQ", idx, 0, QUICK_SLOT_INFO, idx, _require_u64(did))
            for idx, did in entries
        )
    )


def decode_quick_slots_map(reader: Reader) -> dict[int, int]:
    marker = reader.take(1)
    if marker == b"\x01":
        return {}
    if marker != b"\x00":
        raise ValueError("Canonical QuickSlots map marker required")
    count = struct.unpack("<i", reader.take(4))[0]
    if not 0 <= count <= 16:
        raise ValueError("QuickSlots count outside limit")
    out: dict[int, int] = {}
    for _ in range(count):
        key = struct.unpack("<i", reader.take(4))[0]
        if key in out:
            raise ValueError("Duplicate quick slot")
        val_marker = reader.take(1)
        if val_marker == b"\x01":
            out[key] = 0
        elif val_marker == b"\x00":
            reader.position -= 1
            reader.typed(QUICK_SLOT_INFO)
            idx = struct.unpack("<i", reader.take(4))[0]
            did = reader.u64()
            if idx != key or did == 0:
                raise ValueError("Contradictory quick slot entry")
            out[key] = did
        else:
            raise ValueError("Canonical QuickSlotInfo marker required")
    return out


def decode_quick_slot_update(body: bytes) -> dict[int, int]:
    reader = Reader(body)
    reader.typed(QUICK_SLOT_UPDATE)
    slots = decode_quick_slots_map(reader)
    reader.finish()
    return slots


def encode_quick_slot_update_result(*, result: int = 0, slots: dict[int, int]) -> bytes:
    return (
        b"\0"
        + struct.pack("<II", QUICK_SLOT_UPDATE_RESULT, _require_u32(result))
        + encode_quick_slots_map(slots)
    )


def encode_complete_guides(guide_ids: list[int] | tuple[int, ...]) -> bytes:
    ids = [int(g) for g in guide_ids]
    if len(ids) > 1024:
        raise ValueError("CompleteGuides count exceeds limit")
    return (
        b"\0"
        + struct.pack("<i", len(ids))
        + b"".join(struct.pack("<Q", _require_u64(g)) for g in ids)
    )


def encode_playable_character_type_info(char_types: dict[int, bool]) -> bytes:
    items = sorted((int(ct), bool(unlocked)) for ct, unlocked in char_types.items())
    if len(items) > 32:
        raise ValueError("PlayableCharacterTypeInfo count exceeds limit")
    return (
        b"\0"
        + struct.pack("<IBi", PLAYABLE_CHARACTER_TYPE_INFO, 0, len(items))
        + b"".join(
            struct.pack("<IB", _require_u32(ct), int(unlocked))
            for ct, unlocked in items
        )
    )


def encode_fellow_info(companion_type: int | None) -> bytes:
    if not companion_type:
        return b"\x01"
    return b"\0" + struct.pack("<II", FELLOW_INFO, _require_u32(int(companion_type)))


def _require_i32(value: int) -> int:
    if type(value) is not int or not -0x80000000 <= value <= 0x7FFFFFFF:
        raise ValueError("Explicit int32 value required")
    return value


def _read_i32(reader: Reader) -> int:
    return struct.unpack("<i", reader.take(4))[0]


def _encode_nullable_str(value: str | None) -> bytes:
    return b"\x01" if value is None else encode_engine_string(value)


def _encode_arr(items: list[bytes], *, max_items: int = MAX_ENTRIES) -> bytes:
    if len(items) > max_items:
        raise ValueError("Array length exceeds local limit")
    return b"\0" + struct.pack("<i", len(items)) + b"".join(items)


def _encode_map(pairs: list[tuple[bytes, bytes]], *, max_items: int = MAX_ENTRIES) -> bytes:
    if len(pairs) > max_items:
        raise ValueError("Map length exceeds local limit")
    return b"\0" + struct.pack("<i", len(pairs)) + b"".join(k + v for k, v in pairs)


def _read_nullable_arr(reader: Reader, item_fn, *, max_items: int = MAX_ENTRIES) -> list:
    marker = reader.take(1)
    if marker == b"\x01":
        return []
    if marker != b"\x00":
        raise ValueError("Canonical array marker required")
    count = struct.unpack("<i", reader.take(4))[0]
    if not 0 <= count <= max_items:
        raise ValueError("Array count outside limit")
    return [item_fn(reader) for _ in range(count)]


def _read_nullable_map(reader: Reader, key_fn, val_fn, *, max_items: int = MAX_ENTRIES) -> dict:
    marker = reader.take(1)
    if marker == b"\x01":
        return {}
    if marker != b"\x00":
        raise ValueError("Canonical map marker required")
    count = struct.unpack("<i", reader.take(4))[0]
    if not 0 <= count <= max_items:
        raise ValueError("Map count outside limit")
    out = {}
    for _ in range(count):
        k = key_fn(reader)
        if k in out:
            raise ValueError("Duplicate wire map key")
        out[k] = val_fn(reader)
    return out


def _read_nullable_typed(reader: Reader, expected_tag: int, body_fn):
    marker = reader.take(1)
    if marker == b"\x01":
        return None
    if marker != b"\x00":
        raise ValueError("Canonical object marker required")
    reader.position -= 1
    reader.typed(expected_tag)
    return body_fn(reader)


def _read_u32_i32_map(reader: Reader) -> dict[int, int]:
    return _read_nullable_map(reader, lambda r: r.u32(), _read_i32)


def _encode_u32_i32_map(mapping: dict[int, int]) -> bytes:
    return _encode_map(
        [(struct.pack("<I", _require_u32(int(k))), struct.pack("<i", _require_i32(int(v)))) for k, v in sorted(mapping.items())]
    )


def _read_u32_str_map(reader: Reader) -> dict[int, str | None]:
    return _read_nullable_map(reader, lambda r: r.u32(), _read_nullable_string)


def _encode_u32_str_map(mapping: dict[int, str | None]) -> bytes:
    return _encode_map(
        [(struct.pack("<I", _require_u32(int(k))), _encode_nullable_str(v)) for k, v in sorted(mapping.items())]
    )


# ---- Perks / UtilityStats / Stats ----

def encode_perk_group_level(group_id: int, level: int) -> bytes:
    return b"\0" + struct.pack("<Iii", PERK_GROUP_LEVEL, _require_i32(int(group_id)), _require_i32(int(level)))


def encode_perk_info(
    character_type: int,
    ability_perks: list[tuple[int, int]] = (),
    cheat_perks: list[tuple[int, int]] = (),
    final_apply_perks: dict[int, int] | None = None,
) -> bytes:
    return (
        b"\0"
        + struct.pack("<II", PERK_INFO, _require_u32(int(character_type)))
        + _encode_arr([encode_perk_group_level(g, l) for g, l in ability_perks])
        + _encode_arr([encode_perk_group_level(g, l) for g, l in cheat_perks])
        + _encode_map(
            [
                (struct.pack("<i", _require_i32(int(g))), struct.pack("<i", _require_i32(int(l))))
                for g, l in sorted((final_apply_perks or {}).items())
            ]
        )
    )


def encode_perk_pack(by_char: dict[int, tuple[list[tuple[int, int]], dict[int, int]]]) -> bytes:
    pairs = [
        (
            struct.pack("<I", _require_u32(int(ct))),
            encode_perk_info(ct, ability_perks=ab, final_apply_perks=fin),
        )
        for ct, (ab, fin) in sorted(by_char.items())
    ]
    return b"\0" + struct.pack("<I", PERK_PACK) + _encode_map(pairs)


def encode_perk_sync(by_char: dict[int, tuple[list[tuple[int, int]], dict[int, int]]]) -> bytes:
    return b"\0" + struct.pack("<I", PERK_SYNC) + encode_perk_pack(by_char)


def _read_perk_pack(reader: Reader) -> dict[int, tuple[list[tuple[int, int]], dict[int, int]]]:
    reader.typed(PERK_PACK)

    def _read_perk_info(rr: Reader):
        _ = rr.u32()
        ab = _read_nullable_arr(
            rr, lambda rrr: _read_nullable_typed(rrr, PERK_GROUP_LEVEL, lambda r4: (_read_i32(r4), _read_i32(r4)))
        )
        _ = _read_nullable_arr(
            rr, lambda rrr: _read_nullable_typed(rrr, PERK_GROUP_LEVEL, lambda r4: (_read_i32(r4), _read_i32(r4)))
        )
        fin = _read_nullable_map(rr, _read_i32, _read_i32)
        return ([p for p in ab if p is not None], fin)

    raw_map = _read_nullable_map(
        reader, lambda r: r.u32(), lambda r: _read_nullable_typed(r, PERK_INFO, _read_perk_info)
    )
    return {k: v for k, v in raw_map.items() if v is not None}


def decode_perk_pack(raw: bytes) -> dict[int, tuple[list[tuple[int, int]], dict[int, int]]]:
    reader = Reader(raw)
    out = _read_perk_pack(reader)
    reader.finish()
    return out


def decode_perk_sync(body: bytes) -> dict[int, tuple[list[tuple[int, int]], dict[int, int]]]:
    reader = Reader(body)
    reader.typed(PERK_SYNC)
    marker = reader.take(1)
    if marker == b"\x01":
        reader.finish()
        return {}
    if marker != b"\x00":
        raise ValueError("Canonical PerkPack marker required")
    reader.position -= 1
    out = _read_perk_pack(reader)
    reader.finish()
    return out


def encode_utility_stat_pack(by_char: dict[int, list[tuple[int, int, int]]] | None = None) -> bytes:
    data = by_char if by_char is not None else {1: [], 2: [], 3: [], 4: []}
    pairs = []
    for ct, entries in sorted(data.items()):
        arr_items = [
            b"\0" + struct.pack("<IIQi", UTILITY_STAT_INFO, _require_u32(int(st)), _require_u64(int(tgt)), _require_i32(int(val)))
            for st, tgt, val in entries
        ]
        pairs.append((struct.pack("<I", _require_u32(int(ct))), _encode_arr(arr_items)))
    return b"\0" + struct.pack("<I", UTILITY_STAT_PACK) + _encode_map(pairs)


def encode_utility_stat_sync(by_char: dict[int, list[tuple[int, int, int]]] | None = None) -> bytes:
    return b"\0" + struct.pack("<I", UTILITY_STAT_SYNC) + encode_utility_stat_pack(by_char)


def encode_stat_info(
    character_type: int,
    base_stats: dict[int, int],
    add_stats: dict[int, int] | None = None,
    percent_stats: dict[int, int] | None = None,
) -> bytes:
    return (
        b"\0"
        + struct.pack("<II", STAT_INFO, _require_u32(int(character_type)))
        + _encode_u32_i32_map(base_stats)
        + _encode_u32_i32_map(add_stats or {})
        + _encode_u32_i32_map(percent_stats or {})
    )


def encode_stat_pack(by_char: dict[int, tuple[dict[int, int], dict[int, int], dict[int, int]]]) -> bytes:
    pairs = [
        (struct.pack("<I", _require_u32(int(ct))), encode_stat_info(ct, base, add, pct))
        for ct, (base, add, pct) in sorted(by_char.items())
    ]
    return b"\0" + struct.pack("<I", STAT_PACK) + _encode_map(pairs)


def encode_stat_sync(*, result: int = 0, stats_by_char: dict[int, tuple[dict[int, int], dict[int, int], dict[int, int]]]) -> bytes:
    return b"\0" + struct.pack("<II", STAT_SYNC, _require_u32(result)) + encode_stat_pack(stats_by_char)


def encode_stat_query_result(*, result: int = 0, stats_by_char: dict[int, tuple[dict[int, int], dict[int, int], dict[int, int]]]) -> bytes:
    return b"\0" + struct.pack("<II", STAT_QUERY_RESULT, _require_u32(result)) + encode_stat_pack(stats_by_char)


# ---- Weapon Crafting ----

def encode_weapon_crafting_info(
    *,
    has_red_dot: bool,
    crafted_item_db_ids: list[int] | tuple[int, ...],
    upgrade_level: int,
) -> bytes:
    ids = [struct.pack("<Q", _require_u64(int(i))) for i in crafted_item_db_ids]
    lvl = int(upgrade_level)
    if not 0 <= lvl <= 255:
        raise ValueError("UpgradeLevel must fit u8")
    return (
        b"\0"
        + struct.pack("<IB", WEAPON_CRAFTING_INFO, int(bool(has_red_dot)))
        + _encode_arr(ids)
        + struct.pack("<B", lvl)
    )


def encode_weapon_crafting_pack(levels_by_char: dict[int, int]) -> bytes:
    return b"\0" + struct.pack("<I", WEAPON_CRAFTING_PACK) + _encode_u32_i32_map(levels_by_char)


def encode_weapon_crafting_query_result(
    *,
    result: int = 0,
    unlocked_info: dict[int, tuple[bool, list[int], int]],
) -> bytes:
    pairs = [
        (
            struct.pack("<Q", _require_u64(int(did))),
            encode_weapon_crafting_info(has_red_dot=red, crafted_item_db_ids=dbids, upgrade_level=lvl),
        )
        for did, (red, dbids, lvl) in sorted(unlocked_info.items())
    ]
    return b"\0" + struct.pack("<II", WEAPON_CRAFTING_QUERY_RESULT, _require_u32(result)) + _encode_map(pairs)


def decode_weapon_crafting_craft(body: bytes) -> int:
    return decode_u64_request(body, WEAPON_CRAFTING_CRAFT)


def encode_weapon_crafting_craft_result(
    *,
    result: int = 0,
    crafting_data_id: int,
    info: tuple[bool, list[int], int] | None,
    total_crafting_level: int,
) -> bytes:
    info_bytes = (
        b"\x01"
        if info is None
        else encode_weapon_crafting_info(has_red_dot=info[0], crafted_item_db_ids=info[1], upgrade_level=info[2])
    )
    return (
        b"\0"
        + struct.pack("<IIQ", WEAPON_CRAFTING_CRAFT_RESULT, _require_u32(result), _require_u64(int(crafting_data_id)))
        + info_bytes
        + struct.pack("<i", _require_i32(int(total_crafting_level)))
    )


def decode_weapon_crafting_upgrade(body: bytes) -> tuple[int, int]:
    reader = Reader(body)
    reader.typed(WEAPON_CRAFTING_UPGRADE)
    did = reader.u64()
    target_lvl = reader.take(1)[0]
    reader.finish()
    return did, target_lvl


def encode_weapon_crafting_upgrade_result(
    *,
    result: int = 0,
    crafting_data_id: int,
    target_upgrade_level: int,
    total_crafting_level: int,
) -> bytes:
    if not 0 <= int(target_upgrade_level) <= 255:
        raise ValueError("TargetUpgradeLevel must fit u8")
    return (
        b"\0"
        + struct.pack(
            "<IIQBi",
            WEAPON_CRAFTING_UPGRADE_RESULT,
            _require_u32(result),
            _require_u64(int(crafting_data_id)),
            int(target_upgrade_level),
            _require_i32(int(total_crafting_level)),
        )
    )


def decode_weapon_crafting_red_dot_off(body: bytes) -> list[int]:
    reader = Reader(body)
    reader.typed(WEAPON_CRAFTING_RED_DOT_OFF)
    ids = _read_nullable_arr(reader, lambda r: r.u64())
    reader.finish()
    return ids


def encode_weapon_crafting_red_dot_off_result(
    *,
    result: int = 0,
    succeed_ids: list[int],
    failed_ids: list[int] = (),
) -> bytes:
    return (
        b"\0"
        + struct.pack("<II", WEAPON_CRAFTING_RED_DOT_OFF_RESULT, _require_u32(result))
        + _encode_arr([struct.pack("<Q", _require_u64(int(i))) for i in succeed_ids])
        + _encode_arr([struct.pack("<Q", _require_u64(int(i))) for i in failed_ids])
    )


# ---- Outfit / Dye / Shop ----

def encode_outfit_color_slot_info(color_slot_id: int, hex_colors: dict[int, str | None]) -> bytes:
    return (
        b"\0"
        + struct.pack("<II", OUTFIT_COLOR_SLOT_INFO, _require_u32(int(color_slot_id)))
        + _encode_u32_str_map(hex_colors)
    )


def encode_outfit_color_slot_pack(by_item: dict[int, list[tuple[int, dict[int, str | None]]]]) -> bytes:
    pairs = []
    for item_id, slots in sorted(by_item.items()):
        pairs.append(
            (
                struct.pack("<Q", _require_u64(int(item_id))),
                _encode_arr([encode_outfit_color_slot_info(sid, colors) for sid, colors in slots]),
            )
        )
    return b"\0" + struct.pack("<I", OUTFIT_COLOR_SLOT_PACK) + _encode_map(pairs, max_items=1024)


def decode_outfit_color_slot_pack(raw: bytes) -> dict[int, list[tuple[int, dict[int, str | None]]]]:
    if raw == b"\x01":
        return {}
    reader = Reader(raw)
    reader.typed(OUTFIT_COLOR_SLOT_PACK)
    out = _read_nullable_map(
        reader,
        lambda r: r.u64(),
        lambda r: [
            slot
            for slot in _read_nullable_arr(
                r,
                lambda rr: _read_nullable_typed(
                    rr, OUTFIT_COLOR_SLOT_INFO, lambda rrr: (rrr.u32(), _read_u32_str_map(rrr))
                ),
            )
            if slot is not None
        ],
        max_items=1024,
    )
    reader.finish()
    return out


def encode_outfit_color_slot_add_sync(by_item: dict[int, list[tuple[int, dict[int, str | None]]]]) -> bytes:
    return b"\0" + struct.pack("<I", OUTFIT_COLOR_SLOT_ADD_SYNC) + encode_outfit_color_slot_pack(by_item)


def encode_outfit_shop_info_pack(buy_counts: dict[int, int] | None = None) -> bytes:
    pairs = [
        (
            struct.pack("<Q", _require_u64(int(did))),
            b"\0" + struct.pack("<IQi", OUTFIT_SHOP_INFO, _require_u64(int(did)), _require_i32(int(cnt))),
        )
        for did, cnt in sorted((buy_counts or {}).items())
    ]
    return b"\0" + struct.pack("<I", OUTFIT_SHOP_INFO_PACK) + _encode_map(pairs)


def decode_outfit_update(body: bytes) -> tuple[dict[int, tuple[int, int] | None], list[int]]:
    reader = Reader(body)
    reader.typed(OUTFIT_UPDATE)
    wear_infos = _read_nullable_map(
        reader,
        lambda r: r.u32(),
        lambda r: _read_nullable_typed(r, OUTFIT_WEAR_INFO, lambda rr: (rr.u32(), rr.u64())),
    )
    take_off_slots = _read_nullable_arr(reader, lambda r: r.u32())
    reader.finish()
    return wear_infos, take_off_slots


def encode_outfit_update_result(result: int = 0) -> bytes:
    return b"\0" + struct.pack("<II", OUTFIT_UPDATE_RESULT, _require_u32(result))


def decode_outfit_option_update(body: bytes) -> tuple[int, int, dict[int, int]]:
    reader = Reader(body)
    reader.typed(OUTFIT_OPTION_UPDATE)
    slot = reader.u32()
    color_slot_id = reader.u32()
    accessory_states = _read_u32_i32_map(reader)
    reader.finish()
    return slot, color_slot_id, accessory_states


def encode_outfit_option_update_result(result: int = 0) -> bytes:
    return b"\0" + struct.pack("<II", OUTFIT_OPTION_UPDATE_RESULT, _require_u32(result))


def decode_outfit_dye(body: bytes) -> dict[int, tuple[int, dict[int, str | None]] | None]:
    reader = Reader(body)
    reader.typed(OUTFIT_DYE)
    dye_infos = _read_nullable_map(
        reader,
        lambda r: r.u64(),
        lambda r: _read_nullable_typed(r, OUTFIT_DYE_INFO, lambda rr: (rr.u32(), _read_u32_str_map(rr))),
    )
    reader.finish()
    return dye_infos


def encode_outfit_dye_result(
    *,
    result: int = 0,
    modified_slots: dict[int, tuple[int, dict[int, str | None]]],
) -> bytes:
    pairs = [
        (
            struct.pack("<Q", _require_u64(int(item_id))),
            encode_outfit_color_slot_info(csid, colors),
        )
        for item_id, (csid, colors) in sorted(modified_slots.items())
    ]
    return b"\0" + struct.pack("<II", OUTFIT_DYE_RESULT, _require_u32(result)) + _encode_map(pairs)


def decode_outfit_color_slot_buy(body: bytes) -> tuple[int, dict[int, str | None]]:
    reader = Reader(body)
    reader.typed(OUTFIT_COLOR_SLOT_BUY)
    item_data_id = reader.u64()
    hex_colors = _read_u32_str_map(reader)
    reader.finish()
    return item_data_id, hex_colors


def encode_outfit_color_slot_buy_result(result: int = 0) -> bytes:
    return b"\0" + struct.pack("<II", OUTFIT_COLOR_SLOT_BUY_RESULT, _require_u32(result))


def decode_outfit_shop_buy(body: bytes) -> int:
    return decode_u64_request(body, OUTFIT_SHOP_BUY)


def encode_outfit_shop_buy_result(*, result: int = 0, data_id: int) -> bytes:
    return b"\0" + struct.pack("<IIQ", OUTFIT_SHOP_BUY_RESULT, _require_u32(result), _require_u64(int(data_id)))


# ---- Gesture Presets & Body Shapes ----

def encode_gesture_preset_info(preset_id: int, name: str | None, slots: list[int] | tuple[int, ...]) -> bytes:
    return (
        b"\0"
        + struct.pack("<IQ", GESTURE_PRESET_INFO, _require_u64(int(preset_id)))
        + _encode_nullable_str(name)
        + _encode_arr([struct.pack("<Q", _require_u64(int(s))) for s in slots])
    )


def encode_gesture_presets_array(presets: list[tuple[int, str | None, list[int]]]) -> bytes:
    return _encode_arr([encode_gesture_preset_info(pid, name, slots) for pid, name, slots in presets])


def decode_gesture_preset_update(body: bytes) -> list[tuple[int, str | None, list[int]] | None]:
    reader = Reader(body)
    reader.typed(GESTURE_PRESET_UPDATE)
    changed = _read_nullable_arr(
        reader,
        lambda r: _read_nullable_typed(
            r,
            GESTURE_PRESET_INFO,
            lambda rr: (
                rr.u64(),
                _read_nullable_string(rr),
                _read_nullable_arr(rr, lambda rrr: rrr.u64()),
            ),
        ),
    )
    reader.finish()
    return changed


def encode_gesture_preset_update_result(
    *,
    result: int = 0,
    presets: list[tuple[int, str | None, list[int]]],
) -> bytes:
    return (
        b"\0"
        + struct.pack("<II", GESTURE_PRESET_UPDATE_RESULT, _require_u32(result))
        + encode_gesture_presets_array(presets)
    )


def encode_character_body_shape(
    *,
    shape_id: int,
    style_type: int,
    limited_character_type: int,
    tag: str | None,
    skin_color_data_id: int,
    options: dict[int, int],
) -> bytes:
    return (
        b"\0"
        + struct.pack(
            "<IQII",
            CHARACTER_BODY_SHAPE,
            _require_u64(int(shape_id)),
            _require_u32(int(style_type)),
            _require_u32(int(limited_character_type)),
        )
        + _encode_nullable_str(tag)
        + struct.pack("<Q", _require_u64(int(skin_color_data_id)))
        + _encode_u32_i32_map(options)
    )


def decode_character_body_shape_pack(
    raw: bytes,
) -> tuple[dict[int, tuple[int, int, str | None, int, dict[int, int]]], dict[int, int]]:
    if raw == b"\x01":
        return {}, {}
    reader = Reader(raw)
    reader.typed(CHARACTER_BODY_SHAPE_PACK)
    raw_shapes = _read_nullable_map(
        reader,
        lambda r: r.u64(),
        lambda r: _read_nullable_typed(
            r,
            CHARACTER_BODY_SHAPE,
            lambda rr: (
                rr.u64(),
                rr.u32(),
                rr.u32(),
                _read_nullable_string(rr),
                rr.u64(),
                _read_u32_i32_map(rr),
            ),
        ),
    )
    usages = _read_nullable_map(reader, lambda r: r.u32(), lambda r: r.u64())
    reader.finish()
    if any(v is None or sid != v[0] for sid, v in raw_shapes.items()):
        raise ValueError("Invalid body shape or mismatched map key")
    shapes = {
        sid: (v[1], v[2], v[3], v[4], v[5])
        for sid, v in raw_shapes.items()
    }
    return shapes, usages


def encode_character_body_shape_pack(
    *,
    shapes: dict[int, tuple[int, int, str | None, int, dict[int, int]]],
    usages: dict[int, int],
) -> bytes:
    shape_pairs = [
        (
            struct.pack("<Q", _require_u64(int(sid))),
            encode_character_body_shape(
                shape_id=sid,
                style_type=st,
                limited_character_type=lct,
                tag=tag,
                skin_color_data_id=skin,
                options=opts,
            ),
        )
        for sid, (st, lct, tag, skin, opts) in sorted(shapes.items())
    ]
    usage_pairs = [
        (struct.pack("<I", _require_u32(int(style_type))), struct.pack("<Q", _require_u64(int(sid))))
        for style_type, sid in sorted(usages.items())
    ]
    return b"\0" + struct.pack("<I", CHARACTER_BODY_SHAPE_PACK) + _encode_map(shape_pairs) + _encode_map(usage_pairs)


def decode_character_body_shape_change(body: bytes) -> int:
    return decode_u64_request(body, CHARACTER_BODY_SHAPE_CHANGE)


def encode_character_body_shape_change_result(*, result: int = 0, body_shape_id: int) -> bytes:
    return (
        b"\0"
        + struct.pack("<IIQ", CHARACTER_BODY_SHAPE_CHANGE_RESULT, _require_u32(result), _require_u64(int(body_shape_id)))
    )


def decode_character_body_shape_slot_add(body: bytes) -> list[tuple[str | None, int, dict[int, int]] | None]:
    reader = Reader(body)
    reader.typed(CHARACTER_BODY_SHAPE_SLOT_ADD)
    items = _read_nullable_arr(
        reader,
        lambda r: _read_nullable_typed(
            r,
            CHARACTER_BODY_SHAPE_ADD_INFO,
            lambda rr: (_read_nullable_string(rr), rr.u64(), _read_u32_i32_map(rr)),
        ),
    )
    reader.finish()
    return items


def encode_character_body_shape_slot_add_result(
    *,
    result: int = 0,
    shapes: list[tuple[int, int, int, str | None, int, dict[int, int]]],
) -> bytes:
    arr = _encode_arr(
        [
            encode_character_body_shape(
                shape_id=sid,
                style_type=st,
                limited_character_type=lct,
                tag=tag,
                skin_color_data_id=skin,
                options=opts,
            )
            for sid, st, lct, tag, skin, opts in shapes
        ]
    )
    return b"\0" + struct.pack("<II", CHARACTER_BODY_SHAPE_SLOT_ADD_RESULT, _require_u32(result)) + arr


def decode_character_body_shape_slot_update(
    body: bytes,
) -> dict[int, tuple[int, str | None, int, dict[int, int]] | None]:
    reader = Reader(body)
    reader.typed(CHARACTER_BODY_SHAPE_SLOT_UPDATE)
    items = _read_nullable_map(
        reader,
        lambda r: r.u64(),
        lambda r: _read_nullable_typed(
            r,
            CHARACTER_BODY_SHAPE_UPDATE_INFO,
            lambda rr: (rr.u64(), _read_nullable_string(rr), rr.u64(), _read_u32_i32_map(rr)),
        ),
    )
    reader.finish()
    return items


def encode_character_body_shape_slot_update_result(
    *,
    result: int = 0,
    shapes: list[tuple[int, int, int, str | None, int, dict[int, int]]],
) -> bytes:
    arr = _encode_arr(
        [
            encode_character_body_shape(
                shape_id=sid,
                style_type=st,
                limited_character_type=lct,
                tag=tag,
                skin_color_data_id=skin,
                options=opts,
            )
            for sid, st, lct, tag, skin, opts in shapes
        ]
    )
    return b"\0" + struct.pack("<II", CHARACTER_BODY_SHAPE_SLOT_UPDATE_RESULT, _require_u32(result)) + arr


# ---- Inscription ----

def encode_inscription_info(ins_id: int, enhance: int, equip_slot: int) -> bytes:
    return b"\0" + struct.pack(
        "<IQII",
        INSCRIPTION_INFO,
        _require_u64(int(ins_id)),
        _require_u32(int(enhance)),
        _require_u32(int(equip_slot)),
    )


def encode_inscription_query_result(
    *,
    result: int = 0,
    inscriptions: dict[int, tuple[int, int, int]],
) -> bytes:
    pairs = [
        (
            struct.pack("<I", _require_u32(int(key))),
            encode_inscription_info(ins_id, enhance, equip_slot),
        )
        for key, (ins_id, enhance, equip_slot) in sorted(inscriptions.items())
    ]
    return b"\0" + struct.pack("<II", INSCRIPTION_QUERY_RESULT, _require_u32(result)) + _encode_map(pairs)


def encode_inscription_enhance_result(
    *,
    result: int = 0,
    ins_id: int,
    inscription: tuple[int, int, int] | None = None,
    stat_pack_bytes: bytes | None = None,
) -> bytes:
    ins_bytes = (
        b"\x01"
        if inscription is None
        else encode_inscription_info(inscription[0], inscription[1], inscription[2])
    )
    stat_bytes = b"\x01" if stat_pack_bytes is None else stat_pack_bytes
    return (
        b"\0"
        + struct.pack("<IIQ", INSCRIPTION_ENHANCE_RESULT, _require_u32(result), _require_u64(int(ins_id)))
        + ins_bytes
        + stat_bytes
    )


# ---- BattlePass ----

def encode_battle_pass_mission_info(mission_id: int, count: int) -> bytes:
    return b"\0" + struct.pack(
        "<IQQ",
        BATTLE_PASS_MISSION_INFO,
        _require_u64(int(mission_id)),
        _require_u64(int(count)),
    )


def encode_battle_pass_reward_info(
    reward_id: int,
    rewards: dict[int, dict[int, int]] | None = None,
) -> bytes:
    rew_bytes = b"\x01" if not rewards else encode_reward_item_notice_pack(rewards)
    return b"\0" + struct.pack("<IQ", BATTLE_PASS_REWARD_INFO, _require_u64(int(reward_id))) + rew_bytes


def encode_battle_pass_pack(
    *,
    season_id: int = 1,
    missions: list[tuple[int, int]] | tuple[tuple[int, int], ...] = (),
    received_rewards: list[tuple[int, dict[int, dict[int, int]] | None]] | tuple = (),
) -> bytes:
    return (
        b"\0"
        + struct.pack("<IQ", BATTLE_PASS_PACK, _require_u64(int(season_id)))
        + _encode_arr([encode_battle_pass_mission_info(mid, cnt) for mid, cnt in missions])
        + _encode_arr([encode_battle_pass_reward_info(rid, rwd) for rid, rwd in received_rewards])
    )


def encode_battle_pass_season_info_query_result(
    *,
    result: int = 0,
    season_id: int = 1,
    missions: list[tuple[int, int]] | tuple[tuple[int, int], ...] = (),
    received_rewards: list[tuple[int, dict[int, dict[int, int]] | None]] | tuple = (),
) -> bytes:
    return (
        b"\0"
        + struct.pack("<II", BATTLE_PASS_SEASON_INFO_QUERY_RESULT, _require_u32(result))
        + encode_battle_pass_pack(
            season_id=season_id, missions=missions, received_rewards=received_rewards
        )
    )


def encode_battle_pass_receive_reward_result(
    *,
    result: int = 0,
    reward_id: int,
    rewards: dict[int, dict[int, int]] | None = None,
) -> bytes:
    return (
        b"\0"
        + struct.pack("<II", BATTLE_PASS_RECEIVE_REWARD_RESULT, _require_u32(result))
        + encode_battle_pass_reward_info(reward_id, rewards)
    )


def encode_battle_pass_receive_all_rewards_result(
    *,
    result: int = 0,
    season_id: int,
    received_rewards: list[tuple[int, dict[int, dict[int, int]] | None]] | tuple = (),
) -> bytes:
    return (
        b"\0"
        + struct.pack("<IIQ", BATTLE_PASS_RECEIVE_ALL_REWARDS_RESULT, _require_u32(result), _require_u64(int(season_id)))
        + _encode_arr([encode_battle_pass_reward_info(rid, rwd) for rid, rwd in received_rewards])
    )


# ---- MissionMatching / MatchMMO / NGS / MonsterKilled ----

def decode_mission_matching_start(body: bytes) -> tuple[bool, int]:
    reader = Reader(body)
    reader.typed(MISSION_MATCHING_START)
    flag = reader.take(1)[0]
    if flag not in (0, 1):
        raise ValueError("Canonical boolean IsSinglePlay required")
    mission_id = reader.u32()
    reader.finish()
    return bool(flag), mission_id


def encode_mission_matching_sync(*, state: int, party_id: str | None = "") -> bytes:
    return (
        b"\0"
        + struct.pack("<Ii", MISSION_MATCHING_SYNC, _require_i32(int(state)))
        + _encode_nullable_str(party_id)
    )


def encode_mission_game_start(
    *,
    result: int = 0,
    is_single_play: bool = True,
    ip: str | None = "",
    port: int = 0,
    mission_id: int,
) -> bytes:
    return (
        b"\0"
        + struct.pack("<IIB", MISSION_GAME_START, _require_u32(result), int(bool(is_single_play)))
        + _encode_nullable_str(ip)
        + struct.pack("<II", _require_u32(int(port)), _require_u32(int(mission_id)))
    )


def encode_match_mmo_result(
    *,
    result: int = 1,
    town_data_id: int = 1,
    connection_string: str | None = "",
    reservation_key: str | None = "",
    channel_index: int = 0,
    channel_unique_id: str | None = "",
) -> bytes:
    return (
        b"\0"
        + struct.pack("<II", MATCH_MMO_RESULT, _require_u32(result))
        + _encode_nullable_str(connection_string)
        + _encode_nullable_str(reservation_key)
        + struct.pack("<II", _require_u32(int(town_data_id)), _require_u32(int(channel_index)))
        + _encode_nullable_str(channel_unique_id)
    )


def decode_ngs_to_server_message(body: bytes) -> bytes | None:
    reader = Reader(body)
    reader.typed(NGS_TO_SERVER_MESSAGE)
    marker = reader.take(1)
    if marker == b"\x01":
        reader.finish()
        return None
    if marker != b"\x00":
        raise ValueError("Canonical byte_array marker required")
    count = reader.u32()
    if count > CAP:
        raise ValueError("NGS payload exceeds local cap")
    raw = reader.take(count)
    reader.finish()
    return raw


def encode_monster_killed_result(
    *,
    result: int = 0,
    rewards: dict[int, dict[int, int]] | None = None,
) -> bytes:
    rew_bytes = b"\x01" if not rewards else encode_reward_item_notice_pack(rewards)
    return b"\0" + struct.pack("<II", MONSTER_KILLED_RESULT, _require_u32(result)) + rew_bytes
