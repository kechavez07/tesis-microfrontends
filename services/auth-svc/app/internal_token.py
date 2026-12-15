"""Validación del token interno del `bff` (contracts/token-interno/contrato.md)."""

import json
import threading
import time
import urllib.request
import uuid
from collections.abc import Callable

import jwt

ISSUER = "https://bff.internal"
AUDIENCE = "auth-svc"
MAX_LIFETIME_S = 300
LEEWAY_S = 30
FETCH_TIMEOUT_S = 3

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
    return (
        claims["sub"] == "bff"
        and claims.get("roles") == []
        and "amr" not in claims
        and "act" not in claims  # solo administración admite un token intercambiado (TOK-020)
    )


def presession_subject(claims: dict) -> uuid.UUID:
    """Presesión: `sub` es el `usuario_ref`, sin roles ni `amr` (contrato, «Autenticación»)."""
    if claims.get("roles") != [] or "amr" in claims or "act" in claims:
        raise InvalidToken
    return _user_subject(claims)


def session_subject(claims: dict) -> uuid.UUID:
    """Sesión activa: `sub` de usuario y dos factores en `amr`."""
    if claims.get("amr") not in (["pwd", "face"], ["pwd", "otp"]):
        raise InvalidToken
    return _user_subject(claims)


def own_session_subject(claims: dict) -> uuid.UUID:
    """La sesión del propio usuario: un token intercambiado (`act`) solo vale en administración."""
    if "act" in claims:
        raise InvalidToken
    return session_subject(claims)


def is_admin_actor(claims: dict) -> bool:
    """TOK-020: un administrador que actúa a través de `admin-svc`."""
    roles = claims.get("roles")
    return (
        isinstance(roles, list) and "ADMIN" in roles and claims.get("act") == {"sub": "admin-svc"}
    )


def _user_subject(claims: dict) -> uuid.UUID:
    try:
        subject = uuid.UUID(str(claims["sub"]))
    except ValueError:
        raise InvalidToken from None
    if str(subject) != claims["sub"]:  # solo la forma canónica
        raise InvalidToken
    return subject


def parse_jwks(document: dict) -> dict:
    return {
        jwk["kid"]: jwt.PyJWK(jwk, algorithm="ES256").key
        for jwk in document["keys"]
        if jwk.get("kty") == "EC" and jwk.get("crv") == "P-256" and jwk.get("kid")
    }


def fetch_jwks(url: str) -> dict:
    # El esquema http/https se valida al cargar la configuración.
    with urllib.request.urlopen(url, timeout=FETCH_TIMEOUT_S) as response:  # noqa: S310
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
        self._lock = threading.Lock()  # protege la caché; nunca se descarga dentro
        self._in_flight: threading.Event | None = None

    def get(self, kid: str) -> object | None:
        with self._lock:
            if kid in self._keys:
                return self._keys[kid]
            in_flight = self._in_flight
            if in_flight is None:
                if not self._may_download():
                    return None
                self._last_download = self._clock()
                done = self._in_flight = threading.Event()
        if in_flight is None:
            self._download(done)
        else:  # solo espera quien no tiene su clave
            in_flight.wait(FETCH_TIMEOUT_S)
        with self._lock:
            return self._keys.get(kid)

    def _download(self, done: threading.Event) -> None:
        keys = None
        try:
            keys = self._fetch()
        except Exception:  # noqa: S110 - fallo cerrado: se conserva la caché
            pass
        finally:
            with self._lock:
                if keys is not None:
                    self._keys = keys
                self._in_flight = None
            done.set()

    def _may_download(self) -> bool:
        return (
            self._last_download is None
            or self._clock() - self._last_download >= self._min_interval_s
        )
