"""ItemQuery wire, recovered separately from slot/entry result ordering.

ItemQueryResult_S writes SID BEFORE Result. An empty Items array is a local
new-profile baseline only; nonempty item records/starting loadout are not guessed.
"""
import struct
from toz_character_codec import Reader

ITEM_QUERY=0xB47E819D
ITEM_QUERY_RESULT=0x7549605A


def parse_item_query(body):
    reader=Reader(body)
    reader.typed(ITEM_QUERY)
    sid=reader.u64()
    reader.finish()
    return sid


def encode_initial_empty_items(*,sid):
    if type(sid) is not int or not 0<sid<=0xFFFFFFFFFFFFFFFF:
        raise ValueError('Explicit owned SID required for local inventory')
    return b'\x00'+struct.pack('<IQI',ITEM_QUERY_RESULT,sid,0)+bytes(5)
