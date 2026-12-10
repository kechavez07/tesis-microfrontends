"""Segundo factor TOTP (diagrama 3): decide en el servidor; MediaPipe no interviene (R7)."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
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


class TotpRepository(Protocol):
    def find_session(self, session_id: uuid.UUID) -> SessionRecord | None: ...

    def find_account_by_id(self, user_id: uuid.UUID) -> Account | None: ...

    def roles(self, user_id: uuid.UUID) -> list[str]: ...

    def get_totp(self, user_id: uuid.UUID) -> TotpState | None: ...

    def accept_totp_step(self, user_id: uuid.UUID, step: int) -> bool:
        """Comparar y cambiar: solo acepta un paso posterior al último usado."""
        ...

    def register_totp_failure(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        session_limit: int,
        account_limit: int,
        lock_for: timedelta,
    ) -> TotpFailure:
        """Suma un fallo a la presesión y a la cuenta; bloquea y reinicia al llegar al límite."""
        ...

    def reset_totp_failures(self, user_id: uuid.UUID) -> None: ...

    def complete_totp_success(
        self,
        session_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        state: str,
        amr: list[str],
        ip: str,
        correlation_id: uuid.UUID,
    ) -> bool:
        """En una transacción: completa la presesión y registra el intento.

        Si la presesión ya no está pendiente, registra `FALLO_CREDENCIAL` y devuelve False.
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

    if step is not None and repository.accept_totp_step(user_id, step):
        # Sin plantilla facial la sesión no llega a ACTIVA (AUT-023). El consentimiento
        # vigente se añadirá con #70.
        state = "ACTIVA" if account.face_enrolled else "PENDIENTE_ENROLAMIENTO"
        # Se firma antes: si falla, la sesión sigue pendiente. La sesión y su auditoría
        # se confirman después en una sola transacción (AUT-006).
        assertion = sign_assertion(
            assertion_key,
            sub=user_id,
            roles=repository.roles(user_id),
            amr=AMR,
            auth_time=int(now),
        )
        completed = repository.complete_totp_success(
            session_id,
            user_id=user_id,
            state=state,
            amr=AMR,
            ip=ip,
            correlation_id=correlation_id,
        )
        if not completed:
            return TotpResult()  # la presesión se cerró entretanto: la aserción se descarta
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

    failure = repository.register_totp_failure(
        user_id,
        session_id,
        session_limit=TOTP_SESSION_LIMIT,
        account_limit=TOTP_ACCOUNT_LIMIT,
        lock_for=ACCOUNT_LOCK,
    )
    locked = failure.locked_until is not None
    record("BLOQUEADO" if locked else "FALLO_CREDENCIAL")
    return TotpResult(session_terminated=locked or failure.session_failures >= TOTP_SESSION_LIMIT)
