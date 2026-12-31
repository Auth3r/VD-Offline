"""Pure typed GoalEventUpdate decoder."""
import math
import struct

WORLD_OBJECT = 0x37DDF916
GOAL_UPDATE = 0x583B97C4
COMPLETE_GUIDE = 0x66426C42
ENTER_CAMPSITE = 0xF1EBDB55
ATTACK_BOSS = 0x3C962E6B
AVOID_MONSTER_ATTACK = 0xFB5F04D3
COMPLETE_GUIDE_BASE = 12
INTERACT_OBJECT_BASE = 11
VERSION_HASHES = {1: WORLD_OBJECT, 2: WORLD_OBJECT, 3: WORLD_OBJECT}

MAX_BODY_BYTES = 65536
MAX_STRING_BYTES = 4096
MAX_GROUPS = 64
MAX_EVENTS_PER_GROUP = 128
MAX_TOTAL_EVENTS = 256


class UnsupportedSchema(ValueError):
    """Whole frame contains an unknown nested GoalEvent schema."""


def _selector(selector: int) -> int:
    if type(selector) is not int or selector not in VERSION_HASHES:
        raise ValueError("Exact registered selector 1/2/3 required")
    return VERSION_HASHES[selector]


class _Reader:
    def __init__(self, body: bytes):
        if type(body) is not bytes or len(body) > MAX_BODY_BYTES:
            raise ValueError("Bounded immutable body required")
        self.body, self.pos = body, 0

    def take(self, count: int) -> bytes:
        if count < 0 or self.pos + count > len(self.body):
            raise ValueError("Truncated field")
        value = self.body[self.pos:self.pos + count]
        self.pos += count
        return value

    def u32(self) -> int:
        return struct.unpack("<I", self.take(4))[0]

    def u64(self) -> int:
        return struct.unpack("<Q", self.take(8))[0]

    def f32(self) -> float:
        value = struct.unpack("<f", self.take(4))[0]
        if not math.isfinite(value):
            raise ValueError("Non-finite event value")
        return value

    def count(self, maximum: int) -> int:
        value = struct.unpack("<i", self.take(4))[0]
        if not 0 <= value <= maximum:
            raise ValueError("Count outside local support bounds")
        return value

    def marker(self) -> None:
        if self.take(1) != b"\0":
            raise ValueError("Nonnull canonical marker 0x00 required")

    def typed(self, tag: int) -> None:
        self.marker()
        if self.u32() != tag:
            raise UnsupportedSchema("Unknown versioned hash")

    def text(self) -> str:
        self.marker()
        payload = self.take(self.count(MAX_STRING_BYTES))
        try:
            return payload.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise ValueError("Invalid UTF8") from None

    def boolean(self) -> bool:
        byte = self.take(1)[0]
        if byte not in (0, 1):
            raise ValueError("Canonical boolean 00/01 required")
        return bool(byte)

    def finish(self) -> None:
        if self.pos != len(self.body):
            raise ValueError("Trailing body bytes")


def _known_event(reader: _Reader, *, selector: int) -> dict:
    reader.marker()
    tag, base = reader.u32(), reader.u32()
    event = {"typed_hash": hex(tag), "base_type": base}
    if tag == WORLD_OBJECT and base in (7, 8, 11):
        event.update(
            kind={7: "EnterTrigger", 8: "LeaveTrigger", 11: "InteractObject"}[base],
            world_object_id=reader.text(),
        )
    elif tag == 0x003EBF40 and base == 1:
        event.update(
            kind="EnemyKill",
            monster_id=reader.u64(),
            perfect_kill=reader.boolean(),
            kill_action_name=reader.text(),
        )
    elif tag == 0xBD001837 and base == 6:
        event.update(kind="EnterLevel", level_id=reader.u64())
    elif tag == 0x905C0365 and base == 14:
        event.update(kind="EndLevelSequence", sequence_name=reader.text())
    elif tag == 0x8C3BDF96 and base == 10:
        event.update(kind="ApproachNPC", npc_id=reader.u64())
    elif tag == COMPLETE_GUIDE and base == COMPLETE_GUIDE_BASE:
        if selector != 1:
            raise UnsupportedSchema("CompleteGuide supports selector 1 only")
        guide_id = reader.u64()
        if not 0 < guide_id < 1 << 63:
            raise UnsupportedSchema("Guide ID cannot be stored")
        event.update(kind="CompleteGuide", guide_id=guide_id)
    elif tag == 0xC76DCBD7 and base == 13:
        event.update(kind="EndDialogue", dialogue_id=reader.u64())
    elif tag == ENTER_CAMPSITE and base == 9:
        event.update(kind="EnterCampsite", campsite_data_id=reader.text())
    elif tag == ATTACK_BOSS and base == 3:
        event.update(kind="AttackBoss", monster_id=reader.u64(), hp_percent=reader.f32())
    elif tag == AVOID_MONSTER_ATTACK and base == 5:
        event.update(kind="AvoidMonsterAttack", monster_id=reader.u64(), action_name=reader.text())
    else:
        raise UnsupportedSchema("Unknown nested schema or Base mismatch")
    return event


def decode_known_goal_events(body: bytes, *, selector: int = 1) -> list[dict]:
    """Parse all supported GoalUpdate events or raise on unknown/malformed frames."""
    _selector(selector)
    reader = _Reader(body)
    reader.typed(GOAL_UPDATE)
    reader.marker()
    group_count = reader.count(MAX_GROUPS)
    keys, events = set(), []
    for group_ordinal in range(group_count):
        raw_key = reader.u64()
        if raw_key in keys:
            raise ValueError("Duplicate map group key")
        keys.add(raw_key)
        reader.marker()
        count = reader.count(MAX_EVENTS_PER_GROUP)
        if len(events) + count > MAX_TOTAL_EVENTS:
            raise ValueError("Total event support bound exceeded")
        for event_ordinal in range(count):
            event = _known_event(reader, selector=selector)
            event.update(
                raw_group_key=raw_key,
                group_ordinal=group_ordinal,
                event_ordinal=event_ordinal,
            )
            events.append(event)
    reader.finish()
    return events
