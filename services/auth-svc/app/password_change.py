"""Cambio de la contraseña temporal del primer ingreso (AUT-016..018)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from app.login import ACCOUNT_LOCK, PASSWORD_FAILURE_LIMIT, Account
from app.passwords import PasswordVerifier, Verdict
from app.second_factor import SessionRecord

PENDING_STATE = "PENDIENTE_CAMBIO_PASSWORD"


@dataclass(frozen=True)
class PasswordChangeResult:
    next_factor: str | None = None  # `None`: rechazada (401)
    session_terminated: bool = False


class PasswordChangeRepository(Protocol):
    def find_session(self, session_id: uuid.UUID) -> SessionRecord | None: ...

    def find_account_by_id(self, user_id: uuid.UUID) -> Account | None: ...

    def register_password_failure(
        self, user_id: uuid.UUID, *, limit: int, lock_for
    ) -> datetime | None:
        """Suma un fallo y, al llegar a `limit`, bloquea; devuelve `cuenta_bloqueada_hasta`."""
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

    def complete_password_change(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        old_hash: str,
        new_hash: str,
        next_state: str,
    ) -> bool:
        """En una transacción: cambia el hash solo si sigue siendo `old_hash`, quita
        `debe_cambiar`, pone `fallos_password = 0`, mueve la sesión desde
        `PENDIENTE_CAMBIO_PASSWORD` y revoca las demás sesiones del usuario.

        Devuelve `False` (sin cambiar nada) si el hash o la sesión ya no son los esperados.
        """
        ...


def change_password(
    repository: PasswordChangeRepository,
    verifier: PasswordVerifier,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    current: str,
    new: str,
    ip: str,
    correlation_id: uuid.UUID,
) -> PasswordChangeResult:
    account = repository.find_account_by_id(user_id)
    session = repository.find_session(session_id)
    # Siempre una verificación Argon2id: la respuesta no depende de que la sesión sea válida.
    verdict = verifier.check(account.password_hash if account else verifier.dummy_hash, current)
    if (
        account is None
        or not account.active
        or session is None
        or session.user_id != user_id
        or session.state != PENDING_STATE
    ):
        # Rechazada antes de evaluar la contraseña: no es un intento y no cuenta (AUT-006).
        return PasswordChangeResult()

    def record(result: str) -> None:
        repository.record_attempt(
            user_id=user_id, factor="PASSWORD", result=result, ip=ip, correlation_id=correlation_id
        )

    if account.locked_until is not None and account.locked_until > datetime.now(UTC):
        record("BLOQUEADO")  # aunque la actual sea correcta (AUT-018)
        return PasswordChangeResult(session_terminated=True)

    if verdict is not Verdict.MATCH:
        # Un hash inservible no es culpa del usuario: se rechaza sin contar (como `/password`).
        if verdict is not Verdict.MISMATCH:
            record("FALLO_CREDENCIAL")
            return PasswordChangeResult()
        locked_until = repository.register_password_failure(
            user_id, limit=PASSWORD_FAILURE_LIMIT, lock_for=ACCOUNT_LOCK
        )
        record("BLOQUEADO" if locked_until is not None else "FALLO_CREDENCIAL")
        return PasswordChangeResult(session_terminated=locked_until is not None)

    next_factor, next_state = (
        ("TOTP", "PENDIENTE_TOTP")
        if account.totp_active
        else ("CONFIGURAR_TOTP", "PENDIENTE_CONFIG_TOTP")
    )
    record("OK")
    changed = repository.complete_password_change(
        user_id,
        session_id,
        old_hash=account.password_hash,
        new_hash=verifier.hash(new),
        next_state=next_state,
    )
    return PasswordChangeResult(next_factor=next_factor) if changed else PasswordChangeResult()
