"""Strict nonnull ContentsUnlockPack/ContentsUnlocked_S wire subset.

Raw IDs are not content-type enums, grants, eligibility, or ownership. List
order/duplicates are preserved as on the reviewed writer. No store, event,
service, or automatic initialization imports this codec.
"""
import struct

CONTENTS_UNLOCK_PACK = 0x71F96F48
CONTENTS_UNLOCKED_NOTICE = 0xA1DAFD1A
MAX_BODY_BYTES = 65536
MAX_IDS = (MAX_BODY_BYTES - 10) // 8


def _selector(selector):
    if type(selector) is not int or selector not in (1, 2, 3):
        raise ValueError('Only exact registered selectors 1/2/3 are supported')


def _encode(tag, ids, *, selector):
    _selector(selector)
    if type(ids) is not list or len(ids) > MAX_IDS:
        raise ValueError('Explicit bounded nonnull ID list required')
    if any(type(value) is not int or not 0 <= value <= 0xFFFFFFFFFFFFFFFF for value in ids):
        raise ValueError('Raw unsigned ID64 values required; no enum conversion')
    return b'\0' + struct.pack('<IBi', tag, 0, len(ids)) + b''.join(struct.pack('<Q', value) for value in ids)


def _decode(tag, body, *, selector):
    _selector(selector)
    if type(body) is not bytes or not 10 <= len(body) <= MAX_BODY_BYTES:
        raise ValueError('Exact bounded nonnull typed body required')
    if body[0] != 0 or struct.unpack_from('<I', body, 1)[0] != tag or body[5] != 0:
        raise ValueError('Wrong message kind or unsupported null container')
    count = struct.unpack_from('<i', body, 6)[0]
    if not 0 <= count <= MAX_IDS or len(body) != 10 + count * 8:
        raise ValueError('Negative/excessive count, truncated list or trailing bytes')
    return [struct.unpack_from('<Q', body, 10 + 8 * i)[0] for i in range(count)]


def encode_contents_unlock_pack(ids, *, selector):
    return _encode(CONTENTS_UNLOCK_PACK, ids, selector=selector)


def decode_contents_unlock_pack(body, *, selector):
    return _decode(CONTENTS_UNLOCK_PACK, body, selector=selector)


def encode_contents_unlocked_notice(ids, *, selector):
    return _encode(CONTENTS_UNLOCKED_NOTICE, ids, selector=selector)


def decode_contents_unlocked_notice(body, *, selector):
    return _decode(CONTENTS_UNLOCKED_NOTICE, body, selector=selector)
