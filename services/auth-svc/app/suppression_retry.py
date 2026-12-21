"""Reintento de supresiones pendientes sin intervención del usuario (BIO-027, ADR-0019).

No hay petición del usuario detrás ni token del `bff`: cada intento firma un token de supresión
de un solo uso, con clave propia, válido solo para borrar las plantillas de ese usuario
anteriores a la revocación. El token nunca se guarda ni se registra (R11).
"""

import contextlib
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Protocol

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

from app.consent import BioClient
from app.logs import log

TOKEN_LIFETIME_S = 60  # máximo que acepta `bio-svc` (TOK-018)
THREAD_NAME = "supresion-reintento"
STOP_TIMEOUT_S = 5


class PendingDeletionRepository(Protocol):
    def pending_deletions(self) -> list[uuid.UUID]:
        """Usuarios con `revocado_en` no nulo y `suprimida_en` nulo."""
        ...

    def complete_pending_deletion(
        self,
        user_id: uuid.UUID,
        attempt: Callable[[datetime], bool],
        *,
        correlation_id: uuid.UUID,
    ) -> None:
        """En una transacción: bloquea las filas pendientes del usuario (las que otra réplica
        tenga bloqueadas se saltan), llama a `attempt(revocado_en)` y, solo si devuelve `True`,
        pone `suprimida_en` y audita `SUPRESION_PLANTILLA`. Sin filas pendientes no llama.
        """
        ...


def sign_suppression_token(
    key: ec.EllipticCurvePrivateKey, *, user_id: uuid.UUID, before: datetime
) -> str:
    now = int(time.time())
    claims = {
        "iss": "auth-svc",
        "aud": "bio-svc",
        "sub": str(user_id),
        "creadas_antes": before.isoformat(),
        "iat": now,
        "exp": now + TOKEN_LIFETIME_S,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(claims, key, algorithm="ES256", headers={"typ": "supresion+jwt"})


def retry_pending_deletions(
    repository: PendingDeletionRepository, bio: BioClient, key: ec.EllipticCurvePrivateKey
) -> None:
    """Un intento por usuario pendiente. Sin límite de intentos (D10, LOPDP)."""
    for user_id in repository.pending_deletions():
        _retry_one(repository, bio, key, user_id)


def _retry_one(
    repository: PendingDeletionRepository,
    bio: BioClient,
    key: ec.EllipticCurvePrivateKey,
    user_id: uuid.UUID,
) -> None:
    correlation_id = uuid.uuid4()

    def still_pending(error_type: str) -> None:
        log("supresion_pendiente", correlation_id=correlation_id, error_type=error_type)

    def attempt(revoked_at: datetime) -> bool:
        confirmed = bio.delete_templates(
            user_id,
            before=revoked_at,
            token=sign_suppression_token(key, user_id=user_id, before=revoked_at),
            correlation_id=correlation_id,
        )
        if not confirmed:
            still_pending("SinConfirmacion")
        return confirmed

    try:
        repository.complete_pending_deletion(user_id, attempt, correlation_id=correlation_id)
    except Exception as error:
        still_pending(type(error).__name__)  # solo el tipo: el mensaje puede llevar datos (R11)


@contextlib.contextmanager
def periodic(task: Callable[[], None], *, interval_s: float) -> Iterator[None]:
    """Ejecuta `task` en un hilo propio cada `interval_s` mientras dura el bloque."""
    stopped = threading.Event()

    def loop() -> None:
        while not stopped.wait(interval_s):
            try:
                task()
            except Exception as error:  # la siguiente vuelta vuelve a intentarlo
                log(
                    "supresion_reintento_fallido",
                    correlation_id=uuid.uuid4(),
                    error_type=type(error).__name__,
                )

    thread = threading.Thread(target=loop, name=THREAD_NAME, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stopped.set()
        thread.join(STOP_TIMEOUT_S)
