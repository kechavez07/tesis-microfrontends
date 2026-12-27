"""Coste de Argon2id acotado: como máximo N verificaciones a la vez."""

import threading

import pytest
from support import KID, internal_token

WAIT = 5  # margen de las esperas de la prueba; no es el del servicio


class BlockingHasher:
    """Sustituye a Argon2: cada verificación queda dentro hasta que la prueba la libera."""

    def __init__(self):
        self.release = threading.Event()
        self.entered = threading.Semaphore(0)
        self.running = 0
        self.peak = 0
        self._lock = threading.Lock()

    def verify(self, password_hash, password):
        with self._lock:
            self.running += 1
            self.peak = max(self.peak, self.running)
        self.entered.release()
        self.release.wait(WAIT)
        with self._lock:
            self.running -= 1
        return True


def _occupy(verifier, hasher, slots):
    threads = [threading.Thread(target=verifier.verify, args=("h", "p")) for _ in range(slots)]
    for thread in threads:
        thread.start()
    for _ in range(slots):
        assert hasher.entered.acquire(timeout=WAIT)
    return threads


def _finish(hasher, threads):
    hasher.release.set()
    for thread in threads:
        thread.join(WAIT)


def test_r14_la_verificacion_n_mas_1_espera_un_hueco():
    from app.passwords import PasswordVerifier

    verifier = PasswordVerifier(concurrency=2, max_wait_s=WAIT)
    verifier._hasher = hasher = BlockingHasher()
    threads = _occupy(verifier, hasher, 2)

    extra = threading.Thread(target=verifier.verify, args=("h", "p"))
    extra.start()

    assert not hasher.entered.acquire(timeout=0.2)  # no entra mientras no haya hueco
    _finish(hasher, [*threads, extra])
    assert hasher.entered.acquire(timeout=WAIT)  # entró al liberarse uno
    assert hasher.peak == 2


def test_r14_sin_hueco_a_tiempo_la_verificacion_se_rechaza():
    from app.passwords import PasswordVerifier, VerifierSaturated

    verifier = PasswordVerifier(concurrency=2, max_wait_s=0.05)
    verifier._hasher = hasher = BlockingHasher()
    threads = _occupy(verifier, hasher, 2)

    with pytest.raises(VerifierSaturated):
        verifier.verify("h", "p")

    _finish(hasher, threads)
    assert hasher.peak == 2
    assert verifier.verify("h", "p") is True  # el rechazo no consume huecos


def test_r14_un_error_de_argon2_libera_el_hueco():
    from app.passwords import PasswordVerifier

    class Broken:
        def verify(self, password_hash, password):
            raise MemoryError

    verifier = PasswordVerifier(concurrency=1, max_wait_s=0.05)
    verifier._hasher = Broken()

    for _ in range(2):
        with pytest.raises(MemoryError):
            verifier.verify("h", "p")


def test_r14_la_espera_maxima_por_defecto_es_de_2_s():
    from app.passwords import PasswordVerifier

    assert PasswordVerifier().max_wait_s == 2


@pytest.mark.parametrize(("cpus", "expected"), [(1, 1), (3, 3), (4, 4), (64, 4), (None, 2)])
def test_r14_la_concurrencia_por_defecto_son_los_nucleos_hasta_4(monkeypatch, cpus, expected):
    from app.passwords import default_concurrency

    monkeypatch.setattr("os.cpu_count", lambda: cpus)

    assert default_concurrency() == expected


@pytest.mark.parametrize("email", ["ana@universidad.test", "nadie@universidad.test"])
def test_r14_saturado_responde_503_sin_sesion_ni_intento(
    repository, signing_key, add_account, email
):
    """Igual exista o no la cuenta. `resultado_intento` no tiene un valor para la saturación."""
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.passwords import PasswordVerifier

    add_account()
    verifier = PasswordVerifier(concurrency=1, max_wait_s=0.05)
    verifier._hasher = hasher = BlockingHasher()
    client = TestClient(
        create_app(
            repository=repository,
            key_resolver={KID: signing_key.public_key()}.get,
            verifier=verifier,
        )
    )
    threads = _occupy(verifier, hasher, 1)

    response = client.post(
        "/password",
        json={"email": email, "password": "cualquiera", "ip": "203.0.113.7"},
        headers={"Authorization": f"Bearer {internal_token(signing_key)}"},
    )
    _finish(hasher, threads)

    assert response.status_code == 503
    assert response.json() == {"error": "servicio_no_disponible"}
    assert repository.sessions == []
    assert repository.attempts == []
