"""`/health` tiene plazo: un ping colgado no acumula tareas ni hilos."""

import asyncio
import socket
import threading
import time

import httpx
import pytest
from sqlalchemy.engine import URL
from support import KID

WAIT = 10
LIMIT_S = 2.5


class HungPing:
    def __init__(self):
        self.release = threading.Event()
        self.calls = self.running = self.peak = 0
        self._lock = threading.Lock()

    def __call__(self):
        with self._lock:
            self.calls += 1
            self.running += 1
            self.peak = max(self.peak, self.running)
        self.release.wait(WAIT)
        with self._lock:
            self.running -= 1


@pytest.fixture
def app(repository, signing_key, verifier):
    from app.main import create_app

    return create_app(
        repository=repository,
        key_resolver={KID: signing_key.public_key()}.get,
        verifier=verifier,
    )


def _client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://auth")


async def _probe(client):
    start = time.monotonic()
    response = await client.get("/health")
    return response.status_code, response.json(), time.monotonic() - start


def _run(ping, scenario):
    async def guarded():
        try:
            return await asyncio.wait_for(scenario(), timeout=WAIT / 2)
        finally:
            ping.release.set()  # sin esto, una prueba en rojo dejaría el hilo colgado

    return asyncio.run(guarded())


@pytest.mark.parametrize("together", [False, True], ids=["seguidas", "a_la_vez"])
def test_r14_con_el_ping_colgado_cada_sonda_responde_503_a_tiempo(repository, app, together):
    repository.ping = ping = HungPing()

    async def scenario():
        async with _client(app) as client:
            if together:
                results = await asyncio.gather(*(_probe(client) for _ in range(4)))
            else:
                results = [await _probe(client) for _ in range(4)]
            await asyncio.sleep(0.05)
            alive = asyncio.all_tasks() - {asyncio.current_task()}
            return results, len(alive), ping.running

    results, alive, busy = _run(ping, scenario)

    assert [(status, body) for status, body, _ in results] == [(503, {"status": "error"})] * 4
    assert max(elapsed for *_, elapsed in results) <= LIMIT_S
    assert alive == 0  # aparte de la propia prueba, ninguna tarea sigue viva
    assert busy == 1
    assert (ping.peak, ping.calls) == (1, 1)


def test_r14_health_se_recupera_cuando_el_ping_colgado_termina(repository, app):
    repository.ping = ping = HungPing()

    async def scenario():
        async with _client(app) as client:
            first = await _probe(client)
            ping.release.set()
            while ping.running:
                await asyncio.sleep(0.01)
            return first, await _probe(client)

    first, second = _run(ping, scenario)

    assert first[0] == 503
    assert second[:2] == (200, {"status": "ok"})


def test_r14_el_ping_abandona_una_base_que_no_contesta_en_2_s():
    """Un puerto que acepta TCP y calla: lo corta `connect_timeout` del ping."""
    from app.repository import build_repository

    with socket.create_server(("127.0.0.1", 0)) as silent:
        repository = build_repository(
            URL.create(
                "postgresql+psycopg",
                username="auth",
                password="valor-ficticio",
                host="127.0.0.1",
                port=silent.getsockname()[1],
                database="auth",
            )
        )
        start = time.monotonic()

        with pytest.raises(Exception, match="timeout"):
            repository.ping()

    assert time.monotonic() - start <= LIMIT_S
