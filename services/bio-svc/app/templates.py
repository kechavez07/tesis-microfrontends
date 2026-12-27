"""Plantillas cifradas en `bio-db` (R8): alta, comparación 1:1 y supresión física.

Los embeddings en claro solo existen durante la petición y los arrays se sobrescriben al terminar.
Los `bytes` intermedios que devuelven NumPy y el cifrador son inmutables: solo se liberan.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

import numpy as np
from sqlalchemy import Engine, text

from app.crypto import EncryptedTemplate, TemplateCipher
from app.logs import log

MODEL = "ArcFace"
# Más que la tolerancia de reloj del token: un `jti` purgado antes de tiempo se podría repetir.
JTI_RETENTION = timedelta(minutes=5)

# Dos altas simultáneas del mismo usuario se ponen en fila: la segunda revoca a la primera.
_LOCK = text("SELECT pg_advisory_xact_lock(hashtextextended(:clave, 0))")
_REVOKE = text(
    """
    UPDATE plantilla_biometrica SET estado = 'REVOCADA', revocada_en = clock_timestamp()
    WHERE usuario_ref = :usuario_ref AND estado = 'ACTIVA'
    """
)
_INSERT = text(
    """
    INSERT INTO plantilla_biometrica
        (id, usuario_ref, embedding_cifrado, iv, key_id, modelo, version_modelo, dimension,
         estado, creada_en)
    VALUES
        (:id, :usuario_ref, :embedding_cifrado, :iv, :key_id, :modelo, :version_modelo,
         :dimension, 'ACTIVA', clock_timestamp())
    """
)
_ACTIVE = text(
    """
    SELECT embedding_cifrado, iv, key_id, version_modelo FROM plantilla_biometrica
    WHERE usuario_ref = :usuario_ref AND estado = 'ACTIVA'
    """
)
# Solo las anteriores a la revocación: un borrado que llega tarde no toca la nueva (BIO-029).
_DELETE = text(
    "DELETE FROM plantilla_biometrica WHERE usuario_ref = :usuario_ref AND creada_en < :antes"
)
_PURGE_JTI = text("DELETE FROM jti_supresion WHERE expira_en < :vencidos")
# Con el mismo `jti` en curso, la segunda inserción espera a la primera y no devuelve fila.
_SPEND_JTI = text(
    """
    INSERT INTO jti_supresion (jti, expira_en) VALUES (:jti, :expira_en)
    ON CONFLICT (jti) DO NOTHING RETURNING jti
    """
)


class EmbeddingError(Exception):
    """No usable embedding: nothing is stored or compared."""


class NoFaceError(EmbeddingError):
    """There is not exactly one face with its eyes to align."""


@dataclass(frozen=True)
class SingleUse:
    """El `jti` de un token de supresión y su `exp` (ADR-0019)."""

    jti: uuid.UUID
    expires_at: datetime


class Embedder(Protocol):
    version_modelo: str

    def embed(self, frame: np.ndarray) -> np.ndarray: ...


def cosine_distance(first: np.ndarray, second: np.ndarray) -> float:
    norms = float(np.linalg.norm(first) * np.linalg.norm(second))
    return 1.0 - float(np.dot(first, second)) / norms if norms else float("nan")


class TemplateVault:
    def __init__(self, engine: Engine, cipher: TemplateCipher, embedder: Embedder) -> None:
        self._engine = engine
        self._cipher = cipher
        self._embedder = embedder

    def _embed(self, frames: Sequence[np.ndarray]) -> np.ndarray:
        # Versión 1: el primer fotograma, anterior al gesto. La selección por calidad es #105.
        returned = self._embedder.embed(frames[0])
        try:
            return np.array(returned, dtype=np.float32)
        finally:
            returned.fill(0)

    def enroll(self, usuario_ref: uuid.UUID, frames: Sequence[np.ndarray]) -> None:
        version = self._embedder.version_modelo
        embedding = self._embed(frames)
        try:
            template = self._cipher.encrypt(
                embedding.tobytes(), usuario_ref=usuario_ref, version_modelo=version
            )
            dimension = embedding.size
        finally:
            embedding.fill(0)
        with self._engine.begin() as connection:
            connection.execute(_LOCK, {"clave": str(usuario_ref)})
            connection.execute(_REVOKE, {"usuario_ref": usuario_ref})
            connection.execute(
                _INSERT,
                {
                    "id": uuid.uuid4(),
                    "usuario_ref": usuario_ref,
                    "embedding_cifrado": template.ciphertext,
                    "iv": template.iv,
                    "key_id": template.key_id,
                    "modelo": MODEL,
                    "version_modelo": version,
                    "dimension": dimension,
                },
            )

    def distance(
        self,
        usuario_ref: uuid.UUID,
        frames: Sequence[np.ndarray],
        *,
        correlation_id: uuid.UUID,
    ) -> float | None:
        """Distancia coseno a la plantilla activa, o `None` si no hay una comparable."""
        with self._engine.connect() as connection:
            row = connection.execute(_ACTIVE, {"usuario_ref": usuario_ref}).one_or_none()
        if row is None:
            return None
        if row.version_modelo != self._embedder.version_modelo:
            log("verificacion", correlation_id=correlation_id, resultado="VERSION_MODELO_DISTINTA")
            return None
        clear = self._cipher.decrypt(
            EncryptedTemplate(bytes(row.embedding_cifrado), bytes(row.iv), row.key_id),
            usuario_ref=usuario_ref,
            version_modelo=row.version_modelo,
            correlation_id=correlation_id,
        )
        embedding = self._embed(frames)
        try:
            return cosine_distance(np.frombuffer(clear, dtype=np.float32), embedding)
        finally:
            embedding.fill(0)

    def delete(
        self,
        usuario_ref: uuid.UUID,
        *,
        created_before: datetime,
        single_use: SingleUse | None = None,
    ) -> bool:
        """`False`, sin borrar nada, si el `jti` de `single_use` ya se había usado."""
        with self._engine.begin() as connection:
            if single_use is not None:
                connection.execute(_PURGE_JTI, {"vencidos": datetime.now(UTC) - JTI_RETENTION})
                spent = connection.execute(
                    _SPEND_JTI,
                    {"jti": single_use.jti, "expira_en": single_use.expires_at},
                )
                if spent.one_or_none() is None:
                    return False
            connection.execute(_DELETE, {"usuario_ref": usuario_ref, "antes": created_before})
        return True
