import os
import secrets
import threading

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError


class VerifierSaturated(Exception):
    """No hubo hueco para verificar a tiempo."""


def default_concurrency() -> int:
    return os.cpu_count() or 2


class PasswordVerifier:
    """Argon2id. `dummy_hash` iguala el coste cuando la cuenta no existe (AUT-005).

    Cada verificación usa ~64 MiB: como máximo `concurrency` a la vez.
    """

    def __init__(self, *, concurrency: int | None = None, max_wait_s: float = 2) -> None:
        self.concurrency = default_concurrency() if concurrency is None else concurrency
        self.max_wait_s = max_wait_s
        self._slots = threading.BoundedSemaphore(self.concurrency)
        self._hasher = PasswordHasher()  # Argon2id por defecto
        self.dummy_hash = self._hasher.hash(secrets.token_urlsafe(32))

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        if not self._slots.acquire(timeout=self.max_wait_s):
            raise VerifierSaturated
        try:
            return self._hasher.verify(password_hash, password)
        except (VerificationError, InvalidHashError):
            return False
        finally:
            self._slots.release()
