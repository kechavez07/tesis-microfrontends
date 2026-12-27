"""Primer TOTP del usuario: factor provisional y confirmación (AUT-020..022)."""

import base64
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

import pyotp
from cryptography.hazmat.primitives.asymmetric import ec

from app.assertion import sign_assertion
from app.login import Account
from app.second_factor import (
    AMR,
    SessionRecord,
    TotpCompletion,
    TotpRepository,
    TotpResult,
    reject_code,
)
from app.totp import matching_step

ISSUER = "Plataforma universitaria"
KEY_BYTES = 20  # 160 bits
PENDING_STATE = "PENDIENTE_CONFIG_TOTP"
# Con un TOTP ya activo, estas presesiones no pueden volver a configurarlo (AUT-016).
PRE_SESSION_STATES = (
    "PENDIENTE_CAMBIO_PASSWORD",
    "PENDIENTE_CONFIG_TOTP",
    "PENDIENTE_TOTP",
    "PENDIENTE_ROSTRO",
)


class TotpSetupRepository(TotpRepository, Protocol):
    def replace_provisional_totp(self, user_id: uuid.UUID, key: bytes) -> bool:
        """Guarda la clave cifrada con `activado_en` nulo, sustituyendo una provisional.

        Devuelve `False` (sin escribir) si el factor ya está activado, aunque se haya
        activado entre la comprobación y la escritura.
        """
        ...

    def activate_totp(
        self,
        session_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        step: int,
        ip: str,
        correlation_id: uuid.UUID,
    ) -> TotpCompletion:
        """En una transacción: activa el factor provisional, consume el paso, pasa la sesión
        de `PENDIENTE_CONFIG_TOTP` a `PENDIENTE_ENROLAMIENTO` con `amr = {pwd,otp}` y registra
        el intento. Si algo falla, no se activa nada.
        """
        ...


@dataclass(frozen=True)
class SetupResult:
    otpauth_uri: str | None = None
    forbidden: bool = False
    session_terminated: bool = False


def _usable(
    repository: TotpSetupRepository, user_id: uuid.UUID, session_id: uuid.UUID
) -> tuple[Account, SessionRecord] | None:
    """La cuenta y la sesión del propio usuario; `None` si hay que rechazar sin contar."""
    account = repository.find_account_by_id(user_id)
    session = repository.find_session(session_id)
    if account is None or not account.active or session is None or session.user_id != user_id:
        return None
    return account, session


def _locked(account: Account) -> bool:
    return account.locked_until is not None and account.locked_until > datetime.now(UTC)


def configure_totp(
    repository: TotpSetupRepository, *, user_id: uuid.UUID, session_id: uuid.UUID
) -> SetupResult:
    found = _usable(repository, user_id, session_id)
    if found is None:
        return SetupResult()
    account, session = found
    if _locked(account):
        return SetupResult(session_terminated=True)  # AUT-022
    if account.totp_active and session.state in PRE_SESSION_STATES:
        return SetupResult(forbidden=True)  # AUT-016
    if session.state != PENDING_STATE:
        return SetupResult()

    key = os.urandom(KEY_BYTES)
    if not repository.replace_provisional_totp(user_id, key):
        return SetupResult(forbidden=True)
    totp = pyotp.TOTP(base64.b32encode(key).decode())
    return SetupResult(otpauth_uri=totp.provisioning_uri(name=account.email, issuer_name=ISSUER))


def confirm_totp(
    repository: TotpSetupRepository,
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
            user_id=user_id, factor="TOTP", result=result, ip=ip, correlation_id=correlation_id
        )

    found = _usable(repository, user_id, session_id)
    if found is None or found[1].state != PENDING_STATE:
        return TotpResult()  # no es un intento ni cuenta contra nadie (AUT-006)
    account, _ = found

    if _locked(account):
        record("BLOQUEADO")
        return TotpResult(session_terminated=True)

    factor = repository.get_totp(user_id)
    step = matching_step(factor.secret, code, now) if factor and not factor.active else None
    if step is not None:
        # Se firma antes: si falla, no se activa nada.
        assertion = sign_assertion(
            assertion_key,
            sub=user_id,
            roles=repository.roles(user_id),
            amr=AMR,
            auth_time=int(now),
        )
        completion = repository.activate_totp(
            session_id, user_id=user_id, step=step, ip=ip, correlation_id=correlation_id
        )
        if completion is TotpCompletion.SESSION_CLOSED:
            return TotpResult()
        if completion is TotpCompletion.COMPLETED:
            repository.reset_totp_failures(user_id)
            return TotpResult(assertion=assertion)

    return reject_code(
        repository, user_id=user_id, session_id=session_id, ip=ip, correlation_id=correlation_id
    )
