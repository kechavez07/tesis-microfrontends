"""Dobles y utilidades de prueba. Todas las claves se generan en la propia prueba."""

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
        return Profile(self.names[user_id], account.face_enrolled)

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
        return replace(account, locked_until=self.locks.get(user_id, account.locked_until))

    def roles(self, user_id):
        return self.user_roles.get(user_id, [])

    def get_totp(self, user_id):
        return self.totp.get(user_id)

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

    def register_totp_failure(self, user_id, session_id, *, session_limit, account_limit, lock_for):
        """En la base real, una sola sentencia por contador. Devuelve el estado tras el fallo."""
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
        return SimpleNamespace(
            session_failures=self.session_failures[session_id],
            locked_until=locked if locked is not None and locked > now else None,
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
