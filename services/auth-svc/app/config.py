"""Configuración con fallo cerrado (R12). Los errores nombran la variable, nunca el valor."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from sqlalchemy.engine import URL

from app.passwords import MAX_CONCURRENCY, default_concurrency

DEFAULT_BIO_SVC_URL = "http://bio-svc:8000"  # `contracts/openapi/auth-bio.yaml`, red net-bio
DEFAULT_SUPPRESSION_KEY_FILE = "/run/secrets/auth_supresion_signing_key"  # ADR-0019
SUPPRESSION_KEY_VAR = "AUTH_SUPRESION_SIGNING_KEY_FILE"
DEFAULT_SUPPRESSION_RETRY_S = 60  # BIO-027
MAX_SUPPRESSION_RETRY_S = 3600


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class DatabaseSettings:
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str = field(repr=False)

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


@dataclass(frozen=True, kw_only=True)
class Settings(DatabaseSettings):
    bff_jwks_url: str
    totp_key: str = field(repr=False)
    smtp_password: str = field(repr=False)
    assertion_signing_key: ec.EllipticCurvePrivateKey = field(repr=False)
    argon2_concurrency: int
    suppression_signing_key: ec.EllipticCurvePrivateKey = field(repr=False)
    suppression_retry_s: int = DEFAULT_SUPPRESSION_RETRY_S
    bio_svc_url: str = DEFAULT_BIO_SVC_URL


def _bio_svc_url(values: Mapping[str, str]) -> str:
    """Opcional; si está definida debe ser una URL http o https."""
    url = values.get("BIO_SVC_URL")
    if url is None:
        return DEFAULT_BIO_SVC_URL
    if not url.startswith(("http://", "https://")):
        raise ConfigError("BIO_SVC_URL debe ser una URL http o https")
    return url


def _concurrency(env: Mapping[str, str], name: str) -> int:
    """Opcional; si está definida debe ser un entero entre 1 y `MAX_CONCURRENCY`."""
    raw = env.get(name)
    if raw is None:
        return default_concurrency()
    try:
        value = int(raw)
    except ValueError:
        value = 0
    if not 1 <= value <= MAX_CONCURRENCY:
        raise ConfigError(f"{name} debe ser un entero entre 1 y {MAX_CONCURRENCY}")
    return value


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ConfigError(f"falta la variable obligatoria {name}")
    return value


def load_secret(env: Mapping[str, str], name: str) -> str:
    path = Path(_required(env, name))
    try:
        value = path.read_text(encoding="utf-8").rstrip("\r\n")
    except (OSError, UnicodeDecodeError):
        raise ConfigError(f"no se puede leer el archivo indicado por {name}") from None
    if not value.strip():
        raise ConfigError(f"el archivo indicado por {name} está vacío")
    return value


def _signing_key(env: Mapping[str, str], name: str) -> ec.EllipticCurvePrivateKey:
    pem = load_secret(env, name)
    try:
        key = load_pem_private_key(pem.encode(), password=None)
    except (ValueError, TypeError):
        key = None
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ConfigError(f"{name} no contiene una clave privada EC P-256 en PEM")
    return key


def _suppression_key(env: Mapping[str, str]) -> ec.EllipticCurvePrivateKey:
    """La variable es opcional; el secreto no: sin él no arranca (R12)."""
    path = env.get(SUPPRESSION_KEY_VAR, DEFAULT_SUPPRESSION_KEY_FILE)
    return _signing_key({SUPPRESSION_KEY_VAR: path}, SUPPRESSION_KEY_VAR)


def _retry_seconds(env: Mapping[str, str], name: str) -> int:
    raw = env.get(name)
    if raw is None:
        return DEFAULT_SUPPRESSION_RETRY_S
    value = int(raw) if raw.isdecimal() else 0
    if not 1 <= value <= MAX_SUPPRESSION_RETRY_S:
        raise ConfigError(f"{name} debe ser un entero entre 1 y {MAX_SUPPRESSION_RETRY_S}")
    return value


def load_database_settings(env: Mapping[str, str]) -> DatabaseSettings:
    host = _required(env, "DB_HOST")
    port = _required(env, "DB_PORT")
    if not port.isdigit():
        raise ConfigError("DB_PORT no es un número")
    return DatabaseSettings(
        db_host=host,
        db_port=int(port),
        db_name=_required(env, "DB_NAME"),
        db_user=_required(env, "DB_USER"),
        db_password=load_secret(env, "DB_PASSWORD_FILE"),
    )


def load_settings(env: Mapping[str, str]) -> Settings:
    database = load_database_settings(env)
    jwks_url = _required(env, "BFF_JWKS_URL")
    if not jwks_url.startswith(("http://", "https://")):
        raise ConfigError("BFF_JWKS_URL debe ser una URL http o https")
    return Settings(
        **vars(database),
        bff_jwks_url=jwks_url,
        totp_key=load_secret(env, "TOTP_KEY_FILE"),
        smtp_password=load_secret(env, "SMTP_PASSWORD_FILE"),
        assertion_signing_key=_signing_key(env, "AUTH_ASSERTION_SIGNING_KEY_FILE"),
        argon2_concurrency=_concurrency(env, "ARGON2_CONCURRENCIA"),
        bio_svc_url=_bio_svc_url(env),
        suppression_signing_key=_suppression_key(env),
        suppression_retry_s=_retry_seconds(env, "SUPRESION_REINTENTO_S"),
    )
