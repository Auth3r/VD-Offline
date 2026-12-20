"""Strict source-bound StoryLineComplete/Open codecs; no state/quest decisions.

All scalar values are explicit raw wire values. MAX_STORIES is a local parser
resource limit, not a claim about the native protocol maximum. Nested nulls are
rejected because the recovered native consumers dereference StoryLine entries.
"""
from dataclasses import dataclass
import struct

STORY_LINE_COMPLETE = 0xF5A42C13
STORY_LINE_OPEN = 0x374799A3
STORY_LINE = 0x12B86BA0
MAX_STORIES = 64
MAX_PACKET_BYTES = 65536

@dataclass(frozen=True)
class StoryLineFields:
    story_id: int
    state_raw: int
    phase_id: int

def _uint(value, bits, label):
    if type(value) is not int or not 0 <= value < (1 << bits):
        raise ValueError(label + ' must be an explicit unsigned ' + str(bits) + '-bit integer')
    return value

def _selector(selector):
    if type(selector) is not int or selector not in (1, 2, 3):
        raise ValueError('Explicit source-qualified selector 1, 2 or 3 required')

def _typed(tag):
    return b'\x00' + struct.pack('<I', tag)

def _story_bytes(story):
    if type(story) is not StoryLineFields:
        raise ValueError('Explicit nonnull StoryLineFields required')
    return _typed(STORY_LINE) + struct.pack('<QIQ',
        _uint(story.story_id, 64, 'story_id'),
        _uint(story.state_raw, 32, 'state_raw'),
        _uint(story.phase_id, 64, 'phase_id'))

def _body(body):
    if type(body) is not bytes or len(body) > MAX_PACKET_BYTES:
        raise ValueError('Bounded exact bytes body required')
    return body

def _read_story(body, offset):
    if offset + 25 > len(body) or body[offset:offset+5] != _typed(STORY_LINE):
        raise ValueError('Complete nonnull source-qualified StoryLine required')
    values = struct.unpack_from('<QIQ', body, offset + 5)
    return StoryLineFields(*values)

def encode_story_line_complete(*, story_id, state_raw, phase_id, selector):
    _selector(selector)
    return _typed(STORY_LINE_COMPLETE) + _story_bytes(StoryLineFields(story_id, state_raw, phase_id))

def decode_story_line_complete(body, *, selector):
    _selector(selector);body = _body(body)
    if len(body) != 30 or body[:5] != _typed(STORY_LINE_COMPLETE):
        raise ValueError('Exact StoryLineComplete typed body required')
    return _read_story(body, 5)

def encode_story_line_open(stories, *, selector):
    _selector(selector)
    if type(stories) not in (tuple, list) or len(stories) > MAX_STORIES:
        raise ValueError('Explicit bounded list of nonnull StoryLineFields required')
    return _typed(STORY_LINE_OPEN) + b'\x00' + struct.pack('<i', len(stories)) + b''.join(_story_bytes(s) for s in stories)

def decode_story_line_open(body, *, selector):
    _selector(selector);body = _body(body)
    if len(body) < 10 or body[:5] != _typed(STORY_LINE_OPEN) or body[5] != 0:
        raise ValueError('Exact StoryLineOpen typed body and canonical list marker required')
    count = struct.unpack_from('<i', body, 6)[0]
    if not 0 <= count <= MAX_STORIES or len(body) != 10 + 25 * count:
        raise ValueError('Bounded nonnegative list count and exact body length required')
    return tuple(_read_story(body, 10 + 25 * i) for i in range(count))
