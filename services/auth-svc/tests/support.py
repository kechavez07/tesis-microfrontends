"""Dobles y utilidades de prueba. Todas las claves se generan en la propia prueba."""

import time
import uuid
from dataclasses import replace
from datetime import UTC, datetime

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

KID = "kid-prueba"
PASSWORD = "contraseña-correcta-de-prueba"
EMAIL = "ana@universidad.test"


def ec_key():
    return ec.generate_private_key(ec.SECP256R1())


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

    def find_account(self, email):
        account = self.accounts.get(email.lower())
        if account is None:
            return None
        return replace(
            account,
            failed_passwords=self.failures.get(account.user_id, account.failed_passwords),
            locked_until=self.locks.get(account.user_id, account.locked_until),
        )

    def register_password_failure(self, user_id, *, limit, lock_for):
        """En la base real es una sola sentencia; devuelve `bloqueada_hasta` si hay bloqueo."""
        account = next(a for a in self.accounts.values() if a.user_id == user_id)
        count = self.failures.get(user_id, account.failed_passwords) + 1
        self.failures[user_id] = count
        now = datetime.now(UTC)
        current = self.locks.get(user_id, account.locked_until)
        if count >= limit and (current is None or current <= now):
            self.locks[user_id] = now + lock_for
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
        self.sessions.append({"id": session_id, "user_id": user_id, "state": state, "ip": ip})
        return session_id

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
