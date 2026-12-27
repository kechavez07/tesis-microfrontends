"""Segundo factor facial y enrolamiento: `bio-svc` compara y aquí se decide (R7, D9, D11)."""

import uuid
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from cryptography.hazmat.primitives.asymmetric import ec

from app.assertion import sign_assertion
from app.bio_client import Capture, Decision, InvalidChallenge
from app.consent import FINISHED_STATES
from app.login import Account
from app.logs import log
from app.second_factor import SessionRecord

CONSECUTIVE_LIMIT = 5
ACCUMULATED_LIMIT = 50
FACE_LOCK = timedelta(seconds=30)
AMR = ["pwd", "face"]
ENROLMENT_STATES = ("PENDIENTE_ENROLAMIENTO", "ACTIVA")


class FaceRejected(Exception):
    """Respuesta de rechazo con cuerpo genérico (R14)."""

    def __init__(self, status: int, code: str, **extra: object) -> None:
        super().__init__(code)
        self.status = status
        self.body = {"error": code, **extra}


def _unauthorized() -> FaceRejected:
    return FaceRejected(401, "no_autorizado")


def _forbidden() -> FaceRejected:
    return FaceRejected(403, "prohibido")


def _not_verified(**extra: object) -> FaceRejected:
    return FaceRejected(401, "verificacion_no_superada", **extra)


class FaceRepository(Protocol):
    def find_session(self, session_id: uuid.UUID) -> SessionRecord | None: ...

    def find_account_by_id(self, user_id: uuid.UUID) -> Account | None: ...

    def roles(self, user_id: uuid.UUID) -> list[str]: ...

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

    def face_lock_seconds(self, user_id: uuid.UUID) -> int | None:
        """Segundos que faltan para `bloqueado_hasta`, según el reloj de la base; `None` si no."""
        ...

    def register_face_failure(
        self,
        user_id: uuid.UUID,
        *,
        result: str,
        score: float | None,
        consecutive_limit: int,
        accumulated_limit: int,
        lock_for: timedelta,
        ip: str,
        correlation_id: uuid.UUID,
    ) -> bool:
        """En una transacción: contadores, bloqueo, intento `FACE` y, al llegar al límite
        acumulado, `biometria_deshabilitada` con su auditoría. `True` si está deshabilitada."""
        ...

    def complete_face_success(
        self,
        session_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        amr: list[str],
        score: float | None,
        ip: str,
        correlation_id: uuid.UUID,
    ) -> bool:
        """En una transacción: presesión a `ACTIVA`, consecutivos a 0 e intento `OK`. `False`, sin
        escribir nada, si entretanto se cerró, se bloqueó o se revocó el consentimiento."""
        ...

    def pending_deletion_before(self, user_id: uuid.UUID) -> datetime | None:
        """`revocado_en` más reciente sin `suprimida_en`."""
        ...

    def mark_template_deleted(
        self, user_id: uuid.UUID, *, revoked_at: datetime, correlation_id: uuid.UUID
    ) -> None: ...

    def hold_consent(self, user_id: uuid.UUID) -> AbstractContextManager[bool]:
        """Retiene el consentimiento vigente mientras dura el bloque: una revocación espera a que
        termine. Entrega `False` si no hay ninguno."""
        ...

    def complete_enrollment(
        self, session_id: uuid.UUID, *, user_id: uuid.UUID, correlation_id: uuid.UUID
    ) -> bool:
        """En una transacción: `rostro_enrolado`, sesión a `ACTIVA` y `ENROLAMIENTO_OK`. `False`
        si la sesión o el consentimiento ya no valen."""
        ...


class BioService(Protocol):
    def create_challenge(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        purpose: str,
        token: str,
        correlation_id: uuid.UUID,
    ) -> dict: ...

    def verify(self, capture: Capture, *, token: str, correlation_id: uuid.UUID) -> Decision: ...

    def enroll(self, capture: Capture, *, token: str, correlation_id: uuid.UUID) -> str | None: ...

    def delete_templates(
        self, user_id: uuid.UUID, *, before: datetime, token: str, correlation_id: uuid.UUID
    ) -> bool: ...


@dataclass(frozen=True)
class FaceService:
    repository: FaceRepository
    bio: BioService

    # --- Login -------------------------------------------------------------------------------

    def _login_account(self, user_id: uuid.UUID, session_id: uuid.UUID) -> Account:
        """Presesión propia en `PENDIENTE_ROSTRO` con consentimiento vigente; fallo cerrado."""
        session = self.repository.find_session(session_id)
        account = self.repository.find_account_by_id(user_id)
        if (
            account is None
            or not account.active
            or session is None
            or session.user_id != user_id
            or session.state != "PENDIENTE_ROSTRO"
        ):
            raise _unauthorized()
        if not account.consent_active:  # antes de tocar `bio-svc` (BIO-028)
            raise _forbidden()
        if not account.face_enrolled or account.biometrics_disabled:
            raise _unauthorized()
        return account

    def _require_unlocked(self, user_id: uuid.UUID) -> None:
        remaining = self.repository.face_lock_seconds(user_id)
        if remaining is not None:
            raise FaceRejected(429, "bloqueado", reintentar_en_s=remaining)

    def login_challenge(
        self, user_id: uuid.UUID, session_id: uuid.UUID, *, token: str, correlation_id: uuid.UUID
    ) -> dict:
        self._login_account(user_id, session_id)
        self._require_unlocked(user_id)
        return self.bio.create_challenge(
            user_id, session_id, purpose="LOGIN", token=token, correlation_id=correlation_id
        )

    def verify(
        self,
        capture: Capture,
        *,
        ip: str,
        token: str,
        correlation_id: uuid.UUID,
        now: float,
        assertion_key: ec.EllipticCurvePrivateKey,
    ) -> str:
        """La aserción `amr = ["pwd","face"]`, o `FaceRejected`."""
        user_id = capture.user_id
        self._login_account(user_id, capture.session_id)
        try:
            self._require_unlocked(user_id)
        except FaceRejected:
            self.repository.record_attempt(
                user_id=user_id,
                factor="FACE",
                result="BLOQUEADO",
                ip=ip,
                correlation_id=correlation_id,
            )
            raise

        def fail(result: str, score: float | None = None) -> bool:
            return self.repository.register_face_failure(
                user_id,
                result=result,
                score=score,
                consecutive_limit=CONSECUTIVE_LIMIT,
                accumulated_limit=ACCUMULATED_LIMIT,
                lock_for=FACE_LOCK,
                ip=ip,
                correlation_id=correlation_id,
            )

        try:
            decision = self.bio.verify(capture, token=token, correlation_id=correlation_id)
        except InvalidChallenge:
            fail("NONCE_INVALIDO")  # BIO-002
            raise

        if not (decision.pad_ok and decision.reto_ok and decision.match):
            compared = decision.pad_ok and decision.reto_ok
            disabled = fail("FALLO_MATCH" if compared else "FALLO_PAD", decision.score)
            raise _not_verified(**({"siguiente_factor": "TOTP"} if disabled else {}))

        # Se firma antes: si falla, no se escribe nada.
        assertion = sign_assertion(
            assertion_key,
            sub=user_id,
            roles=self.repository.roles(user_id),
            amr=AMR,
            auth_time=int(now),
        )
        if not self.repository.complete_face_success(
            capture.session_id,
            user_id=user_id,
            amr=AMR,
            score=decision.score,
            ip=ip,
            correlation_id=correlation_id,
        ):
            raise _not_verified()
        return assertion

    # --- Enrolamiento ------------------------------------------------------------------------

    def _require_enrolment(self, user_id: uuid.UUID, session_id: uuid.UUID, amr: list[str]) -> None:
        """`pwd` + `otp`, sesión propia viva y consentimiento vigente (BIO-012, 020, 021)."""
        session = self.repository.find_session(session_id)
        account = self.repository.find_account_by_id(user_id)
        if (
            account is None
            or not account.active
            or session is None
            or session.user_id != user_id
            or session.state in FINISHED_STATES
        ):
            raise _unauthorized()
        if "otp" not in amr or session.state not in ENROLMENT_STATES or not account.consent_active:
            raise _forbidden()

    def _delete(self, user_id, before: datetime, token: str, correlation_id) -> bool:
        try:
            return self.bio.delete_templates(
                user_id, before=before, token=token, correlation_id=correlation_id
            )
        except Exception as error:
            log(
                "supresion_pendiente",
                correlation_id=correlation_id,
                error_type=type(error).__name__,
            )
            return False

    def enrolment_challenge(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        amr: list[str],
        token: str,
        correlation_id: uuid.UUID,
    ) -> dict:
        self._require_enrolment(user_id, session_id, amr)
        revoked_at = self.repository.pending_deletion_before(user_id)
        if revoked_at is not None:  # BIO-026: sin suprimir la anterior no hay reto
            if not self._delete(user_id, revoked_at, token, correlation_id):
                raise FaceRejected(503, "intente_mas_tarde")
            self.repository.mark_template_deleted(
                user_id, revoked_at=revoked_at, correlation_id=correlation_id
            )
        return self.bio.create_challenge(
            user_id,
            session_id,
            purpose="ENROLAMIENTO",
            token=token,
            correlation_id=correlation_id,
        )

    def enroll(
        self,
        capture: Capture,
        *,
        amr: list[str],
        token: str,
        correlation_id: uuid.UUID,
    ) -> None:
        user_id = capture.user_id
        self._require_enrolment(user_id, capture.session_id, amr)
        # La plantilla se crea con el consentimiento retenido: así `revocado_en` es siempre
        # posterior a ella y la supresión de una revocación simultánea la alcanza (BIO-026).
        with self.repository.hold_consent(user_id) as consented:
            if not consented:
                raise _forbidden()
            reason = self.bio.enroll(capture, token=token, correlation_id=correlation_id)
            completed = reason is None and self.repository.complete_enrollment(
                capture.session_id, user_id=user_id, correlation_id=correlation_id
            )
        if reason is not None:
            self.repository.record_audit(
                correlation_id=correlation_id,
                action="ENROLAMIENTO",
                resource=f"usuario/{user_id}",
                result=reason,
            )
            raise FaceRejected(422, "enrolamiento_no_superado")
        if not completed:  # la sesión se cerró entretanto
            raise _forbidden()
