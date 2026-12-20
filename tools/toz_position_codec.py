"""CharacterPositionUpdate_C native vector wire; no coordinate replay claim.

01-login/town-next-20261123-* proves sender and three float32 LE writes.
Result has one u32, but native default consumer is empty and sender does not
build a wait delegate. Local Result0 means durable intake, not inferred cause
of the observed disconnect or an official gameplay validation predicate.
"""
import math
import struct
from toz_character_codec import Reader

POSITION_UPDATE=0x716FEE57
POSITION_RESULT=0x2A3F41C7


def parse_position_update(body):
    reader=Reader(body)
    reader.typed(POSITION_UPDATE)
    wire=reader.take(12)
    reader.finish()
    if not all(math.isfinite(x) for x in struct.unpack('<fff',wire)):
        raise ValueError('Nonfinite position cannot enter the local save')
    return wire  # Keep original bits, including signed zero; do not roundtrip.


def encode_position_result():
    return bytes.fromhex('00c7413f2a00000000')
