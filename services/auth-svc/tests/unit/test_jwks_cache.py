"""La descarga del JWKS no bloquea las validaciones que ya tienen su clave."""

import threading
import time

WAIT = 5


class SlowFetch:
    """Primera descarga inmediata; las siguientes quedan colgadas, como un `bff` mudo."""

    def __init__(self, later=None):
        self.calls = 0
        self.later = later
        self.started = threading.Event()
        self.release = threading.Event()

    def __call__(self):
        self.calls += 1
        if self.calls == 1:
            return {"conocido": "clave-1"}
        self.started.set()
        self.release.wait(WAIT)
        if self.later is None:
            raise TimeoutError
        return self.later


class Lookup(threading.Thread):
    def __init__(self, cache, kid):
        super().__init__()
        self.cache, self.kid, self.key = cache, kid, "sin-respuesta"
        self.start()

    def run(self):
        self.key = self.cache.get(self.kid)


def _cache(fetch):
    from app.internal_token import JwksCache

    cache = JwksCache(fetch, min_interval_s=0)
    assert cache.get("conocido") == "clave-1"
    return cache


def test_tok_006_un_bff_mudo_no_bloquea_un_kid_conocido():
    """[TOK-006]"""
    fetch = SlowFetch()
    cache = _cache(fetch)
    unknown = Lookup(cache, "otro")
    assert fetch.started.wait(WAIT)

    known = Lookup(cache, "conocido")
    known.join(1)
    blocked = known.is_alive()
    fetch.release.set()
    unknown.join(WAIT)
    known.join(WAIT)

    assert not blocked
    assert known.key == "clave-1"
    assert unknown.key is None  # fallo cerrado


def test_tok_006_la_misma_rotacion_en_paralelo_descarga_una_vez():
    """[TOK-006] Quien llega con la descarga en curso espera su resultado en vez de recibir 401."""
    fetch = SlowFetch(later={"conocido": "clave-1", "nuevo": "clave-2"})
    cache = _cache(fetch)
    first = Lookup(cache, "nuevo")
    assert fetch.started.wait(WAIT)

    second = Lookup(cache, "nuevo")
    time.sleep(0.1)  # que llegue a la espera
    fetch.release.set()
    first.join(WAIT)
    second.join(WAIT)

    assert (first.key, second.key) == ("clave-2", "clave-2")
    assert fetch.calls == 2


def test_tok_006_tras_una_descarga_fallida_se_puede_reintentar():
    """[TOK-006] El fallo conserva la caché y no deja la descarga marcada como en curso."""
    fetch = SlowFetch()
    fetch.release.set()
    cache = _cache(fetch)

    assert cache.get("otro") is None
    assert cache.get("conocido") == "clave-1"
    assert cache.get("otro") is None
    assert fetch.calls == 3
