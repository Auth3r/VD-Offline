"""Bounded LevelEnter wire for the explicitly selected local initial town.

Empty BattleLevelInfo string is a NONNULL pack, required by native consumers.
It does not clear old battle caches, restore enemies or prove world travel.
The baseline uses null TownDataPack. Saved-position replay is explicit and
requires a separately reviewed local Town policy and original saved f32 bits.
"""
import struct
from toz_character_codec import Reader
from toz_body_codec import encode_engine_string

LEVEL_ENTER=0x4F573374
LEVEL_ENTER_RESULT=0xA863E63C
BATTLE_LEVEL_INFO=0x1DD9A059


def parse_level_enter(body):
    reader=Reader(body)
    reader.typed(LEVEL_ENTER)
    level_id=reader.u32()
    reader.finish()
    return level_id


def encode_initial_town_result(*,level_id):
    if type(level_id) is not int or level_id!=2001:
        raise ValueError('Only the observed initial local town2001 is reviewed')
    battle=b'\x00'+struct.pack('<I',BATTLE_LEVEL_INFO)+encode_engine_string('')
    return (b'\x00'+struct.pack('<III',LEVEL_ENTER_RESULT,0,level_id)
            +encode_engine_string('')+b'\x01'+battle)


def encode_saved_town_result(*,level_id,town_data_id,position):
    import math
    if type(level_id) is not int or level_id!=2001 or type(town_data_id) is not int or town_data_id!=1:
        raise ValueError('Only the explicitly reviewed local Colhen1/Level2001 policy is supported')
    if not isinstance(position,bytes) or len(position)!=12 or not all(math.isfinite(v) for v in struct.unpack('<fff',position)):
        raise ValueError('Original finite saved3f32 bytes required; no invented origin')
    baseline=encode_initial_town_result(level_id=level_id)
    town=bytes.fromhex('00e12f3c5b')+struct.pack('<I',town_data_id)+position
    # Field order is Result/u32Level/empty label/nullable Town/nonnull Battle.
    assert baseline[18:19]==b'\1' and len(town)==21
    return baseline[:18]+town+baseline[19:]
