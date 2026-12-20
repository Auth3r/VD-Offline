"""Recovered outer-ID cipher selection and metadata-only initial-auth reader.

The three-ID set comes from game factory 0x145A5FAC0. It is an inclusion set:
an empty set means encrypt all, otherwise only matching OUTER IDs use AES.
Nested Login_C does not change its enclosing InfoAuthenticate frame's policy.
No successful authentication result or credential value is returned here.
"""
import struct

GAME_CIPHER_IDS = frozenset((0x82DECAFA, 0x28F12709, 0xC6F04AC5))
INFO_AUTHENTICATE = 0xEBA00DD0
INFO_AUTHENTICATE_COMPLETE = 0xC0C60C03
LOGIN_C = 0xC6F04AC5
CLIENT_STATE_UPDATE = 0x1D5E9DAB


def client_state_metadata(body, *, max_bytes):
    """Known state notification; retain only the numeric state and Param length."""
    if not isinstance(body, bytes):
        raise TypeError('Body must be bytes')
    if len(body) > max_bytes or len(body) < 14:
        raise ValueError('Invalid state notification length')
    if body[:5] != b'\x00' + struct.pack('<I', CLIENT_STATE_UPDATE) or body[9] != 0:
        raise ValueError('Unexpected state notification envelope')
    state, count = struct.unpack_from('<I', body, 5)[0], struct.unpack_from('<I', body, 10)[0]
    if count != len(body) - 14:
        raise ValueError('Invalid state notification string boundary')
    return {'client_state': state, 'param_bytes': count, 'param_content_recorded': False}


def encode_client_state_result(request_body, *, result, max_bytes):
    """Explicit local Result with the original numeric state and Param echoed."""
    client_state_metadata(request_body, max_bytes=max_bytes)
    if type(result) is not int or not 0 <= result <= 0xFFFFFFFF:
        raise ValueError('State result must be explicit uint32')
    return b'\x00' + struct.pack('<II', 0x0C320F9D, result) + request_body[5:]


def encode_auth_complete(*, success, session_key, session_initialize_info,
                         failure_reason, failure_reason_data):
    """Known five-member wire, with explicit caller-owned local values.

    Only null optional objects are implemented. This encodes a controlled local
    experiment; it does not establish that the client accepts null initialization.
    """
    if type(success) is not bool or not isinstance(session_key, bytes):
        raise TypeError('Explicit bool success and bytes session_key are required')
    if len(session_key) > 4096:
        raise ValueError('Session key exceeds local byte limit')
    if session_initialize_info is not None or failure_reason_data is not None:
        raise ValueError('Only the recovered null optional-object layout is implemented')
    if type(failure_reason) is not int or not 0 <= failure_reason <= 0xFFFFFFFF:
        raise ValueError('Explicit uint32 failure reason is required')
    return (b'\x00' + struct.pack('<I', INFO_AUTHENTICATE_COMPLETE) + bytes((success,))
            + b'\x00' + struct.pack('<I', len(session_key)) + session_key
            + b'\x01' + struct.pack('<I', failure_reason) + b'\x01')


def uses_cipher(outer_id, selected_ids):
    if type(outer_id) is not int or not 0 <= outer_id <= 0xFFFFFFFF:
        raise ValueError('Outer message ID must be uint32')
    if not isinstance(selected_ids, frozenset) or any(type(i) is not int or not 0 <= i <= 0xFFFFFFFF for i in selected_ids):
        raise ValueError('An explicit immutable uint32 cipher selection is required')
    return not selected_ids or outer_id in selected_ids


def decode_payload(payload, *, outer_id, original_size, flags, cipher, selected_ids, max_bytes):
    if not isinstance(payload, bytes):
        raise TypeError('Payload must be bytes')
    if type(max_bytes) is not int or max_bytes < 1 or len(payload) > max_bytes:
        raise ValueError('Payload exceeds local byte limit')
    if type(original_size) is not int or not 0 <= original_size <= max_bytes:
        raise ValueError('Original size exceeds local byte limit')
    if flags != 0:
        raise ValueError('Compression or unknown flags are not implemented')
    encrypted = uses_cipher(outer_id, selected_ids)
    plain = cipher.decrypt(payload) if encrypted else payload
    if len(plain) != original_size:
        raise ValueError('Uncompressed body size differs from header')
    return plain, encrypted


def initial_auth_metadata(body, *, max_bytes):
    """Validate the known InfoAuthenticate -> Login_C shape without logging values.

    UID bytes are consumed without unpacking; token/country bytes are bounded
    and decoded only to validate the string wire, then discarded. No content,
    digest, UID, token or country string is returned or placed in an error.
    """
    if not isinstance(body, bytes):
        raise TypeError('Body must be bytes')
    if type(max_bytes) is not int or max_bytes < 1 or len(body) > max_bytes:
        raise ValueError('Authentication body exceeds local byte limit')
    position = 0

    def take(size):
        nonlocal position
        if size < 0 or position + size > len(body):
            raise ValueError('Truncated authentication member')
        value = body[position:position + size]
        position += size
        return value

    def typed(expected):
        if take(1) != b'\x00' or struct.unpack('<I', take(4))[0] != expected:
            raise ValueError('Unexpected authentication type marker or versioned hash')

    def text_length():
        if take(1) != b'\x00':
            raise ValueError('Unexpected string marker')
        size = struct.unpack('<I', take(4))[0]
        if size > max_bytes:
            raise ValueError('Authentication string exceeds local byte limit')
        value = take(size)
        try:
            value.decode('utf-8', errors='strict')
        except UnicodeDecodeError:
            raise ValueError('Invalid authentication UTF8') from None
        return size

    typed(INFO_AUTHENTICATE)
    typed(LOGIN_C)
    take(8)
    token_size, country_size = text_length(), text_length()
    if position != len(body):
        raise ValueError('Trailing authentication bytes')
    return {'qualified_name': 'TozNetwork.Authenticate.InfoAuthenticate',
            'versioned_type_hash': hex(INFO_AUTHENTICATE),
            'nested_versioned_type_hash': hex(LOGIN_C), 'body_bytes': len(body),
            'uid_field_bytes': 8, 'token_bytes': token_size,
            'country_bytes': country_size, 'credential_values_recorded': False}
