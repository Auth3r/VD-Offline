"""Recovered session PRF and per-message AES-256-CBC components.

Evidence: 01-login/eleven-round, native 0x1447769B0/0x1447764E0.
No network, implicit handshake success, credential logging or key persistence.
Decryption validates PKCS#7 strictly, beyond the observed native trim operation.
"""
import hashlib
import hmac

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def derive_key_iv(secret, client_nonce, server_nonce):
    for name, value in (('secret', secret), ('client_nonce', client_nonce), ('server_nonce', server_nonce)):
        if not isinstance(value, bytes):
            raise TypeError(name + ' must be bytes')
        if not value or len(value) > 4096:
            raise ValueError(name + ' exceeds local nonempty byte bounds')
    seed = b'master secret' + client_nonce + server_nonce
    a = seed
    out = bytearray()
    while len(out) < 48:
        a = hmac.new(secret, a, hashlib.sha1).digest()
        out.extend(hmac.new(secret, a + seed, hashlib.sha1).digest())
    return bytes(out[:32]), bytes(out[32:48])


class PerMessageCipher:
    def __init__(self, key, iv, *, max_plaintext_bytes):
        if not isinstance(key, bytes) or len(key) != 32 or not isinstance(iv, bytes) or len(iv) != 16:
            raise ValueError('AES-256 requires explicit 32-byte key and 16-byte IV')
        if type(max_plaintext_bytes) is not int or not 1 <= max_plaintext_bytes <= 1048576:
            raise ValueError('An explicit local plaintext byte bound is required')
        self._key, self._iv = key, iv
        self.max_plaintext_bytes = max_plaintext_bytes

    def encrypt(self, plaintext):
        if not isinstance(plaintext, bytes):
            raise TypeError('Plaintext must be bytes')
        if len(plaintext) > self.max_plaintext_bytes:
            raise ValueError('Plaintext exceeds local byte bound')
        padder = padding.PKCS7(128).padder()
        padded = padder.update(plaintext) + padder.finalize()
        # Native creates the block chain from its fixed object IV per call.
        encryptor = Cipher(algorithms.AES(self._key), modes.CBC(self._iv)).encryptor()
        return encryptor.update(padded) + encryptor.finalize()

    def decrypt(self, ciphertext):
        if not isinstance(ciphertext, bytes):
            raise TypeError('Ciphertext must be bytes')
        maximum = 16 * (self.max_plaintext_bytes // 16 + 1)
        if not ciphertext or len(ciphertext) % 16 or len(ciphertext) > maximum:
            raise ValueError('Ciphertext does not fit bounded complete AES blocks')
        decryptor = Cipher(algorithms.AES(self._key), modes.CBC(self._iv)).decryptor()
        padded = decryptor.update(ciphertext) + decryptor.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        plain = unpadder.update(padded) + unpadder.finalize()
        if len(plain) > self.max_plaintext_bytes:
            raise ValueError('Plaintext exceeds local byte bound')
        return plain
