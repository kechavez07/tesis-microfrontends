"""Consentimiento biométrico: aceptación y revocación (BIO-024..026, D10, LOPDP)."""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto
from typing import Protocol

from app.conditions import Conditions
from app.logs import log
from app.second_factor import SessionRecord

FINISHED_STATES = ("EXPIRADA", "REVOCADA")


class BioClient(Protocol):
    def delete_templates(
        self, user_id: uuid.UUID, *, before: datetime, token: str, correlation_id: uuid.UUID
    ) -> bool:
        """`True` si `bio-svc` confirma la supresión (204); `False` o excepción si no."""
        ...


@dataclass(frozen=True)
class Revocation:
    revoked_at: datetime  # `revocado_en`; el original si ya estaba revocado
    deletion_pending: bool  # `suprimida_en` nulo: falta la supresión en `bio-svc`


class ConsentRepository(Protocol):
    def find_session(self, session_id: uuid.UUID) -> SessionRecord | None: ...

    def grant_consent(
        self, user_id: uuid.UUID, *, version: str, ip: str, evidence_hash: str, granted_at: datetime
    ) -> None:
        """Inserta `consentimiento_biometrico`; sin duplicar uno vigente de la misma versión."""
        ...

    def revoke_consent(self, user_id: uuid.UUID, *, correlation_id: uuid.UUID) -> Revocation:
        """En una transacción: `revocado_en = now()` donde sea nulo (idempotente),
        `rostro_enrolado = false`, todas las sesiones del usuario a `REVOCADA` con
        `motivo_revocacion = REVOCACION_CONSENTIMIENTO` y `auditoria` de la revocación.
        """
        ...

    def mark_template_deleted(
        self, user_id: uuid.UUID, *, revoked_at: datetime, correlation_id: uuid.UUID
    ) -> None:
        """En una transacción: `suprimida_en = now()` y `auditoria` `SUPRESION_PLANTILLA`."""
        ...


class Gate(Enum):
    OPEN = auto()
    UNAUTHORIZED = auto()  # ajena, inexistente o ya terminada: 401
    FORBIDDEN = auto()  # propia y viva, pero en otro estado: 403


def session_gate(
    repository: ConsentRepository, user_id: uuid.UUID, session_id: uuid.UUID, *, state: str
) -> Gate:
    session = repository.find_session(session_id)
    if session is None or session.user_id != user_id or session.state in FINISHED_STATES:
        return Gate.UNAUTHORIZED
    return Gate.OPEN if session.state == state else Gate.FORBIDDEN


def evidence_hash(
    version: str, text: str, user_id: uuid.UUID, ip: str, granted_at: datetime
) -> str:
    """SHA-256 en hexadecimal de la versión, el texto, el usuario, la IP y la fecha (BIO-024)."""
    material = "\n".join([version, text, str(user_id), ip, granted_at.isoformat()])
    return hashlib.sha256(material.encode()).hexdigest()


def grant_consent(
    repository: ConsentRepository,
    conditions: Conditions,
    *,
    user_id: uuid.UUID,
    ip: str,
    granted_at: datetime,
) -> None:
    repository.grant_consent(
        user_id,
        version=conditions.version,
        ip=ip,
        evidence_hash=evidence_hash(conditions.version, conditions.text, user_id, ip, granted_at),
        granted_at=granted_at,
    )


def revoke_consent(
    repository: ConsentRepository,
    bio: BioClient | None,
    *,
    user_id: uuid.UUID,
    bio_token: str | None,
    correlation_id: uuid.UUID,
) -> None:
    """La revocación se completa siempre; la supresión en `bio-svc` es un intento (BIO-026)."""
    revocation = repository.revoke_consent(user_id, correlation_id=correlation_id)
    if not revocation.deletion_pending:
        return  # ya suprimida: no se vuelve a llamar a `bio-svc` (BIO-027)
    try:
        if bio is None or not bio_token:
            raise RuntimeError("sin cliente o sin token de bio-svc")
        confirmed = bio.delete_templates(
            user_id, before=revocation.revoked_at, token=bio_token, correlation_id=correlation_id
        )
        if confirmed:
            repository.mark_template_deleted(
                user_id, revoked_at=revocation.revoked_at, correlation_id=correlation_id
            )
            return
        error_type = "SinConfirmacion"
    except Exception as error:
        error_type = type(error).__name__  # solo el tipo: el mensaje puede llevar datos (R11)
    # Queda pendiente: la completa la tarea de reintento (BIO-027).
    log("supresion_pendiente", correlation_id=correlation_id, error_type=error_type)
