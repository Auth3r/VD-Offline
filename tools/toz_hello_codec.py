"""Structural first-Hello EngineData reader from native writer 0x144792D20.

Field names describe observed source offsets, not guessed business meanings.
Only the canonical zero markers emitted by this writer are accepted. Local
limits and exact-consumption checks are stricter than established native rules.
"""
from dataclasses import dataclass
import struct


class HelloDataError(ValueError):
    pass


@dataclass(frozen=True)
class InitialHelloData:
    source_string_00: bytes
    source_string_20: bytes
    source_u32_4c: int
    conditional_u32_pair_40_44: tuple | None
    nested_blob: bytes
    nested_string: bytes
    source_u8_48: int

    def metadata(self):
        """Only sizes and primitive numbers; no strings or opaque blob bytes."""
        return {'source_string_00_bytes': len(self.source_string_00),
                'source_string_20_bytes': len(self.source_string_20),
                'source_u32_4c': self.source_u32_4c,
                'conditional_u32_pair_40_44': self.conditional_u32_pair_40_44,
                'nested_blob_bytes': len(self.nested_blob),
                'nested_string_bytes': len(self.nested_string),
                'source_u8_48': self.source_u8_48,
                'business_names': 'unproven', 'raw_values_recorded': False}


def decode_initial_hello_data(data, *, max_total_bytes, max_field_bytes):
    if not isinstance(data, bytes):
        raise TypeError('EngineData must be bytes')
    if type(max_total_bytes) is not int or max_total_bytes < 25 or type(max_field_bytes) is not int or not 0 <= max_field_bytes <= 0x7fffffff:
        raise HelloDataError('Explicit local byte limits are required')
    if len(data) > max_total_bytes:
        raise HelloDataError('EngineData exceeds local total bound')
    position = 0

    def take(count):
        nonlocal position
        if count > len(data) - position:
            raise HelloDataError('Field crosses the supplied EngineData boundary')
        out = data[position:position + count]
        position += count
        return out

    def u32():
        return struct.unpack('<I', take(4))[0]

    def field():
        if take(1) != b'\x00':
            raise HelloDataError('Only the observed canonical writer marker is supported')
        count = u32()
        if count > max_field_bytes:
            raise HelloDataError('Field exceeds local byte bound')
        return take(count)

    first, second = field(), field()
    scalar = u32()
    pair = (u32(), u32()) if second else None
    blob, nested = field(), field()
    trailing = take(1)[0]
    if position != len(data):
        raise HelloDataError('Trailing bytes remain after first-Hello layout')
    return InitialHelloData(first, second, scalar, pair, blob, nested, trailing)
