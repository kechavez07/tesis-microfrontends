import contextlib
import os
import secrets
import threading

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError


class VerifierSaturated(Exception):
    """No hubo hueco para verificar a tiempo."""


MAX_CONCURRENCY = 16  # a ~64 MiB por verificación, 1 GiB


def default_concurrency() -> int:
    # Tope bajo: en un contenedor `os.cpu_count()` puede contar los núcleos del anfitrión.
    return min(os.cpu_count() or 2, 4)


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
        except VerifyMismatchError:
            return False
        # ValueError incluye InvalidHashError y el UnicodeEncodeError de un hash no ASCII.
        except (VerificationError, ValueError):
            # Hash inservible: falla al instante; se paga el coste con el ficticio (AUT-005).
            self._spend_cost(password)
            return False
        finally:
            self._slots.release()

    def _spend_cost(self, password: str) -> None:
        # Sin `ValueError`: una contraseña no codificable debe propagarse, no ser un `False`.
        with contextlib.suppress(VerificationError):
            self._hasher.verify(self.dummy_hash, password)
