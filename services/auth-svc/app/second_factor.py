"""Segundo factor TOTP (diagrama 3): decide en el servidor; MediaPipe no interviene (R7)."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum, auto
from typing import Protocol

from cryptography.hazmat.primitives.asymmetric import ec

from app.assertion import sign_assertion
from app.login import ACCOUNT_LOCK, Account
from app.logs import log
from app.totp import matching_step

TOTP_SESSION_LIMIT = 5
TOTP_ACCOUNT_LIMIT = 5
PENDING_STATES = ("PENDIENTE_TOTP", "PENDIENTE_ROSTRO")
AMR = ["pwd", "otp"]


@dataclass(frozen=True)
class SessionRecord:
    id: uuid.UUID
    user_id: uuid.UUID
    state: str


@dataclass(frozen=True)
class TotpState:
    secret: bytes = field(repr=False)  # ya descifrado por el repositorio; nunca se registra (R11)
    active: bool  # `activado_en` no nulo: un secreto provisional nunca verifica
    last_step: int | None


@dataclass(frozen=True)
class TotpFailure:
    session_failures: int
    locked_until: datetime | None


@dataclass(frozen=True)
class TotpResult:
    assertion: str | None = None
    session_terminated: bool = False


class TotpCompletion(Enum):
    COMPLETED = auto()
    STEP_REJECTED = auto()  # paso ya usado, cuenta bloqueada o factor inactivo: no escribe nada
    SESSION_CLOSED = auto()  # la presesión ya no está pendiente: paso e intento quedan registrados


class TotpRepository(Protocol):
    def find_session(self, session_id: uuid.UUID) -> SessionRecord | None: ...

    def find_account_by_id(self, user_id: uuid.UUID) -> Account | None: ...

    def roles(self, user_id: uuid.UUID) -> list[str]: ...

    def get_totp(self, user_id: uuid.UUID) -> TotpState | None: ...

    def register_totp_failure(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        session_limit: int,
        account_limit: int,
        lock_for: timedelta,
        ip: str,
        correlation_id: uuid.UUID,
    ) -> TotpFailure:
        """En una transacción: suma un fallo a la presesión y a la cuenta (bloquea y reinicia al
        llegar al límite) y registra el intento `TOTP` (`BLOQUEADO` si la cuenta queda bloqueada,
        si no `FALLO_CREDENCIAL`). Si el intento no se puede registrar, el fallo no cuenta."""
        ...

    def reset_totp_failures(self, user_id: uuid.UUID) -> None: ...

    def complete_totp_success(
        self,
        session_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        step: int,
        state: str,
        amr: list[str],
        ip: str,
        correlation_id: uuid.UUID,
    ) -> TotpCompletion:
        """En una transacción: consume el paso, completa la presesión y registra el intento.

        El paso solo se acepta si es posterior al último usado. Si algo falla, no se consume.
        Si la presesión ya no está pendiente, registra `FALLO_CREDENCIAL`.
        """
        ...

    def record_attempt(
        self,
        *,
        user_id: uuid.UUID | None,
        factor: str,
        result: str,
        ip: str,
        correlation_id: uuid.UUID,
    ) -> None: ...


def verify_totp(
    repository: TotpRepository,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    code: str,
    ip: str,
    correlation_id: uuid.UUID,
    now: float,
    assertion_key: ec.EllipticCurvePrivateKey,
) -> TotpResult:
    def record(result: str) -> None:
        # Sin el código: ni aquí ni en ningún log (R11).
        repository.record_attempt(
            user_id=user_id,
            factor="TOTP",
            result=result,
            ip=ip,
            correlation_id=correlation_id,
        )

    account = repository.find_account_by_id(user_id)
    session = repository.find_session(session_id)
    if (
        account is None
        or not account.active  # suspendida o bloqueada tras la contraseña: fallo cerrado (R4)
        or session is None
        or session.user_id != user_id
        or session.state not in PENDING_STATES
    ):
        # Rechazada antes de evaluar el código (AUT-006, #143): no es un intento, no cuenta
        # contra nadie y no consume pasos. La respuesta es la misma 401 genérica.
        return TotpResult()

    factor = repository.get_totp(user_id)
    step = matching_step(factor.secret, code, now) if factor and factor.active else None

    if account.locked_until is not None and account.locked_until > datetime.now(UTC):
        record("BLOQUEADO")
        return TotpResult(session_terminated=True)

    if step is not None:
        # Sin plantilla facial o sin consentimiento vigente la sesión no llega a ACTIVA (AUT-023).
        state = "PENDIENTE_ENROLAMIENTO" if account.enrollment_required else "ACTIVA"
        # Se firma antes: si falla, no se consume nada. El paso, la sesión y el intento
        # se confirman después en una sola transacción (AUT-006, AUT-008).
        assertion = sign_assertion(
            assertion_key,
            sub=user_id,
            roles=repository.roles(user_id),
            amr=AMR,
            auth_time=int(now),
        )
        completion = repository.complete_totp_success(
            session_id,
            user_id=user_id,
            step=step,
            state=state,
            amr=AMR,
            ip=ip,
            correlation_id=correlation_id,
        )
        if completion is TotpCompletion.SESSION_CLOSED:
            return TotpResult()  # la presesión se cerró entretanto: la aserción se descarta
        if completion is TotpCompletion.COMPLETED:
            try:
                repository.reset_totp_failures(user_id)
            except Exception as error:
                # La sesión ya está confirmada: perder la aserción aquí no la desharía. El
                # contador sin reiniciar solo adelanta el bloqueo.
                log(
                    "totp_failures_reset_failed",
                    correlation_id=correlation_id,
                    error_type=type(error).__name__,
                )
            return TotpResult(assertion=assertion)

    return reject_code(
        repository, user_id=user_id, session_id=session_id, ip=ip, correlation_id=correlation_id
    )


def reject_code(
    repository: TotpRepository,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    ip: str,
    correlation_id: uuid.UUID,
) -> TotpResult:
    """Un código que no vale: cuenta para la presesión y para la cuenta (AUT-011, AUT-012).

    Contadores e intento se confirman juntos en el repositorio (#204).
    """
    failure = repository.register_totp_failure(
        user_id,
        session_id,
        session_limit=TOTP_SESSION_LIMIT,
        account_limit=TOTP_ACCOUNT_LIMIT,
        lock_for=ACCOUNT_LOCK,
        ip=ip,
        correlation_id=correlation_id,
    )
    locked = failure.locked_until is not None
    return TotpResult(session_terminated=locked or failure.session_failures >= TOTP_SESSION_LIMIT)
