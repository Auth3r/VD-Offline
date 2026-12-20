"""Offline model of the recovered Welcome EngineData primitive reads.

No transport, responder, encryption, negotiation, or implicit success code.
The external client mode controls whether three opaque nullable blobs follow.
Limits and exact-consumption checks are deliberate local safeguards; the native
helpers do not establish these same limits or reject trailing bytes here.
"""
from dataclasses import dataclass
import struct

INT32_MAX = 0x7fffffff
UINT32_MAX = 0xffffffff


class PrimitiveError(ValueError):
    pass


class TruncatedPrimitive(PrimitiveError):
    pass


class PrimitiveLimitError(PrimitiveError):
    pass


@dataclass(frozen=True)
class WelcomeEngineData:
    code_u32: int
    additional_data: bytes | None
    negotiation_blobs: tuple
    wire_markers: tuple
    consumed_bytes: int


def _uint32(value, name):
    if type(value) is not int or not 0 <= value <= UINT32_MAX:
        raise PrimitiveError(name + ' must be uint32')
    return value


def _limits(max_blob_bytes, max_total_bytes):
    if type(max_blob_bytes) is not int or not 0 <= max_blob_bytes <= INT32_MAX:
        raise PrimitiveLimitError('max_blob_bytes must be a nonnegative local signed32 bound')
    if type(max_total_bytes) is not int or max_total_bytes < 5:
        raise PrimitiveLimitError('max_total_bytes must allow Code plus one nullable marker')


def _shape(client_negotiation_mode, negotiation_blobs):
    _uint32(client_negotiation_mode, 'client_negotiation_mode')
    expected = 3 if client_negotiation_mode != 0 else 0
    if not isinstance(negotiation_blobs, tuple) or len(negotiation_blobs) != expected:
        raise PrimitiveError('Explicit negotiation blob tuple does not match the external mode')


def encode_welcome_engine_data(*, code_u32, additional_data, negotiation_blobs,
                               client_negotiation_mode, max_blob_bytes, max_total_bytes):
    """Canonical 00/non-null or 01/null encoding of caller-supplied values."""
    _uint32(code_u32, 'code_u32')
    _limits(max_blob_bytes, max_total_bytes)
    _shape(client_negotiation_mode, negotiation_blobs)
    values = (additional_data,) + negotiation_blobs
    total = 4
    for value in values:
        if value is None:
            total += 1
        else:
            if not isinstance(value, bytes):
                raise TypeError('Opaque string and blob values must be bytes or None')
            if len(value) > max_blob_bytes:
                raise PrimitiveLimitError('Opaque value exceeds the local blob bound')
            total += 5 + len(value)
    if total > max_total_bytes:
        raise PrimitiveLimitError('EngineData exceeds the local total bound')
    pieces = [struct.pack('<I', code_u32)]
    for value in values:
        pieces.append(b'\x01' if value is None else b'\x00' + struct.pack('<I', len(value)) + value)
    return b''.join(pieces)


def decode_welcome_engine_data(data, *, client_negotiation_mode,
                               max_blob_bytes, max_total_bytes):
    _uint32(client_negotiation_mode, 'client_negotiation_mode')
    _limits(max_blob_bytes, max_total_bytes)
    if not isinstance(data, bytes):
        raise TypeError('EngineData must be bytes')
    if len(data) > max_total_bytes:
        raise PrimitiveLimitError('EngineData exceeds the local total bound')
    position = 0

    def take(count):
        nonlocal position
        if count < 0 or count > len(data) - position:
            raise TruncatedPrimitive('Primitive crosses the supplied EngineData boundary')
        value = data[position:position + count]
        position += count
        return value

    def u32():
        return struct.unpack('<I', take(4))[0]

    markers = []

    def nullable_bytes():
        marker = take(1)[0]
        markers.append(marker)
        # Native readers compare exactly to 1; other bytes take the length path.
        if marker == 1:
            return None
        count = u32()
        if count > INT32_MAX:
            raise PrimitiveLimitError('Signed32 length high bit is unsupported by this safe model')
        if count > max_blob_bytes:
            raise PrimitiveLimitError('Declared value exceeds the local blob bound')
        return take(count)

    code_u32 = u32()
    additional_data = nullable_bytes()
    blobs = tuple(nullable_bytes() for _ in range(3)) if client_negotiation_mode != 0 else ()
    if position != len(data):
        raise PrimitiveError('Trailing bytes remain after the selected EngineData shape')
    return WelcomeEngineData(code_u32, additional_data, blobs, tuple(markers), position)
