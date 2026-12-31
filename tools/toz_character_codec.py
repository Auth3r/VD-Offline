"""Recovered Create/Slot/AccountOptions wire; explicit local initial state.

Actual UI request correction: 06-save/create-parser-20261123-contract.json.
The older 01 Create fixture confused stored Shape36E86CE5 with request
AddInfo86E854E6; do not copy that superseded nested-type assumption.
Slot/AccountOptions: 06-save/create-slot-20261123-contract.json.
"""
import struct
from toz_body_codec import encode_engine_string

CREATE = 0xBD2906AD
CREATE_RESULT = 0x11B87D19
BODY_SHAPE = 0x36E86CE5
BODY_SHAPE_ADD = 0x86E854E6
SLOT = 0x058CF5B9
ACCOUNT_OPTIONS = 0x432E18AE
QUERY_RESULT = 0x2A25E895
_UNCHANGED = object()


class Reader:
    def __init__(self, data):
        if not isinstance(data, bytes) or len(data) > 262144:
            raise ValueError('Character body outside local bounds')
        self.data, self.position = data, 0

    def take(self, count):
        if count < 0 or self.position + count > len(self.data):
            raise ValueError('Truncated character field')
        value = self.data[self.position:self.position + count]
        self.position += count
        return value

    def u32(self):
        return struct.unpack('<I', self.take(4))[0]

    def u64(self):
        return struct.unpack('<Q', self.take(8))[0]

    def typed(self, expected):
        if self.take(1) != b'\x00' or self.u32() != expected:
            raise ValueError('Unexpected character marker or versioned hash')

    def text(self):
        if self.take(1) != b'\x00':
            raise ValueError('Unexpected character string marker')
        count = self.u32()
        if count > 4096:
            raise ValueError('Character string exceeds local limit')
        try:
            return self.take(count).decode('utf-8', errors='strict')
        except UnicodeDecodeError:
            raise ValueError('Invalid character UTF8') from None

    def finish(self):
        if self.position != len(self.data):
            raise ValueError('Trailing character body bytes')


def parse_create(body):
    reader = Reader(body)
    reader.typed(CREATE)
    name, character_type = reader.text(), reader.u32()
    shape_start = reader.position
    if body[shape_start:shape_start + 1] == b'\x01':
        reader.take(1)
        shape_metadata = {'is_null': True}
    else:
        reader.typed(BODY_SHAPE_ADD)
        tag = reader.text()
        reader.u64()  # SkinColorDataID
        if reader.take(1) != b'\x00':
            raise ValueError('Unexpected BodyShape Options map marker')
        count = reader.u32()
        if count > 1024:
            raise ValueError('BodyShape option count exceeds local limit')
        seen = set()
        for _ in range(count):
            key, value = reader.u32(), reader.u32()
            if key in seen:
                raise ValueError('Duplicate BodyShape option key')
            seen.add(key)
        shape_metadata = {'is_null': False, 'versioned_hash': hex(BODY_SHAPE_ADD),
                          'tag_bytes': len(tag.encode('utf-8')), 'options_count': count}
    reader.finish()
    return {'name': name, 'character_type': character_type,
            'body_shape': body[shape_start:], 'body_shape_metadata': shape_metadata}


def expand_local_body_shape(add_info, *, shape_id, style_type, limited_character_type):
    """Convert original AddInfo into server-side Shape using explicit LOCAL scalars.

    AddInfo never contained an original ID/style/limited type. Preserve its
    actual Tag/SkinColor/Options bytes and retain AddInfo separately in storage.
    """
    if not isinstance(add_info, bytes) or add_info[:5] != b'\x00' + struct.pack('<I', BODY_SHAPE_ADD):
        raise ValueError('Nonnull original CharacterBodyShapeAddInfo required')
    if type(shape_id) is not int or not 0 < shape_id <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError('Explicit assigned local body-shape ID required')
    for value in (style_type, limited_character_type):
        if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
            raise ValueError('Explicit local raw32 body-shape scalar required')
    return (b'\x00' + struct.pack('<IQII', BODY_SHAPE, shape_id, style_type,
                                 limited_character_type) + add_info[5:])


def encode_account_option_pack(options):
    """Serialize explicit raw32/bool values; no ownership or unlock policy."""
    if type(options) is not dict or len(options) > 1024:
        raise ValueError('AccountOptions requires a bounded explicit dict')
    parts = []
    for key, value in options.items():
        if type(key) is not int or not 0 <= key <= 0xFFFFFFFF:
            raise ValueError('AccountOptions key requires raw uint32 bits')
        if type(value) is not bool:
            raise TypeError('AccountOptions value requires an explicit bool')
        parts.append(struct.pack('<IB', key, value))
    return (b'\x00' + struct.pack('<I', ACCOUNT_OPTIONS) + b'\x00'
            + struct.pack('<i', len(options)) + b''.join(parts))


def parse_slot_settings(slot):
    """Read the complete known Slot, retaining byte spans for lossless updates.

    Reject unsupported/noncanonical bool bytes and duplicate keys locally;
    this does not establish the server's valid option keys or bool policy.
    """
    reader = Reader(slot)
    reader.typed(SLOT)
    sid, character_type = reader.u64(), reader.u32()
    name, level = reader.text(), reader.u32()
    account_code, difficulty = reader.text(), reader.u32()
    auto_offset = reader.position
    auto = reader.take(1)[0]
    if auto not in (0, 1):
        raise ValueError('Noncanonical StoryAutoProgress byte')
    control_key_json = reader.text()
    pack_offset = reader.position
    reader.typed(ACCOUNT_OPTIONS)
    if reader.take(1) != b'\x00':
        raise ValueError('Unexpected AccountOptions map marker')
    count = reader.u32()
    if count > 1024:
        raise ValueError('AccountOptions count exceeds local bounds')
    options = {}
    for _ in range(count):
        key, value = reader.u32(), reader.take(1)[0]
        if key in options or value not in (0, 1):
            raise ValueError('Duplicate key or noncanonical AccountOptions bool')
        options[key] = bool(value)
    reader.finish()
    return {'sid': sid, 'character_type': character_type, 'name': name,
            'level': level, 'account_code': account_code,
            'difficulty': difficulty, 'story_auto_progress': bool(auto),
            'control_key_json': control_key_json, 'account_options': options,
            'story_auto_progress_offset': auto_offset,
            'account_option_pack_offset': pack_offset}


def rewrite_slot_settings(slot, *, story_auto_progress=_UNCHANGED,
                          account_options=_UNCHANGED):
    """Build a Slot copy, preserving every unrelated byte.

    account_options means an explicitly supplied COMPLETE map. It says
    nothing about mutation requests being patches or replacements. This
    function does not persist, send, authenticate or advance Story state.
    """
    model = parse_slot_settings(slot)
    if story_auto_progress is not _UNCHANGED and type(story_auto_progress) is not bool:
        raise TypeError('Explicit story auto-progress bool required')
    pack = (slot[model['account_option_pack_offset']:]
            if account_options is _UNCHANGED
            else encode_account_option_pack(account_options))
    prefix = bytearray(slot[:model['account_option_pack_offset']])
    if story_auto_progress is not _UNCHANGED:
        prefix[model['story_auto_progress_offset']] = int(story_auto_progress)
    result = bytes(prefix) + pack
    parse_slot_settings(result)
    return result


def encode_slot(*, sid, character_type, name, level, account_code, difficulty,
                story_auto_progress, control_key_json, account_options=_UNCHANGED):
    if type(sid) is not int or not 0 < sid <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError('Local Slot requires an explicit positive uint64 SID')
    for value in (character_type, level, difficulty):
        if type(value) is not int or not 0 <= value <= 0x7FFFFFFF:
            raise ValueError('Explicit nonnegative local int32 state required')
    if type(story_auto_progress) is not bool:
        raise TypeError('Explicit story auto-progress bool required')
    # Always NONNULL: native consumer dereferences the pack. Old callers
    # retain their explicit local empty baseline; no default option grants.
    options_pack = encode_account_option_pack(
        {} if account_options is _UNCHANGED else account_options)
    return (b'\x00' + struct.pack('<I', SLOT) + struct.pack('<QI', sid, character_type)
            + encode_engine_string(name) + struct.pack('<I', level)
            + encode_engine_string(account_code) + struct.pack('<IB', difficulty, story_auto_progress)
            + encode_engine_string(control_key_json) + options_pack)


def encode_create_result(slot):
    if not isinstance(slot, bytes) or slot[:5] != b'\x00' + struct.pack('<I', SLOT):
        raise ValueError('Successful creation requires nonnull UserSlotInfo')
    return b'\x00' + struct.pack('<II', CREATE_RESULT, 0) + slot


def encode_query_result(slot, *, version, region):
    if slot is not None and (not isinstance(slot, bytes) or slot[:5] != b'\x00' + struct.pack('<I', SLOT)):
        raise ValueError('Expected a stored typed Slot or None')
    return (b'\x00' + struct.pack('<II', QUERY_RESULT, 0) + (b'\x01' if slot is None else slot)
            + encode_engine_string(version) + encode_engine_string(region))
