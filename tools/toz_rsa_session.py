"""Ephemeral RSA portion recovered from the EngineCryptoFeature provider.

No listener or Welcome generation. The caller must still establish every other
handshake field. Only public exponent/modulus are exposed; private material and
decrypted client bytes stay in memory. Key size and resource bounds are explicit
local choices, not asserted official server requirements.
"""
from cryptography.hazmat.primitives.asymmetric import padding, rsa


class RsaSession:
    def __init__(self, *, key_size_bits):
        if type(key_size_bits) is not int or key_size_bits not in (2048, 3072, 4096):
            raise ValueError('Choose an explicit supported local RSA key size')
        self._key = rsa.generate_private_key(public_exponent=65537, key_size=key_size_bits)
        self.block_bytes = key_size_bits // 8

    def public_wire_fields(self):
        """Blob1=e and Blob2=n are big endian; native adapter reverses them."""
        public = self._key.public_key().public_numbers()
        exponent = public.e.to_bytes((public.e.bit_length() + 7) // 8, 'big')
        modulus = public.n.to_bytes(self.block_bytes, 'big')
        return exponent, modulus

    def decrypt_chunks(self, ciphertext, *, max_plaintext_bytes):
        if not isinstance(ciphertext, bytes):
            raise TypeError('Ciphertext must be bytes')
        if type(max_plaintext_bytes) is not int or not 1 <= max_plaintext_bytes <= 4096:
            raise ValueError('An explicit bounded local plaintext limit is required')
        max_per_block = self.block_bytes - 11
        max_blocks = (max_plaintext_bytes + max_per_block - 1) // max_per_block
        if not ciphertext or len(ciphertext) % self.block_bytes or len(ciphertext) > max_blocks * self.block_bytes:
            raise ValueError('Ciphertext does not fit bounded complete RSA blocks')
        pieces = []
        total = 0
        for start in range(0, len(ciphertext), self.block_bytes):
            plain = self._key.decrypt(ciphertext[start:start + self.block_bytes], padding.PKCS1v15())
            total += len(plain)
            if total > max_plaintext_bytes:
                raise ValueError('Decrypted material exceeds the local byte limit')
            pieces.append(plain)
        return b''.join(pieces)
