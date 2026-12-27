"""Retos de liveness: nonce de un solo uso, del que solo se guarda el hash (BIO-001..003, 022).

El reloj es el de la base de datos, tanto al emitir como al consumir.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import Engine, text

GESTURES = {
    # Un parpadeo natural cabe entre dos fotogramas (300 ms): se pide mantener los ojos cerrados.
    "blink": "cerrar los ojos un momento",
    "smile": "sonreír",
    "turn_left": "girar la cabeza a la izquierda",
    "turn_right": "girar la cabeza a la derecha",
}
GESTURES_PER_CHALLENGE = 2

_random = secrets.SystemRandom()

_INSERT = text(
    """
    INSERT INTO reto_liveness
        (id, usuario_ref, sesion_ref, proposito, nonce_hash, gesto, emitido_en, expira_en)
    VALUES
        (:id, :usuario_ref, :sesion_ref, :proposito, :nonce_hash, :gesto,
         now(), now() + interval '60 seconds')
    RETURNING expira_en
    """
)
# Una sola sentencia: comprobar y consumir por separado dejaría pasar dos peticiones a la vez.
_CONSUME = text(
    """
    UPDATE reto_liveness SET consumido_en = now()
    WHERE id = :id AND nonce_hash = :nonce_hash
      AND usuario_ref = :usuario_ref AND sesion_ref = :sesion_ref AND proposito = :proposito
      AND consumido_en IS NULL AND expira_en > now()
    RETURNING gesto
    """
)


@dataclass(frozen=True)
class Challenge:
    challenge_id: uuid.UUID
    nonce: str = field(repr=False)
    gestures: tuple[str, ...]
    expira_en: datetime

    @property
    def instruccion(self) -> str:
        return " y luego ".join(GESTURES[gesture] for gesture in self.gestures).capitalize()


def _hash(nonce: str) -> str:
    return hashlib.sha256(nonce.encode()).hexdigest()


def issue_challenge(
    engine: Engine, *, usuario_ref: uuid.UUID, sesion_ref: uuid.UUID, proposito: str
) -> Challenge:
    challenge_id = uuid.uuid4()
    nonce = secrets.token_urlsafe(32)
    gestures = tuple(_random.sample(list(GESTURES), GESTURES_PER_CHALLENGE))
    with engine.begin() as connection:
        expira_en = connection.execute(
            _INSERT,
            {
                "id": challenge_id,
                "usuario_ref": usuario_ref,
                "sesion_ref": sesion_ref,
                "proposito": proposito,
                "nonce_hash": _hash(nonce),
                "gesto": ",".join(gestures),
            },
        ).scalar_one()
    return Challenge(challenge_id, nonce, gestures, expira_en)


def consume_challenge(
    engine: Engine,
    *,
    challenge_id: uuid.UUID,
    nonce: str,
    usuario_ref: uuid.UUID,
    sesion_ref: uuid.UUID,
    proposito: str,
) -> tuple[str, ...] | None:
    """Los gestos pedidos, o `None` si el reto no vale; un reto rechazado no se consume."""
    with engine.begin() as connection:
        gesto = connection.execute(
            _CONSUME,
            {
                "id": challenge_id,
                "nonce_hash": _hash(nonce),
                "usuario_ref": usuario_ref,
                "sesion_ref": sesion_ref,
                "proposito": proposito,
            },
        ).scalar_one_or_none()
    return None if gesto is None else tuple(gesto.split(","))
