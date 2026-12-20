"""Experimental static body codec, NOT a Toz server or client compatibility fix.

Evidence: CASE-20261122-01/modules/02-character second/third-round-evidence.json. Contains only
observed body writers. No transport, framing, success defaults, persistence or
non-null object support. Type IDs remain candidates until outer use is proven.
"""
import struct

TYPE_ID_CANDIDATES = {
    'UserSlotQuery_C': 0x04C2B42F,
    'UserSlotQueryResult_S': 0x2A25E895,
    'UserSlotNameReserve_C': 0xC29C22FA,
    'UserSlotEnterResult_S': 0xC8BEE91E,
    'Login_C': 0xC6F04AC5,
}

def _integer(value, lower, upper):
    if type(value) is not int:
        raise TypeError('An explicit integer is required')
    if not lower <= value <= upper:
        raise ValueError('Integer outside recovered field width')
    return value

def pack_u64(value):
    """Recovered writer 0x144773200: eight bytes, little endian."""
    return struct.pack('<Q', _integer(value, 0, (1 << 64) - 1))

def pack_i32(value):
    return struct.pack('<i', _integer(value, -(1 << 31), (1 << 31) - 1))

def _length_prefix(byte_count):
    return struct.pack('<i', _integer(byte_count, 0, (1 << 31) - 1))

def engine_utf8_payload(text):
    """Mirror observed FString writer for a Python str's UTF-16 code units.

    Model text as FString content before its required storage terminator. The
    original helper excludes that terminator and one additional final NUL code
    unit when present (0x1447A04E5-0x1447A04F9). Interior NULs are length-driven.
    Invalid UTF-16 units and U+FFFE/FFFF become ASCII '?' in 0x14121C340.
    This does not implement name validation, normalization or a name length rule.
    """
    if not isinstance(text, str):
        raise TypeError('Text must be str')
    raw = text.encode('utf-16le', errors='surrogatepass')
    units = [raw[i] | raw[i + 1] << 8 for i in range(0, len(raw), 2)]
    if units and units[-1] == 0:
        units.pop()
    result = bytearray()
    index = 0
    while index < len(units):
        code = units[index]
        index += 1
        if 0xD800 <= code <= 0xDBFF and index < len(units):
            low = units[index]
            if 0xDC00 <= low <= 0xDFFF:
                code = 0x10000 + ((code - 0xD800) << 10) + low - 0xDC00
                index += 1
        if code >= 0x110000 or 0xD800 <= code <= 0xDFFF or code in (0xFFFE, 0xFFFF):
            code = 0x3F
        # Explicit byte construction matches the original codepoint encoder.
        if code < 0x80:
            result.append(code)
        elif code < 0x800:
            result.extend((0xC0 | code >> 6, 0x80 | code & 0x3F))
        elif code < 0x10000:
            result.extend((0xE0 | code >> 12, 0x80 | code >> 6 & 0x3F, 0x80 | code & 0x3F))
        else:
            result.extend((0xF0 | code >> 18, 0x80 | code >> 12 & 0x3F,
                           0x80 | code >> 6 & 0x3F, 0x80 | code & 0x3F))
    return bytes(result)

def encode_engine_string(text):
    body = engine_utf8_payload(text)
    return b'\x00' + _length_prefix(len(body)) + body

def encode_query():
    """Only the zero-byte body. The outer message/frame is deliberately absent."""
    return b''

def encode_name_reserve(name):
    return encode_engine_string(name)

def encode_query_result_null_slot(*, result, version, region_id):
    """Only the statically known null Slot branch; every other value is explicit."""
    return pack_i32(result) + b'\x01' + encode_engine_string(version) + encode_engine_string(region_id)


def inspect_name_reservation(body, *, max_bytes):
    """Read the confirmed typed request in memory; never return name content.

    ascii_alnum_trial_supported is a narrow LOCAL experiment policy, not the
    game's full naming rule. Unicode/normalization/profanity remain manual TODO.
    """
    if not isinstance(body, bytes):
        raise TypeError('Name reservation body must be bytes')
    if len(body) < 10 or len(body) > max_bytes or body[:6] != bytes.fromhex('00fa229cc200'):
        raise ValueError('Unexpected name reservation envelope')
    count = struct.unpack_from('<I', body, 6)[0]
    if count != len(body) - 10:
        raise ValueError('Name reservation string crosses body boundary')
    try:
        name = body[10:].decode('utf-8', errors='strict')
    except UnicodeDecodeError:
        raise ValueError('Invalid name UTF8') from None
    supported = 2 <= len(name) <= 10 and name.isascii() and name.isalnum()
    return {'name_bytes': count, 'ascii_alnum_trial_supported': supported,
            'name_content_recorded': False}


def encode_name_reservation_result(request_body, *, result, max_bytes):
    """Explicit Result plus exact wire-name echo, no normalization or lease guess."""
    inspect_name_reservation(request_body, max_bytes=max_bytes)
    return b'\x00' + struct.pack('<I', 0xB5F7344C) + pack_i32(result) + request_body[5:]
