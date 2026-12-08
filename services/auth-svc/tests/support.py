"""Dobles y utilidades de prueba. Todas las claves se generan en la propia prueba."""

import time
import uuid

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

    def find_account(self, email):
        return self.accounts.get(email.lower())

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
