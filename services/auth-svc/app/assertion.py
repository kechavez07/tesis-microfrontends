"""Aserción de autenticación hacia el `bff` (ADR-0012)."""

import time
import uuid

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

LIFETIME_S = 60
ALLOWED_AMR = (["pwd", "face"], ["pwd", "otp"])


def sign_assertion(
    key: ec.EllipticCurvePrivateKey,
    *,
    sub: uuid.UUID,
    roles: list[str],
    amr: list[str],
    auth_time: int,
) -> str:
    if amr not in ALLOWED_AMR:
        raise ValueError("amr sin dos factores válidos")
    now = int(time.time())
    claims = {
        "iss": "auth-svc",
        "aud": "bff",
        "sub": str(sub),
        "roles": roles,
        "amr": amr,
        "auth_time": auth_time,
        "iat": now,
        "exp": now + LIFETIME_S,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(claims, key, algorithm="ES256", headers={"typ": "auth-assertion+jwt"})
