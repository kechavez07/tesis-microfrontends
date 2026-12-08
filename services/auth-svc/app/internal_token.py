"""Validación del token interno del `bff` (contracts/token-interno/contrato.md)."""

import json
import threading
import time
import urllib.request
from collections.abc import Callable

import jwt

ISSUER = "https://bff.internal"
AUDIENCE = "auth-svc"
MAX_LIFETIME_S = 300
LEEWAY_S = 30

KeyResolver = Callable[[str], object | None]


class InvalidToken(Exception):
    pass


def validate(token: str, key_resolver: KeyResolver) -> dict:
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "ES256" or header.get("typ") != "at+jwt":
            raise InvalidToken
        kid = header.get("kid")
        key = key_resolver(kid) if isinstance(kid, str) else None
        if key is None:
            raise InvalidToken
        claims = jwt.decode(
            token,
            key,
            algorithms=["ES256"],
            audience=AUDIENCE,
            issuer=ISSUER,
            leeway=LEEWAY_S,
            options={"require": ["iss", "sub", "aud", "exp", "iat", "jti"]},
        )
    except jwt.PyJWTError:
        raise InvalidToken from None
    # PyJWT acepta tiempos escritos como texto; aquí deben ser números.
    if not all(isinstance(claims[name], int | float) for name in ("iat", "exp")):
        raise InvalidToken
    # `aud` es un solo valor; PyJWT aceptaría una lista que lo contenga.
    if claims["aud"] != AUDIENCE or claims["exp"] - claims["iat"] > MAX_LIFETIME_S:
        raise InvalidToken
    if claims["iat"] > time.time() + LEEWAY_S:
        raise InvalidToken
    return claims


def is_password_call(claims: dict) -> bool:
    """TOK-016: en `POST /password` aún no hay usuario."""
    return claims["sub"] == "bff" and claims.get("roles") == [] and "amr" not in claims


def parse_jwks(document: dict) -> dict:
    return {
        jwk["kid"]: jwt.PyJWK(jwk, algorithm="ES256").key
        for jwk in document["keys"]
        if jwk.get("kty") == "EC" and jwk.get("crv") == "P-256" and jwk.get("kid")
    }


def fetch_jwks(url: str) -> dict:
    # El esquema http/https se valida al cargar la configuración.
    with urllib.request.urlopen(url, timeout=3) as response:  # noqa: S310
        return parse_jwks(json.load(response))


class JwksCache:
    """Descarga solo ante un `kid` desconocido y con límite de frecuencia (TOK-006)."""

    def __init__(
        self,
        fetch: Callable[[], dict],
        *,
        min_interval_s: float = 10,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._min_interval_s = min_interval_s
        self._clock = clock
        self._keys: dict = {}
        self._last_download: float | None = None
        self._lock = threading.Lock()

    def get(self, kid: str) -> object | None:
        with self._lock:
            if kid not in self._keys and self._may_download():
                self._last_download = self._clock()
                try:
                    self._keys = self._fetch()
                except Exception:  # fallo cerrado: se conserva la caché y el kid sigue sin existir
                    return None
            return self._keys.get(kid)

    def _may_download(self) -> bool:
        return (
            self._last_download is None
            or self._clock() - self._last_download >= self._min_interval_s
        )
