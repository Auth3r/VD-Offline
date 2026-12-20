"""Offline framing experiment recovered statically from the client.

No sockets, listener, encryption, decompression, or handshake responses. The caller
must choose the framing mode: greetings and general frames share magic but disagree
on the meaning of offset 4. max_frame_bytes is a local resource limit, not a
recovered official protocol limit. General mode requires an explicit assertion
that the supplied payload is plaintext; the header cannot establish that fact.
"""
from dataclasses import dataclass
import struct

MAGIC = b'TOZ '
UINT32_MAX = 0xffffffff
GENERAL_HEADER = struct.Struct('<4sIIBIII')


class FrameError(ValueError):
    pass


class FrameLimitError(FrameError):
    pass


class TruncatedFrame(FrameError):
    pass


class UnsupportedTransform(FrameError):
    pass


@dataclass(frozen=True)
class HelloFrame:
    """Historical API name for the shared Hello/Welcome greeting layout.

    The recovered native receiving vtable is TozWelcome, not TozHello. Parsing
    this outer shape alone does not establish either message's acceptance.
    """
    engine_data: bytes
    user_data: bytes


@dataclass(frozen=True)
class GeneralFrame:
    writer_r9_argument: int
    serialized_size_before_compression: int
    message_type_id: int
    auxiliary_context_id: int
    payload: bytes


def _u32(value, name):
    if type(value) is not int or not 0 <= value <= UINT32_MAX:
        raise FrameError(name + ' must be an unsigned 32-bit integer')
    return value


def _cap(value, minimum):
    if type(value) is not int or value < minimum:
        raise FrameLimitError('max_frame_bytes is below the minimum frame size')
    return value


def _bytes(value, name):
    if not isinstance(value, bytes):
        raise TypeError(name + ' must be bytes')
    return value


def _plaintext(plaintext_confirmed):
    if plaintext_confirmed is not True:
        raise UnsupportedTransform('General framing requires caller-confirmed plaintext')


def encode_hello(engine_data, user_data, *, max_frame_bytes):
    engine_data = _bytes(engine_data, 'engine_data')
    user_data = _bytes(user_data, 'user_data')
    cap = _cap(max_frame_bytes, 16)
    total = 16 + len(engine_data) + len(user_data)
    if total > cap or total > UINT32_MAX:
        raise FrameLimitError('Hello frame exceeds the local byte limit')
    return (MAGIC + struct.pack('<II', total, len(engine_data)) + engine_data
            + struct.pack('<I', len(user_data)) + user_data)


def encode_general(payload, *, writer_r9_argument, message_type_id,
                   auxiliary_context_id, max_frame_bytes, plaintext_confirmed):
    """Encode only synthetic/verified plaintext without compression.

    The opaque r9 argument and context ID are mandatory. They are not assigned
    guessed version, sequence, success, or key meanings. Original size equals
    payload size in this deliberately untransformed encoding path.
    """
    _plaintext(plaintext_confirmed)
    payload = _bytes(payload, 'payload')
    cap = _cap(max_frame_bytes, GENERAL_HEADER.size)
    for name, value in [('writer_r9_argument', writer_r9_argument),
                        ('message_type_id', message_type_id),
                        ('auxiliary_context_id', auxiliary_context_id)]:
        _u32(value, name)
    if len(payload) > UINT32_MAX or GENERAL_HEADER.size + len(payload) > cap:
        raise FrameLimitError('General frame exceeds the local byte limit')
    return GENERAL_HEADER.pack(MAGIC, len(payload), writer_r9_argument, 0,
                               len(payload), message_type_id, auxiliary_context_id) + payload


class FrameDecoder:
    """Incremental strict framing with bounded internal buffering.

    feed may contain partial or concatenated frames of the explicitly chosen
    kind. An error poisons the instance; instantiate a new decoder to begin a
    new stream. No resynchronization or protocol detection is attempted.
    """
    def __init__(self, kind, *, max_frame_bytes, plaintext_confirmed=None):
        if kind not in ('hello', 'general'):
            raise FrameError('Explicit hello or general kind is required')
        self.kind = kind
        self.max_frame_bytes = _cap(max_frame_bytes, 16 if kind == 'hello' else 25)
        if kind == 'general':
            _plaintext(plaintext_confirmed)
        self._buffer = bytearray()
        self._expected = None
        self._failed = False
        self._finished = False
        self.peak_buffered_bytes = 0

    @property
    def buffered_bytes(self):
        return len(self._buffer)

    def _append(self, view, offset, count):
        self._buffer.extend(view[offset:offset + count])
        self.peak_buffered_bytes = max(self.peak_buffered_bytes, len(self._buffer))
        return offset + count

    def _header(self):
        if self._buffer[:4] != MAGIC:
            raise FrameError('Invalid frame magic')
        declared = struct.unpack_from('<I', self._buffer, 4)[0]
        total = declared if self.kind == 'hello' else 25 + declared
        minimum = 16 if self.kind == 'hello' else 25
        if total < minimum:
            raise FrameError('Declared frame is shorter than its minimum header')
        if total > self.max_frame_bytes:
            raise FrameLimitError('Declared frame exceeds the local byte limit')
        self._expected = total

    def _complete(self):
        frame = self._buffer
        if self.kind == 'hello':
            engine_size = struct.unpack_from('<I', frame, 8)[0]
            engine_end = 12 + engine_size
            if engine_end > len(frame) - 4:
                raise FrameError('EngineData crosses the Hello frame boundary')
            user_size = struct.unpack_from('<I', frame, engine_end)[0]
            user_begin = engine_end + 4
            if user_begin + user_size != len(frame):
                raise FrameError('UserData does not end at the Hello frame boundary')
            return HelloFrame(bytes(frame[12:engine_end]), bytes(frame[user_begin:]))
        _, payload_size, opaque_r9, flags, original_size, type_id, opaque_id = GENERAL_HEADER.unpack_from(frame)
        if flags:
            raise UnsupportedTransform('Compression or unknown flag bits are unsupported')
        # No encryption inference: plaintext was required explicitly at creation.
        # Preserve the original-size field without inventing an acceptance rule.
        return GeneralFrame(opaque_r9, original_size, type_id, opaque_id,
                            bytes(frame[25:25 + payload_size]))

    def feed(self, data):
        if self._failed:
            raise FrameError('Decoder is poisoned by an earlier error')
        if self._finished:
            raise FrameError('Cannot feed a stream after finish')
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError('feed requires bytes-like input')
        view = memoryview(data)
        if not view.c_contiguous:
            raise TypeError('feed requires contiguous bytes-like input')
        view = view.cast('B')
        offset = 0
        frames = []
        try:
            while offset < len(view):
                if self._expected is None:
                    count = min(8 - len(self._buffer), len(view) - offset)
                    offset = self._append(view, offset, count)
                    if len(self._buffer) < 8:
                        break
                    self._header()
                count = min(self._expected - len(self._buffer), len(view) - offset)
                offset = self._append(view, offset, count)
                if len(self._buffer) < self._expected:
                    break
                frames.append(self._complete())
                self._buffer.clear()
                self._expected = None
            return frames
        except FrameError:
            self._failed = True
            self._buffer.clear()
            raise

    def finish(self):
        if self._failed:
            raise FrameError('Decoder is poisoned by an earlier error')
        if self._finished:
            raise FrameError('Stream has already finished')
        self._finished = True
        if self._buffer:
            self._failed = True
            self._buffer.clear()
            raise TruncatedFrame('End of input inside a frame')


def decode_one(data, kind, *, max_frame_bytes, plaintext_confirmed=None):
    decoder = FrameDecoder(kind, max_frame_bytes=max_frame_bytes,
                           plaintext_confirmed=plaintext_confirmed)
    frames = decoder.feed(data)
    decoder.finish()
    if len(frames) != 1:
        raise FrameError('Exactly one complete frame is required')
    return frames[0]
