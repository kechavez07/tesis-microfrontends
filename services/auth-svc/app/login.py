"""Primer factor (diagrama 3): decide en el servidor y no otorga acceso a datos."""

import uuid
from dataclasses import dataclass
from typing import Protocol

from app.passwords import PasswordVerifier


@dataclass(frozen=True)
class Account:
    user_id: uuid.UUID
    password_hash: str
    active: bool
    face_enrolled: bool
    biometrics_disabled: bool


@dataclass(frozen=True)
class PendingSession:
    user_id: uuid.UUID
    session_id: uuid.UUID
    next_factor: str


class Repository(Protocol):
    def find_account(self, email: str) -> Account | None: ...

    def create_session(self, user_id: uuid.UUID, state: str, ip: str) -> uuid.UUID: ...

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
    # Siempre una verificación Argon2id, exista o no la cuenta (AUT-004, AUT-005).
    matches = verifier.verify(account.password_hash if account else verifier.dummy_hash, password)

    if account and not account.active:
        result = "BLOQUEADO"
    elif account and matches:
        result = "OK"
    else:
        result = "FALLO_CREDENCIAL"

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

    use_face = account.face_enrolled and not account.biometrics_disabled
    next_factor, state = ("FACE", "PENDIENTE_ROSTRO") if use_face else ("TOTP", "PENDIENTE_TOTP")
    session_id = repository.create_session(account.user_id, state, ip)
    return PendingSession(account.user_id, session_id, next_factor)
