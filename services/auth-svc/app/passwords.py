import contextlib
import enum
import os
import secrets
import threading

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError


class VerifierSaturated(Exception):
    """No hubo hueco para verificar a tiempo, o Argon2 se quedó sin memoria."""


class Verdict(enum.Enum):
    MATCH = "match"
    MISMATCH = "mismatch"  # única respuesta que cuenta como contraseña incorrecta
    UNUSABLE = "unusable"  # hash guardado que Argon2 no puede usar


MAX_CONCURRENCY = 16  # a ~64 MiB por verificación, 1 GiB
MEMORY_ERROR = "Memory allocation error"  # ARGON2_MEMORY_ALLOCATION_ERROR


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
        return self.check(password_hash, password) is Verdict.MATCH

    def check(self, password_hash: str, password: str) -> Verdict:
        """Veredicto de una verificación. Sin memoria no hay veredicto: `VerifierSaturated`."""
        if not self._slots.acquire(timeout=self.max_wait_s):
            raise VerifierSaturated
        try:
            self._hasher.verify(password_hash, password)
            return Verdict.MATCH
        except VerifyMismatchError:
            return Verdict.MISMATCH
        except VerificationError as error:
            if error.args and error.args[0] == MEMORY_ERROR:
                raise VerifierSaturated from None
            return self._unusable(password)
        except ValueError:
            # Incluye InvalidHashError y el UnicodeEncodeError de un hash no ASCII.
            return self._unusable(password)
        finally:
            self._slots.release()

    def rehash_if_needed(self, password_hash: str, password: str) -> str | None:
        """Hash nuevo con los parámetros vigentes, o `None` si no hace falta o no hay hueco."""
        try:
            if not self._hasher.check_needs_rehash(password_hash):
                return None
        except (VerificationError, ValueError):
            return None
        if not self._slots.acquire(timeout=self.max_wait_s):
            return None  # oportunista: se reintenta en el siguiente inicio de sesión
        try:
            return self._hasher.hash(password)
        finally:
            self._slots.release()

    def _unusable(self, password: str) -> Verdict:
        # Falla al instante; se paga el coste con el ficticio (AUT-005).
        self._spend_cost(password)
        return Verdict.UNUSABLE

    def _spend_cost(self, password: str) -> None:
        # Sin `ValueError`: una contraseña no codificable debe propagarse, no ser un `False`.
        with contextlib.suppress(VerificationError):
            self._hasher.verify(self.dummy_hash, password)
