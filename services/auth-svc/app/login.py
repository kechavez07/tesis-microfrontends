"""Primer factor (diagrama 3): decide en el servidor y no otorga acceso a datos."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from app.logs import log
from app.passwords import PasswordVerifier, Verdict

PASSWORD_FAILURE_LIMIT = 5
ACCOUNT_LOCK = timedelta(minutes=15)


@dataclass(frozen=True)
class Account:
    user_id: uuid.UUID
    password_hash: str
    active: bool
    face_enrolled: bool
    biometrics_disabled: bool
    must_change_password: bool = False
    totp_active: bool = True
    failed_passwords: int = 0
    locked_until: datetime | None = None
    email: str = ""
    consent_active: bool = False  # último consentimiento biométrico sin `revocado_en` (D10)

    @property
    def enrollment_required(self) -> bool:
        """Sin rostro registrado o sin consentimiento vigente (AUT-023)."""
        return not (self.face_enrolled and self.consent_active)


@dataclass(frozen=True)
class PendingSession:
    user_id: uuid.UUID
    session_id: uuid.UUID
    next_factor: str


class Repository(Protocol):
    def find_account(self, email: str) -> Account | None: ...

    def create_session(self, user_id: uuid.UUID, state: str, ip: str) -> uuid.UUID: ...

    def register_password_failure(
        self, user_id: uuid.UUID, *, limit: int, lock_for: timedelta
    ) -> datetime | None:
        """Suma un fallo y, al llegar a `limit`, bloquea, todo en una sola sentencia.

        Devuelve `cuenta_bloqueada_hasta` si la cuenta queda bloqueada.
        """
        ...

    def reset_password_failures(self, user_id: uuid.UUID) -> None: ...

    def update_password_hash(self, user_id: uuid.UUID, old_hash: str, new_hash: str) -> None: ...

    def record_attempt(
        self,
        *,
        user_id: uuid.UUID | None,
        factor: str,
        result: str,
        ip: str,
        correlation_id: uuid.UUID,
    ) -> None: ...

    def record_audit(
        self, *, correlation_id: uuid.UUID, action: str, resource: str, result: str
    ) -> None: ...

    def ping(self) -> None: ...


def _next_factor(account: Account) -> tuple[str, str]:
    """Orden del contrato de `POST /password`: (siguiente factor, estado de la sesión)."""
    if account.must_change_password:
        return "CAMBIO_PASSWORD", "PENDIENTE_CAMBIO_PASSWORD"
    if not account.totp_active:
        return "CONFIGURAR_TOTP", "PENDIENTE_CONFIG_TOTP"
    if account.face_enrolled and not account.biometrics_disabled:
        return "FACE", "PENDIENTE_ROSTRO"
    return "TOTP", "PENDIENTE_TOTP"


def _rehash(
    repository: Repository,
    verifier: PasswordVerifier,
    account: Account,
    password: str,
    correlation_id: uuid.UUID,
) -> None:
    """Oportunista: un fallo aquí nunca impide el inicio de sesión."""
    try:
        new_hash = verifier.rehash_if_needed(account.password_hash, password)
        if new_hash is not None:
            repository.update_password_hash(account.user_id, account.password_hash, new_hash)
    except Exception as error:
        log("rehash_failed", correlation_id=correlation_id, error_type=type(error).__name__)


def verify_password(
    repository: Repository,
    verifier: PasswordVerifier,
    *,
    email: str,
    password: str,
    ip: str,
    correlation_id: uuid.UUID,
) -> PendingSession | None:
    account = repository.find_account(email)
    # Siempre una verificación Argon2id, exista o no la cuenta y esté o no bloqueada
    # (AUT-004, AUT-005, AUT-013).
    verdict = verifier.check(account.password_hash if account else verifier.dummy_hash, password)

    locked = bool(account and account.locked_until and account.locked_until > datetime.now(UTC))
    if account and (not account.active or locked):
        result = "BLOQUEADO"
    elif account and verdict is Verdict.MATCH:
        result = "OK"
    else:
        result = "FALLO_CREDENCIAL"
        # Solo una contraseña incorrecta cuenta: un hash inservible no es culpa del usuario.
        if account and verdict is Verdict.MISMATCH:
            locked_until = repository.register_password_failure(
                account.user_id, limit=PASSWORD_FAILURE_LIMIT, lock_for=ACCOUNT_LOCK
            )
            if locked_until is not None:
                result = "BLOQUEADO"

    # Antes de crear la sesión: sin registro del intento no hay sesión (AUT-006).
    repository.record_attempt(
        user_id=account.user_id if account else None,
        factor="PASSWORD",
        result=result,
        ip=ip,
        correlation_id=correlation_id,
    )
    if result != "OK":
        return None

    if account.failed_passwords:
        repository.reset_password_failures(account.user_id)
    _rehash(repository, verifier, account, password, correlation_id)

    next_factor, state = _next_factor(account)
    session_id = repository.create_session(account.user_id, state, ip)
    return PendingSession(account.user_id, session_id, next_factor)
