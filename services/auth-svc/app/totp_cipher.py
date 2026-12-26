"""Cifrado del secreto TOTP en reposo: AES-256-GCM, ligado al usuario y a un `key_id` (R8)."""

import os
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

NONCE_BYTES = 12
TAG_BYTES = 16


class TotpCipherError(Exception):
    """No se pudo descifrar. El mensaje nunca lleva datos (R11, R14)."""


class TotpCipher:
    def __init__(self, key_material: str, *, key_id: str = "k1") -> None:
        key = HKDF(
            algorithm=hashes.SHA256(), length=32, salt=None, info=b"auth-svc totp-secret v1"
        ).derive(key_material.encode())
        self._aead = AESGCM(key)
        self.key_id = key_id

    def encrypt(self, secret: bytes, *, user_id: uuid.UUID) -> bytes:
        nonce = os.urandom(NONCE_BYTES)
        return nonce + self._aead.encrypt(nonce, secret, self._aad(user_id, self.key_id))

    def decrypt(self, blob: bytes, *, user_id: uuid.UUID, key_id: str) -> bytes:
        if key_id != self.key_id or len(blob) < NONCE_BYTES + TAG_BYTES:
            raise TotpCipherError("secreto TOTP no descifrable")
        nonce, ciphertext = blob[:NONCE_BYTES], blob[NONCE_BYTES:]
        try:
            return self._aead.decrypt(nonce, ciphertext, self._aad(user_id, key_id))
        except InvalidTag:
            raise TotpCipherError("secreto TOTP no descifrable") from None

    @staticmethod
    def _aad(user_id: uuid.UUID, key_id: str) -> bytes:
        return f"{user_id}|{key_id}".encode()
