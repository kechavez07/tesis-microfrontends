"""Test utilities. Every key and every "biometric" value is generated inside the tests."""

import base64
import os
import sys
from contextlib import contextmanager

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

SECRET_VARS = (
    "DB_PASSWORD_FILE",
    "TEMPLATE_KEY_FILE",
    "JWT_PUBLIC_KEY_FILE",
    "SUPRESION_PUBLIC_KEY_FILE",
)
PLAIN_VARS = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "BIO_UMBRAL_TAU")


def public_pem(curve=None) -> bytes:
    key = ec.generate_private_key(curve or ec.SECP256R1())
    return key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def make_env(directory) -> dict[str, str]:
    """A complete, fictitious environment. `BIO_UMBRAL_TAU` is a test value, not a decision.

    The only files are the fictitious secrets, because R12 reads secrets from files.
    """
    contents = {
        "DB_PASSWORD_FILE": b"fictitious-password\n",
        # Same format as `infra/secrets/generar.sh`: `openssl rand -base64 32`.
        "TEMPLATE_KEY_FILE": base64.b64encode(os.urandom(32)) + b"\n",
        "JWT_PUBLIC_KEY_FILE": public_pem(),
        "SUPRESION_PUBLIC_KEY_FILE": public_pem(),
    }
    env = {
        "DB_HOST": "localhost",
        "DB_PORT": "5432",
        "DB_NAME": "bio",
        "DB_USER": "bio",
        "BIO_UMBRAL_TAU": "0.5",
    }
    for name, content in contents.items():
        path = directory / name.lower()
        path.write_bytes(content)
        env[name] = str(path)
    return env


_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
# Temporary files and folders also raise `open` or `os.mkdir`.
_MUTATIONS = {
    "os.mkdir",
    "os.rename",
    "os.remove",
    "os.rmdir",
    "os.link",
    "os.symlink",
    "os.truncate",
}
_recorders: list[list] = []


def _audit(event, args):
    if not _recorders:
        return
    writes = event in _MUTATIONS or (
        event == "open" and isinstance(args[2], int) and args[2] & _WRITE_FLAGS
    )
    if writes:
        for recorder in _recorders:
            recorder.append((event, args[0]))


# An audit hook cannot be removed: it is installed once and stays idle without recorders.
sys.addaudithook(_audit)


@contextmanager
def record_file_writes():
    """Records file system writes made through Python by any thread.

    It does not see writes made by native code (OpenCV, for example).
    """
    writes: list = []
    _recorders.append(writes)
    try:
        yield writes
    finally:
        _recorders.remove(writes)
