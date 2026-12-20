"""Source-bound MapPointTeleport request/result canonical wire, no IO/policy.

MapPoint is its explicit UTF8 wire payload, never an inferred Level/NetworkID
or native24B handle. Result raw32, MapPoint and nullable Battle are all supplied
by the caller. Wire null acceptance does not authorize native success replies.
"""
import struct

REQUEST_OUTER = 0xB568B12B
RESULT_OUTER = 0x4BC86367
BATTLE_TYPE = 0x1DD9A059
VERSION_HASHES = {
    'request': {1: 0xB568B12B, 2: 0xB568B12B, 3: 0xB568B12B},
    'result': {1: 0x4BC86367, 2: 0x4BC86367, 3: 0x4BC86367},
    'battle': {1: 0x1DD9A059, 2: 0x1DD9A059, 3: 0x1DD9A059},
}
SOURCE_CONTRACT_SHA256 = '113d118c8f31fc1d4a3cc665f46fd61051ad7bf5fd84f3e98049281a9835902e'
MAX_BODY_BYTES = 65536  # local support cap, not the full protocol limit


def _hash(role,selector):
    if type(selector) is not int or selector not in VERSION_HASHES[role]:
        raise ValueError('Only exact source-registered selectors1/2/3 supported')
    return VERSION_HASHES[role][selector]


def _u32(value):
    if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
        raise ValueError('Explicit raw unsigned32 wire bits required')
    return struct.pack('<I',value)


def _string(payload):
    if type(payload) is not bytes or len(payload) > MAX_BODY_BYTES:
        raise ValueError('Explicit bounded immutable UTF8 wire payload required')
    payload.decode('utf-8',errors='strict')
    return b'\0'+struct.pack('<i',len(payload))+payload


def _bound(body):
    if len(body) > MAX_BODY_BYTES:
        raise ValueError('Typed body exceeds local support cap')
    return body


class _Reader:
    def __init__(self,body):
        if type(body) is not bytes or not len(body) <= MAX_BODY_BYTES:
            raise ValueError('Exact bounded immutable body required')
        self.body,self.pos = body,0

    def take(self,count):
        if count < 0 or self.pos+count > len(self.body):
            raise ValueError('Truncated teleport field')
        value = self.body[self.pos:self.pos+count]
        self.pos += count
        return value

    def typed(self,tag):
        if self.take(5) != b'\0'+_u32(tag):
            raise ValueError('Wrong canonical typed marker/source-selected hash')

    def string(self):
        if self.take(1) != b'\0':
            raise ValueError('Only canonical string marker00 supported')
        count = struct.unpack('<i',self.take(4))[0]
        if not 0 <= count <= MAX_BODY_BYTES:
            raise ValueError('String length outside local support cap')
        value = self.take(count)
        value.decode('utf-8',errors='strict')
        return value

    def finish(self):
        if self.pos != len(self.body):
            raise ValueError('Trailing teleport bytes')


def encode_request(*,map_point_utf8,selector):
    return _bound(b'\0'+_u32(_hash('request',selector))+_string(map_point_utf8))


def decode_request(body,*,selector):
    tag = _hash('request',selector)
    reader = _Reader(body)
    reader.typed(tag)
    payload = reader.string()
    reader.finish()
    return {'map_point_utf8':payload}


def encode_result(*,result_raw,map_point_utf8,battle_info_utf8,selector):
    """Explicit nullable Battle: None=null; bytes=typed one-string pack.

    No Result enum interpretation, valid point choice, Battle semantic syntax,
    native success/null policy or callback/travel completion is supplied.
    """
    tag = _hash('result',selector)
    battle_tag = _hash('battle',selector)
    if battle_info_utf8 is None:
        battle = b'\1'
    else:
        battle = b'\0'+_u32(battle_tag)+_string(battle_info_utf8)
    return _bound(b'\0'+_u32(tag)+_u32(result_raw)+_string(map_point_utf8)+battle)


def decode_result(body,*,selector):
    tag = _hash('result',selector)
    battle_tag = _hash('battle',selector)
    reader = _Reader(body)
    reader.typed(tag)
    result_raw = struct.unpack('<I',reader.take(4))[0]
    map_point_utf8 = reader.string()
    marker = reader.take(1)
    if marker == b'\1':
        battle_info_utf8 = None
    elif marker == b'\0':
        if reader.take(4) != _u32(battle_tag):
            raise ValueError('Unknown/wrong Battle typed hash; no partial decode')
        battle_info_utf8 = reader.string()
    else:
        raise ValueError('Unsupported Battle nullable marker')
    reader.finish()
    return dict(result_raw=result_raw,map_point_utf8=map_point_utf8,
                battle_info_utf8=battle_info_utf8)
