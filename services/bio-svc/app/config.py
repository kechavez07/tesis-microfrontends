"""Configuración con fallo cerrado (R12). Los errores nombran la variable, nunca el valor."""

import base64
import binascii
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from sqlalchemy.engine import URL

TEMPLATE_KEY_BYTES = 32
_PUBLIC_PEM = re.compile(r"-----BEGIN PUBLIC KEY-----.+?-----END PUBLIC KEY-----", re.DOTALL)
_PEM_LABEL = re.compile(r"-----BEGIN ([A-Z0-9 ]+)-----")
_DECIMAL = re.compile(r"\d+(\.\d+)?", re.ASCII)

MODELS_DIR = Path(__file__).parents[1] / "models"


class ConfigError(Exception):
    pass


@dataclass(frozen=True, kw_only=True)
class ControlThresholds:
    """Umbrales de los controles 1 a 5 (ADR-0017). Ninguno está calibrado: ver `CLAUDE.md`."""

    face: float  # Confianza mínima del detector de caras.
    phone: float  # Confianza desde la que un celular rechaza.
    turn_degrees: float  # Cambio de yaw respecto al primer fotograma. Sin medir en webcam.
    blink: float  # Blendshape de ojo cerrado, en ambos ojos. Sin medir en secuencias.
    blink_rise: float  # Subida del ojo cerrado respecto al primer fotograma. Sin medir.
    smile: float  # Subida de la sonrisa respecto al primer fotograma. Sin medir.
    liveness: float  # Media de «real» de Silent-Face en la captura, desde la que pasa el PAD.


# Variable de entorno, valor por defecto y cota superior excluida.
_THRESHOLDS = {
    "face": ("BIO_UMBRAL_CARA", 0.5, 1.0),
    "phone": ("BIO_UMBRAL_CELULAR", 0.5, 1.0),
    "turn_degrees": ("BIO_UMBRAL_GIRO_GRADOS", 20.0, 90.0),
    "blink": ("BIO_UMBRAL_PARPADEO", 0.4, 1.0),
    "blink_rise": ("BIO_UMBRAL_PARPADEO_SUBIDA", 0.2, 1.0),
    "smile": ("BIO_UMBRAL_SONRISA", 0.4, 1.0),
    "liveness": ("BIO_UMBRAL_PAD", 0.5, 1.0),
}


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
    template_key: bytes = field(repr=False)
    jwt_public_keys: tuple[ec.EllipticCurvePublicKey, ...] = field(repr=False)
    tau: float = field(repr=False)
    suppression_public_keys: tuple[ec.EllipticCurvePublicKey, ...] = field(repr=False)
    thresholds: ControlThresholds


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ConfigError(f"falta la variable obligatoria {name}")
    return value


def _secret(env: Mapping[str, str], name: str) -> str:
    path = Path(_required(env, name))
    try:
        value = path.read_text(encoding="utf-8").rstrip("\r\n")
    except (OSError, UnicodeDecodeError):
        raise ConfigError(f"no se puede leer el archivo indicado por {name}") from None
    if not value.strip():
        raise ConfigError(f"el archivo indicado por {name} está vacío")
    return value


def _template_key(env: Mapping[str, str], name: str) -> bytes:
    try:
        key = base64.b64decode(_secret(env, name), validate=True)
    except binascii.Error:
        key = b""
    if len(key) != TEMPLATE_KEY_BYTES:
        raise ConfigError(f"{name} debe contener 32 bytes en base64 (AES-256)")
    return key


def _public_keys(env: Mapping[str, str], name: str) -> tuple[ec.EllipticCurvePublicKey, ...]:
    """Una o varias claves públicas EC P-256: puede haber dos durante una rotación."""
    content = _secret(env, name)
    # Un bloque PEM que no sea PUBLIC KEY (por ejemplo una clave privada) invalida el archivo.
    if any(label != "PUBLIC KEY" for label in _PEM_LABEL.findall(content)):
        raise ConfigError(f"{name} solo admite bloques PUBLIC KEY")
    keys = []
    for block in _PUBLIC_PEM.findall(content):
        try:
            key = load_pem_public_key(block.encode())
        except ValueError:
            key = None
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(
            key.curve, ec.SECP256R1
        ):
            raise ConfigError(f"{name} solo admite claves públicas EC P-256 en PEM")
        keys.append(key)
    if not keys:
        raise ConfigError(f"{name} no contiene ninguna clave pública en PEM")
    return tuple(keys)


def _decimal_below(raw: str, name: str, limit: float) -> float:
    value = float(raw) if _DECIMAL.fullmatch(raw) else 0.0
    if not 0.0 < value < limit:
        raise ConfigError(f"{name} debe ser un número decimal en el intervalo (0, {limit:g})")
    return value


def _tau(env: Mapping[str, str], name: str) -> float:
    return _decimal_below(_required(env, name), name, 1.0)


def control_thresholds(env: Mapping[str, str]) -> ControlThresholds:
    """Sin la variable vale el valor aprobado; con un valor inválido no se arranca."""
    return ControlThresholds(
        **{
            field_name: _decimal_below(env[name].strip(), name, limit) if name in env else default
            for field_name, (name, default, limit) in _THRESHOLDS.items()
        }
    )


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
        db_password=_secret(env, "DB_PASSWORD_FILE"),
    )


def load_settings(env: Mapping[str, str]) -> Settings:
    database = load_database_settings(env)
    return Settings(
        **vars(database),
        template_key=_template_key(env, "TEMPLATE_KEY_FILE"),
        jwt_public_keys=_public_keys(env, "JWT_PUBLIC_KEY_FILE"),
        tau=_tau(env, "BIO_UMBRAL_TAU"),
        suppression_public_keys=_public_keys(env, "SUPRESION_PUBLIC_KEY_FILE"),
        thresholds=control_thresholds(env),
    )
