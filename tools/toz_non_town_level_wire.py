"""Source-backed non-Town Level wire subset; no admission, IO or gameplay policy.

This codec treats string content as opaque UTF8 wire payload. It does not choose
Result, LevelID, MapPoint label or Battle content. Empty Battle can be encoded
for source-golden verification; doing so supplies no world profile or reset.
TownDataPack is deliberately unsupported except for the explicit null marker.
"""
import struct

LEVEL_ENTER = 0x4F573374
LEVEL_ENTER_RESULT = 0xA863E63C
BATTLE_LEVEL_INFO = 0x1DD9A059
REGISTERED_SELECTORS = (1, 2, 3)
MAX_BODY_BYTES = 65536  # local support limit, not a global protocol claim


def _selector(selector):
    if type(selector) is not int or selector not in REGISTERED_SELECTORS:
        raise ValueError('Only source-registered exact selectors1/2/3 supported')


def _u32(value):
    if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
        raise ValueError('Explicit unsigned32 wire bit pattern required')
    return struct.pack('<I', value)


def _typed(tag):
    return b'\0' + _u32(tag)


def _string(payload):
    if type(payload) is not bytes or len(payload) > MAX_BODY_BYTES:
        raise ValueError('Explicit bounded immutable UTF8 payload bytes required')
    payload.decode('utf-8', errors='strict')
    return b'\0' + struct.pack('<i', len(payload)) + payload


class _Reader:
    def __init__(self, body):
        if type(body) is not bytes or len(body) > MAX_BODY_BYTES:
            raise ValueError('Exact bounded immutable body bytes required')
        self.body, self.pos = body, 0

    def take(self, size):
        if size < 0 or self.pos + size > len(self.body):
            raise ValueError('Truncated wire field')
        out = self.body[self.pos:self.pos + size]
        self.pos += size
        return out

    def typed(self, tag):
        if self.take(5) != _typed(tag):
            raise ValueError('Unexpected nonnull typed marker/hash')

    def u32(self):
        return struct.unpack('<I', self.take(4))[0]

    def string(self):
        if self.take(1) != b'\0':
            raise ValueError('Only canonical string marker00 supported')
        size = struct.unpack('<i', self.take(4))[0]
        if not 0 <= size <= MAX_BODY_BYTES:
            raise ValueError('String length outside local support bound')
        out = self.take(size)
        out.decode('utf-8', errors='strict')
        return out

    def finish(self):
        if self.pos != len(self.body):
            raise ValueError('Trailing wire bytes')


def encode_level_request(*, level_id_raw, selector):
    _selector(selector)
    return _typed(LEVEL_ENTER) + _u32(level_id_raw)


def decode_level_request(body, *, selector):
    _selector(selector)
    reader = _Reader(body)
    reader.typed(LEVEL_ENTER)
    level_id_raw = reader.u32()
    reader.finish()
    return {'level_id_raw': level_id_raw}


def encode_battle_info(*, payload_utf8, selector):
    _selector(selector)
    out = _typed(BATTLE_LEVEL_INFO) + _string(payload_utf8)
    if len(out) > MAX_BODY_BYTES:
        raise ValueError('Battle typed body exceeds local support bound')
    return out


def decode_battle_info(body, *, selector):
    _selector(selector)
    reader = _Reader(body)
    reader.typed(BATTLE_LEVEL_INFO)
    payload = reader.string()
    reader.finish()
    return {'payload_utf8': payload}


def encode_non_town_result(*, result_raw, level_id_raw, label_utf8,
                           battle_info_body, selector):
    """All wire members explicit. Does not validate a usable scene profile.

    Battle must be nonnull for the examined success consumer. Its supplied
    content is structurally validated, with no invented semantic schema.
    """
    _selector(selector)
    decode_battle_info(battle_info_body, selector=selector)
    out = (_typed(LEVEL_ENTER_RESULT) + _u32(result_raw) + _u32(level_id_raw)
           + _string(label_utf8) + b'\1' + battle_info_body)
    if len(out) > MAX_BODY_BYTES:
        raise ValueError('Level result exceeds local support bound')
    return out


def decode_non_town_result(body, *, selector):
    _selector(selector)
    reader = _Reader(body)
    reader.typed(LEVEL_ENTER_RESULT)
    result_raw, level_id_raw = reader.u32(), reader.u32()
    label_utf8 = reader.string()
    if reader.take(1) != b'\1':
        raise ValueError('This subset requires explicit null TownDataPack')
    battle_start = reader.pos
    reader.typed(BATTLE_LEVEL_INFO)
    battle_utf8 = reader.string()
    battle_info_body = reader.body[battle_start:reader.pos]
    reader.finish()
    return {'result_raw': result_raw, 'level_id_raw': level_id_raw,
            'label_utf8': label_utf8, 'battle_info_body': battle_info_body,
            'battle_payload_utf8': battle_utf8}
