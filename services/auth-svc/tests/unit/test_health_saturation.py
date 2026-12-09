"""`/health` no comparte hilos con las peticiones que esperan a Argon2id."""

import asyncio
import threading
import time

import httpx
from anyio import to_thread
from support import KID, internal_token

WAIT = 5


class BlockingHasher:
    def __init__(self):
        self.release = threading.Event()

    def verify(self, password_hash, password):
        self.release.wait(WAIT)
        return True


def _app(repository, signing_key, verifier):
    from app.main import create_app

    return create_app(
        repository=repository,
        key_resolver={KID: signing_key.public_key()}.get,
        verifier=verifier,
    )


def _client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://auth")


async def _until(condition):
    deadline = time.monotonic() + WAIT
    while not condition():
        assert time.monotonic() < deadline, "la condición no llegó a cumplirse"
        await asyncio.sleep(0.01)


def test_r14_health_responde_con_argon2_y_el_threadpool_saturados(repository, signing_key):
    from app.passwords import PasswordVerifier

    verifier = PasswordVerifier(concurrency=1, max_wait_s=WAIT)
    verifier._hasher = hasher = BlockingHasher()
    inside, real_verify = [], verifier.verify

    def counted_verify(password_hash, password):
        inside.append(1)  # este hilo ya no se libera: tiene el hueco o espera por él
        return real_verify(password_hash, password)

    verifier.verify = counted_verify
    app = _app(repository, signing_key, verifier)

    async def scenario():
        threads = to_thread.current_default_thread_limiter()
        async with _client(app) as client:
            logins = [
                asyncio.create_task(
                    client.post(
                        "/password",
                        json={"email": "a@universidad.test", "password": "x", "ip": "203.0.113.7"},
                        headers={"Authorization": f"Bearer {internal_token(signing_key)}"},
                    )
                )
                for _ in range(int(threads.total_tokens) + 5)
            ]
            try:
                await _until(lambda: len(inside) == threads.total_tokens)
                assert threads.borrowed_tokens == threads.total_tokens
                return await asyncio.wait_for(client.get("/health"), timeout=1)
            finally:
                hasher.release.set()
                await asyncio.gather(*logins)

    response = asyncio.run(scenario())

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_r14_una_base_colgada_ocupa_un_solo_hilo_y_no_bloquea_el_bucle(
    repository, signing_key, verifier
):
    release, lock = threading.Event(), threading.Lock()
    running = peak = 0

    def hung_ping():
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        release.wait(WAIT)
        with lock:
            running -= 1

    repository.ping = hung_ping
    app = _app(repository, signing_key, verifier)

    async def scenario():
        async with _client(app) as client:
            checks = [asyncio.create_task(client.get("/health")) for _ in range(4)]
            await _until(lambda: running >= 1)
            start = time.monotonic()
            await asyncio.sleep(0.2)  # el bucle sigue atendiendo
            elapsed = time.monotonic() - start
            release.set()
            return elapsed, await asyncio.gather(*checks)

    elapsed, responses = asyncio.run(scenario())

    assert elapsed < 1
    assert [response.status_code for response in responses] == [200] * 4
    assert peak == 1
