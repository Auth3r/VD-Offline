"""Reviewed Enter wire building blocks; no automatic fabricated world snapshot.

Field order: modules/01-login/entry-20261123-contract.json. Body mappings:
modules/06-save/bodyshape-pack-20261123-contract.json. Every snapshot member
must be supplied explicitly. Structural encoding alone is not native acceptance.
"""
import struct

from toz_character_codec import Reader, BODY_SHAPE

ENTER = 0xB29C8FA8
ENTER_RESULT = 0xC8BEE91E
BODY_SHAPE_PACK = 0x92600017
EMPTY_CONTAINER = bytes(5)
FIELDS = (
    'GoalEventProgressPack', 'StoryLinePack', 'NPCGreetingPack', 'QuickSlots',
    'OutfitColorSlotPack', 'CompleteGuides', 'PlayableCharacterTypeInfo',
    'FellowInfo', 'GesturePresets', 'AchievementPack', 'ContentsUnlockPack',
    'AffinityPack', 'RedDotPack', 'CharacterBodyShapePack', 'OutfitShopInfoPack',
    'BattlePassPack', 'WeaponCraftingPack', 'MapPointPack', 'PerkPack',
    'StatPack', 'AbilityPack', 'UtilityStatPack',
)
INLINE = frozenset(('QuickSlots', 'CompleteGuides', 'GesturePresets'))
REQUIRED = frozenset(('GoalEventProgressPack', 'StoryLinePack',
                      'CharacterBodyShapePack', 'AbilityPack', 'AchievementPack',
                      'ContentsUnlockPack', 'BattlePassPack', 'MapPointPack',
                      'UtilityStatPack'))


def parse_enter(body):
    reader = Reader(body)
    reader.typed(ENTER)
    sid, input_device = reader.u64(), reader.u32()
    reader.finish()
    return {'sid': sid, 'input_device': input_device}


def validate_enter_result_identity(response, *, sid, level_id):
    """Validate only the successful response envelope, not unparsed components."""
    if type(sid) is not int or not 0 < sid <= 0xffffffffffffffff:
        raise ValueError('Owned positive SID required for Enter replay')
    if type(level_id) is not int or not 0 <= level_id <= 0xffffffffffffffff:
        raise ValueError('Saved explicit level ID required for Enter replay')
    expected = b'\0' + struct.pack('<IIQQ', ENTER_RESULT, 0, sid, level_id)
    if not isinstance(response, bytes) or len(response) < 25 or response[:25] != expected:
        raise ValueError('Saved Enter response type/result/owner/level differs')


def body_shape_pack(character_type, shape):
    if type(character_type) is not int or not 0 <= character_type <= 0xFFFFFFFF:
        raise ValueError('Explicit original CharacterType bits required')
    reader = Reader(shape)
    reader.typed(BODY_SHAPE)
    shape_id = reader.u64()
    reader.u32()
    reader.u32()
    reader.text()
    reader.u64()
    if reader.take(1) != b'\x00':
        raise ValueError('Expected original BodyShape options map')
    count = reader.u32()
    if count > 1024:
        raise ValueError('BodyShape option count outside inspected bounds')
    keys = set()
    for _ in range(count):
        key, _ = reader.u32(), reader.u32()
        if key in keys:
            raise ValueError('Duplicate original BodyShape option')
        keys.add(key)
    reader.finish()
    one = b'\x00' + struct.pack('<I', 1)
    return (b'\x00' + struct.pack('<I', BODY_SHAPE_PACK) + one
            + struct.pack('<Q', shape_id) + shape + one
            + struct.pack('<IQ', character_type, shape_id))


def fresh_local_fields(*, character_type, shape, local_season_id):
    """Explicit empty LOCAL first-entry candidate, never restore over saved state.

    This does not grant unlocks/rewards or provide complete gameplay stats.
    Color pack lacks outfit-specific keys; later outfit UI remains a test risk.
    Fellow scalar meaning is unknown, so no arbitrary companion is assigned.
    """
    if type(local_season_id) is not int or not 0 <= local_season_id <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError('Explicit local season scalar required, not an official season claim')
    single_container = {
        'GoalEventProgressPack': 0x910629FE, 'StoryLinePack': 0x1923F8E7,
        'NPCGreetingPack': 0x1BD2558F, 'OutfitColorSlotPack': 0x14F73C8B,
        'PlayableCharacterTypeInfo': 0xC347E3D1, 'AchievementPack': 0xA2B9D24E,
        'ContentsUnlockPack': 0x71F96F48, 'AffinityPack': 0xB85242B7,
        'RedDotPack': 0xF737EF55, 'WeaponCraftingPack': 0xA8FB1069,
        'PerkPack': 0xE6C291E5, 'AbilityPack': 0x5AE5E587,
        'UtilityStatPack': 0x5715296A,
    }
    fields = {name: b'\x00' + struct.pack('<I', tag) + EMPTY_CONTAINER
              for name, tag in single_container.items()}
    fields.update({name: EMPTY_CONTAINER for name in INLINE})
    fields.update(FellowInfo=b'\x01', OutfitShopInfoPack=b'\x01', StatPack=b'\x01',
                  CharacterBodyShapePack=body_shape_pack(character_type, shape),
                  BattlePassPack=b'\x00' + struct.pack('<IQ', 0xE1F7574A, local_season_id) + EMPTY_CONTAINER * 2,
                  MapPointPack=b'\x00' + struct.pack('<I', 0xB42DE08B) + EMPTY_CONTAINER * 2)
    return fields


def encode_enter_result(*, sid, latest_connected_level_id, fields):
    if type(sid) is not int or not 0 < sid <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError('Enter requires committed positive SID')
    if type(latest_connected_level_id) is not int or not 0 <= latest_connected_level_id <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError('Explicit level ID from reviewed local state required')
    if set(fields) != set(FIELDS):
        raise ValueError('Full reviewed Enter fields required; missing or extra field')
    encoded = []
    for name in FIELDS:
        value = fields[name]
        if not isinstance(value, bytes):
            raise TypeError('Enter field must be explicit encoded bytes: ' + name)
        if name in INLINE:
            if len(value) < 5 or value[0] != 0:
                raise ValueError('Inline container cannot use nullable object marker: ' + name)
        elif value == b'\x01':
            if name in REQUIRED:
                raise ValueError('Native consumer requires nonnull field: ' + name)
        elif len(value) < 5 or value[0] != 0:
            raise ValueError('Expected typed pack: ' + name)
        encoded.append(value)
    return (b'\x00' + struct.pack('<IIQQ', ENTER_RESULT, 0, sid,
                                 latest_connected_level_id) + b''.join(encoded))
