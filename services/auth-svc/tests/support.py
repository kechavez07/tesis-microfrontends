"""Dobles y utilidades de prueba. Todas las claves se generan en la propia prueba."""

import contextlib
import hmac
import struct
import time
import uuid
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.profile import Profile
from app.second_factor import TotpCompletion

KID = "kid-prueba"
PASSWORD = "contraseña-correcta-de-prueba"
EMAIL = "ana@universidad.test"


TOTP_SECRET = b"12345678901234567890"  # secreto ficticio de la RFC 6238
TOTP_STEP_S = 30
NOW = 1_700_000_010.0  # reloj fijo de las pruebas de TOTP: sin pruebas que dependan del borde


def ec_key():
    return ec.generate_private_key(ec.SECP256R1())


def totp_step(*, offset=0, at=NOW):
    return int(at // TOTP_STEP_S) + offset


def totp_code(secret=TOTP_SECRET, *, offset=0, at=NOW):
    """RFC 6238 (HMAC-SHA1, 6 dígitos) con la biblioteca estándar: la prueba no usa el código."""
    digest = hmac.new(secret, struct.pack(">Q", totp_step(offset=offset, at=at)), "sha1").digest()
    start = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[start : start + 4])[0] & 0x7FFFFFFF
    return f"{value % 10**6:06d}"


def private_pem(key) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def internal_token(key, *, kid=KID, typ="at+jwt", algorithm="ES256", lifetime=60, **overrides):
    now = int(time.time())
    claims = {
        "iss": "https://bff.internal",
        "sub": "bff",
        "aud": "auth-svc",
        "roles": [],
        "iat": now,
        "exp": now + lifetime,
        "jti": str(uuid.uuid4()),
    }
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm=algorithm, headers={"typ": typ, "kid": kid})


class FakeRepository:
    def __init__(self):
        self.accounts = {}
        self.sessions = []
        self.attempts = []
        self.audit = []
        self.alive = True
        self.failures = {}  # user_id -> fallos de contraseña acumulados
        self.locks = {}  # user_id -> cuenta_bloqueada_hasta
        self.rehashed = []  # (user_id, hash_anterior, hash_nuevo)
        self.fail_rehash = False
        self.totp = {}  # user_id -> SimpleNamespace(secret, active, last_step)
        self.totp_failures = {}  # user_id -> fallos de TOTP acumulados en la cuenta
        self.session_failures = {}  # session_id -> fallos de TOTP de la presesión
        self.user_roles = {}  # user_id -> roles
        self.names = {}  # user_id -> nombre completo
        self.consents = []  # consentimiento_biometrico: dicts con user_id, version, ...
        self.face_failures = {}  # user_id -> (consecutivos, acumulados)
        self.face_locks = {}  # user_id -> segundos que quedan de `bloqueado_hasta`
        self.consent_held = False

    def face_lock_seconds(self, user_id):
        return self.face_locks.get(user_id)

    def register_face_failure(
        self,
        user_id,
        *,
        result,
        score,
        consecutive_limit,
        accumulated_limit,
        lock_for,
        ip,
        correlation_id,
    ):
        """En la base real, contadores, intento y auditoría en una transacción."""
        consecutive, total = self.face_failures.get(user_id, (0, 0))
        consecutive, total = consecutive + 1, total + 1
        if consecutive >= consecutive_limit:
            consecutive = 0
            self.face_locks[user_id] = int(lock_for.total_seconds())
        self.face_failures[user_id] = (consecutive, total)
        disabled = total >= accumulated_limit
        if disabled and not self.find_account_by_id(user_id).biometrics_disabled:
            self._update_account(user_id, biometrics_disabled=True)
            self.audit.append(
                (correlation_id, "BIOMETRIA_DESHABILITADA", f"usuario/{user_id}", "OK")
            )
        self._append_attempt(
            user_id=user_id,
            factor="FACE",
            result=result,
            ip=ip,
            correlation_id=correlation_id,
        )
        self.attempts[-1]["score"] = score
        return disabled

    def complete_face_success(self, session_id, *, user_id, amr, score, ip, correlation_id):
        session = self.session(session_id)
        account = self.find_account_by_id(user_id)
        if (
            session["state"] != "PENDIENTE_ROSTRO"
            or user_id in self.face_locks
            or account.biometrics_disabled
            or not account.consent_active
        ):
            return False
        session["state"], session["amr"] = "ACTIVA", amr
        _, total = self.face_failures.get(user_id, (0, 0))
        self.face_failures[user_id] = (0, total)
        self._append_attempt(
            user_id=user_id, factor="FACE", result="OK", ip=ip, correlation_id=correlation_id
        )
        self.attempts[-1]["score"] = score
        return True

    def pending_deletion_before(self, user_id):
        revoked = [
            c["revoked_at"]
            for c in self.consents
            if c["user_id"] == user_id and c["revoked_at"] is not None and c["deleted_at"] is None
        ]
        return max(revoked, default=None)

    @contextlib.contextmanager
    def hold_consent(self, user_id):
        self.consent_held = True
        try:
            yield self.find_account_by_id(user_id).consent_active
        finally:
            self.consent_held = False

    def complete_enrollment(self, session_id, *, user_id, correlation_id):
        session = self.session(session_id)
        account = self.find_account_by_id(user_id)
        if (
            session["state"] not in ("PENDIENTE_ENROLAMIENTO", "ACTIVA")
            or not account.consent_active
        ):
            return False
        session["state"] = "ACTIVA"
        self._update_account(user_id, face_enrolled=True)
        self.audit.append((correlation_id, "ENROLAMIENTO_OK", f"usuario/{user_id}", "OK"))
        return True

    def find_account(self, email):
        account = self.accounts.get(email.lower())
        if account is None:
            return None
        return replace(
            account,
            failed_passwords=self.failures.get(account.user_id, account.failed_passwords),
            locked_until=self.locks.get(account.user_id, account.locked_until),
        )

    def find_profile(self, user_id):
        account = self.find_account_by_id(user_id)
        if account is None:
            return None
        return Profile(self.names[user_id], account.face_enrolled, account.consent_active)

    def register_password_failure(self, user_id, *, limit, lock_for):
        """En la base real es una sola sentencia; devuelve `bloqueada_hasta` si hay bloqueo."""
        account = next(a for a in self.accounts.values() if a.user_id == user_id)
        count = self.failures.get(user_id, account.failed_passwords) + 1
        self.failures[user_id] = count
        now = datetime.now(UTC)
        current = self.locks.get(user_id, account.locked_until)
        if count >= limit and (current is None or current <= now):
            self.locks[user_id] = now + lock_for
            self.failures[user_id] = 0  # al bloquear el contador se reinicia (ADR-0018)
        locked = self.locks.get(user_id)
        return locked if locked is not None and locked > now else None

    def reset_password_failures(self, user_id):
        self.failures[user_id] = 0

    def update_password_hash(self, user_id, old_hash, new_hash):
        if self.fail_rehash:
            raise ConnectionError("db.interna:5432 sin respuesta")
        self.rehashed.append((user_id, old_hash, new_hash))

    def create_session(self, user_id, state, ip):
        session_id = uuid.uuid4()
        self.sessions.append(
            {"id": session_id, "user_id": user_id, "state": state, "ip": ip, "amr": []}
        )
        return session_id

    def complete_password_change(self, user_id, session_id, *, old_hash, new_hash, next_state):
        """En la base real, una sola transacción: compara el hash, cambia y revoca las demás."""
        email, account = next((e, a) for e, a in self.accounts.items() if a.user_id == user_id)
        session = self.session(session_id)
        if account.password_hash != old_hash or session["state"] != "PENDIENTE_CAMBIO_PASSWORD":
            return False
        self.accounts[email] = replace(account, password_hash=new_hash, must_change_password=False)
        self.failures[user_id] = 0
        session["state"] = next_state
        for other in self.sessions:
            if (
                other is not session
                and other["user_id"] == user_id
                and other["state"] not in ("EXPIRADA", "REVOCADA")
            ):
                other["state"] = "REVOCADA"
                other["reason"] = "CAMBIO_PASSWORD"
        return True

    def revoke_session(self, user_id, session_id, *, reason):
        """`False` si no existe o es ajena; una ya revocada no se reescribe."""
        found = next(
            (s for s in self.sessions if s["id"] == session_id and s["user_id"] == user_id), None
        )
        if found is None:
            return False
        if found["state"] != "REVOCADA":
            found.update(state="REVOCADA", reason=reason, revoked_at=datetime.now(UTC))
        return True

    # --- TOTP: lo que el servicio necesita del repositorio (los secretos llegan ya descifrados) ---

    def session(self, session_id):
        return next(s for s in self.sessions if s["id"] == session_id)

    def find_session(self, session_id):
        found = next((s for s in self.sessions if s["id"] == session_id), None)
        if found is None:
            return None
        return SimpleNamespace(id=found["id"], user_id=found["user_id"], state=found["state"])

    def find_account_by_id(self, user_id):
        account = next((a for a in self.accounts.values() if a.user_id == user_id), None)
        if account is None:
            return None
        email = next(e for e, a in self.accounts.items() if a.user_id == user_id)
        return replace(
            account,
            email=email,
            failed_passwords=self.failures.get(user_id, account.failed_passwords),
            locked_until=self.locks.get(user_id, account.locked_until),
        )

    def roles(self, user_id):
        return self.user_roles.get(user_id, [])

    def get_totp(self, user_id):
        return self.totp.get(user_id)

    def _update_account(self, user_id, **fields):
        email, account = next((e, a) for e, a in self.accounts.items() if a.user_id == user_id)
        self.accounts[email] = replace(account, **fields)

    def grant_consent(self, user_id, *, version, ip, evidence_hash, granted_at):
        """Sin duplicar: con consentimiento vigente de esa versión no inserta otra fila."""
        if any(
            c["user_id"] == user_id and c["version"] == version and c["revoked_at"] is None
            for c in self.consents
        ):
            return
        self.consents.append(
            {
                "user_id": user_id,
                "version": version,
                "ip": ip,
                "granted_at": granted_at,
                "evidence_hash": evidence_hash,
                "revoked_at": None,
                "deleted_at": None,
            }
        )
        self._update_account(user_id, consent_active=True)

    def revoke_consent(self, user_id, *, correlation_id):
        """En la base real, una sola transacción."""
        now = datetime.now(UTC)
        rows = [c for c in self.consents if c["user_id"] == user_id]
        for row in rows:
            if row["revoked_at"] is None:
                row["revoked_at"] = now
        self._update_account(user_id, face_enrolled=False, consent_active=False)
        for other in self.sessions:
            if other["user_id"] == user_id and other["state"] not in ("EXPIRADA", "REVOCADA"):
                other["state"], other["reason"] = "REVOCADA", "REVOCACION_CONSENTIMIENTO"
        self.audit.append((correlation_id, "REVOCACION_CONSENTIMIENTO", f"usuario/{user_id}", "OK"))
        return SimpleNamespace(
            revoked_at=max((c["revoked_at"] for c in rows), default=now),
            deletion_pending=any(c["deleted_at"] is None for c in rows) if rows else True,
        )

    def mark_template_deleted(self, user_id, *, revoked_at, correlation_id):
        for row in self.consents:
            if row["user_id"] == user_id and row["deleted_at"] is None:
                row["deleted_at"] = datetime.now(UTC)
        self.audit.append((correlation_id, "SUPRESION_PLANTILLA", f"usuario/{user_id}", "OK"))

    def pending_deletions(self):
        return list(
            dict.fromkeys(
                c["user_id"]
                for c in self.consents
                if c["revoked_at"] is not None and c["deleted_at"] is None
            )
        )

    def complete_pending_deletion(self, user_id, attempt, *, correlation_id):
        """En la base real, filas bloqueadas y una sola transacción."""
        revoked = [
            c["revoked_at"]
            for c in self.consents
            if c["user_id"] == user_id and c["revoked_at"] is not None and c["deleted_at"] is None
        ]
        if revoked and attempt(max(revoked)):
            self.mark_template_deleted(
                user_id, revoked_at=max(revoked), correlation_id=correlation_id
            )

    def replace_provisional_totp(self, user_id, secret):
        """Solo sustituye un secreto sin activar; en la base real, una sola sentencia."""
        current = self.totp.get(user_id)
        if current is not None and current.active:
            return False
        self.totp[user_id] = SimpleNamespace(secret=secret, active=False, last_step=None)
        return True

    def activate_totp(self, session_id, *, user_id, step, ip, correlation_id):
        """En la base real, una sola transacción: activa, consume el paso y mueve la sesión."""
        session = self.session(session_id)
        if session["state"] != "PENDIENTE_CONFIG_TOTP":
            return TotpCompletion.SESSION_CLOSED
        factor = self.totp.get(user_id)
        locked = self.locks.get(user_id)
        if factor is None or factor.active or (locked is not None and locked > datetime.now(UTC)):
            return TotpCompletion.STEP_REJECTED
        factor.active, factor.last_step = True, step
        session["state"], session["amr"] = "PENDIENTE_ENROLAMIENTO", ["pwd", "otp"]
        email, account = next((e, a) for e, a in self.accounts.items() if a.user_id == user_id)
        self.accounts[email] = replace(account, totp_active=True)
        self.record_attempt(
            user_id=user_id, factor="TOTP", result="OK", ip=ip, correlation_id=correlation_id
        )
        return TotpCompletion.COMPLETED

    def _consume_totp_step(self, user_id, step):
        """Comparar y cambiar: un paso solo se acepta si es posterior al último usado."""
        factor = self.totp[user_id]
        locked = self.locks.get(user_id)
        if locked is not None and locked > datetime.now(UTC):
            return False
        if factor.last_step is not None and step <= factor.last_step:
            return False
        factor.last_step = step
        return True

    def register_totp_failure(
        self, user_id, session_id, *, session_limit, account_limit, lock_for, ip, correlation_id
    ):
        """En la base real, contadores e intento en una transacción. Devuelve el estado."""
        self.session_failures[session_id] = self.session_failures.get(session_id, 0) + 1
        self.totp_failures[user_id] = self.totp_failures.get(user_id, 0) + 1
        if self.session_failures[session_id] >= session_limit:
            self.session(session_id)["state"] = "REVOCADA"
        now = datetime.now(UTC)
        current = self.locks.get(user_id)
        if self.totp_failures[user_id] >= account_limit and (current is None or current <= now):
            self.locks[user_id] = now + lock_for
            self.totp_failures[user_id] = 0  # igual que con la contraseña
        locked = self.locks.get(user_id)
        locked_until = locked if locked is not None and locked > now else None
        self._append_attempt(
            user_id=user_id,
            factor="TOTP",
            result="BLOQUEADO" if locked_until is not None else "FALLO_CREDENCIAL",
            ip=ip,
            correlation_id=correlation_id,
        )
        return SimpleNamespace(
            session_failures=self.session_failures[session_id], locked_until=locked_until
        )

    def reset_totp_failures(self, user_id):
        self.totp_failures[user_id] = 0

    def complete_totp_success(self, session_id, *, user_id, step, state, amr, ip, correlation_id):
        """En la base real, una sola transacción."""
        if not self._consume_totp_step(user_id, step):
            return TotpCompletion.STEP_REJECTED
        session = self.session(session_id)
        completed = session["state"] in ("PENDIENTE_TOTP", "PENDIENTE_ROSTRO")
        if completed:
            session["state"] = state
            session["amr"] = amr
        self.record_attempt(
            user_id=user_id,
            factor="TOTP",
            result="OK" if completed else "FALLO_CREDENCIAL",
            ip=ip,
            correlation_id=correlation_id,
        )
        return TotpCompletion.COMPLETED if completed else TotpCompletion.SESSION_CLOSED

    def record_attempt(self, *, user_id, factor, result, ip, correlation_id):
        self._append_attempt(
            user_id=user_id, factor=factor, result=result, ip=ip, correlation_id=correlation_id
        )

    def _append_attempt(self, *, user_id, factor, result, ip, correlation_id):
        self.attempts.append(
            {
                "user_id": user_id,
                "factor": factor,
                "result": result,
                "ip": ip,
                "correlation_id": correlation_id,
            }
        )

    def record_audit(self, *, correlation_id, action, resource, result):
        self.audit.append((correlation_id, action, resource, result))

    def ping(self):
        if not self.alive:
            raise ConnectionError("db.interna:5432 sin respuesta")


class FakeBio:
    """`bio-svc` en la prueba: registra las llamadas y devuelve lo que la prueba le ponga."""

    def __init__(self):
        self.calls = []  # supresiones
        self.ok = True
        self.error = None
        self.challenge = {
            "challenge_id": str(uuid.uuid4()),
            "nonce": "r" * 32,
            "instruccion": "Parpadee dos veces",
            "expira_en": "2026-01-01T00:01:00Z",
        }
        self.challenges = []
        self.verifications = []
        self.enrollments = []
        self.decision = None
        self.rejection = None  # `motivo` del 422 de `/enrolamientos`
        self.on_enroll = None

    def _fail(self):
        if self.error is not None:
            raise self.error

    def create_challenge(self, user_id, session_id, *, purpose, token, correlation_id):
        self._fail()
        self.challenges.append((user_id, session_id, purpose, token))
        return dict(self.challenge)

    def verify(self, capture, *, token, correlation_id):
        self._fail()
        self.verifications.append((capture, token))
        return self.decision

    def enroll(self, capture, *, token, correlation_id):
        self._fail()
        self.enrollments.append((capture, token))
        if self.on_enroll is not None:
            self.on_enroll()
        return self.rejection

    def delete_templates(self, user_id, *, before, token, correlation_id):
        self.calls.append(
            {"user_id": user_id, "before": before, "token": token, "correlation_id": correlation_id}
        )
        if self.error is not None:
            raise self.error
        return self.ok
