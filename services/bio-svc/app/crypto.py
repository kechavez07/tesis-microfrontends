"""Cifrado de plantillas (R8): AES-256-GCM, IV de 96 bits y AAD `usuario_ref‖version_modelo`.

El AAD es el UUID canónico en minúsculas (36 caracteres) seguido de `version_modelo` en UTF-8,
sin separador: no es ambiguo porque el UUID tiene longitud fija.
"""

import os
import uuid
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.logs import log

KEY_BYTES = 32
IV_BYTES = 12


class TemplateDecryptionError(Exception):
    pass


@dataclass(frozen=True)
class EncryptedTemplate:
    ciphertext: bytes
    iv: bytes
    key_id: str


def _aad(usuario_ref: uuid.UUID, version_modelo: str) -> bytes:
    if not isinstance(usuario_ref, uuid.UUID):
        raise TypeError("usuario_ref debe ser un uuid.UUID")
    if not isinstance(version_modelo, str) or not version_modelo:
        raise ValueError("version_modelo no puede estar vacío")
    return f"{usuario_ref}{version_modelo}".encode()


class TemplateCipher:
    def __init__(self, key: bytes, *, key_id: str) -> None:
        if len(key) != KEY_BYTES:
            raise ValueError("la clave de plantillas debe tener 32 bytes (AES-256)")
        self._aesgcm = AESGCM(key)
        self._key_id = key_id

    def __repr__(self) -> str:
        return f"TemplateCipher(key_id={self._key_id!r})"

    def encrypt(
        self, plaintext: bytes, *, usuario_ref: uuid.UUID, version_modelo: str
    ) -> EncryptedTemplate:
        aad = _aad(usuario_ref, version_modelo)
        iv = os.urandom(IV_BYTES)
        return EncryptedTemplate(self._aesgcm.encrypt(iv, plaintext, aad), iv, self._key_id)

    def decrypt(
        self,
        template: EncryptedTemplate,
        *,
        usuario_ref: uuid.UUID,
        version_modelo: str,
        correlation_id: object = None,
    ) -> bytes:
        aad = _aad(usuario_ref, version_modelo)
        try:
            if template.key_id != self._key_id or len(template.iv) != IV_BYTES:
                raise InvalidTag
            return self._aesgcm.decrypt(template.iv, template.ciphertext, aad)
        except InvalidTag:
            # Sin usuario, versión ni bytes: el evento no debe revelar nada de la plantilla (R11).
            log("template_decrypt_failed", correlation_id=correlation_id)
            raise TemplateDecryptionError from None
