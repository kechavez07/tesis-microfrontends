"""Cliente de `bio-svc`: `DELETE /plantillas/{usuario_ref}?creadas_antes=…` (BIO-025, BIO-026)."""

import threading
import time
import uuid
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

REVOKED_AT = datetime(2026, 3, 4, 5, 6, 7, 123456, tzinfo=UTC)


@pytest.fixture
def bio_server():
    """Servidor local que responde lo que la prueba indique y guarda las peticiones."""
    seen = []
    behaviour = {"status": 204, "delay": 0.0}

    class Handler(BaseHTTPRequestHandler):
        def do_DELETE(self):  # noqa: N802
            seen.append({"path": self.path, "method": self.command, "headers": dict(self.headers)})
            time.sleep(behaviour["delay"])
            self.send_response(behaviour["status"])
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", seen, behaviour
    server.shutdown()
    server.server_close()


def test_bio_025_el_cliente_envia_el_borrado_con_creadas_antes_y_el_token_reenviado(bio_server):
    """[BIO-025] Ruta, método, `creadas_antes = revocado_en` y `Authorization: Bearer` tal cual."""
    from app.bio_client import HttpBioClient

    base_url, seen, _ = bio_server
    user_id, correlation_id = uuid.uuid4(), uuid.uuid4()

    confirmed = HttpBioClient(base_url).delete_templates(
        user_id, before=REVOKED_AT, token="token-bio-de-prueba", correlation_id=correlation_id
    )

    assert confirmed is True
    [request] = seen
    assert request["method"] == "DELETE"
    path, _, query = request["path"].partition("?")
    assert path == f"/plantillas/{user_id}"
    assert query == "creadas_antes=2026-03-04T05%3A06%3A07.123456%2B00%3A00"
    assert request["headers"]["Authorization"] == "Bearer token-bio-de-prueba"
    assert request["headers"]["X-Request-Id"] == str(correlation_id)


@pytest.mark.parametrize("status", [200, 400, 401, 404, 500, 503])
def test_bio_026_solo_un_204_confirma_la_supresion(bio_server, status):
    """[BIO-026] Cualquier otra respuesta deja la supresión pendiente."""
    from app.bio_client import HttpBioClient

    base_url, _, behaviour = bio_server
    behaviour["status"] = status

    confirmed = HttpBioClient(base_url).delete_templates(
        uuid.uuid4(), before=REVOKED_AT, token="t", correlation_id=uuid.uuid4()
    )

    assert confirmed is False


def test_bio_026_sin_respuesta_de_bio_svc_se_lanza_un_error_de_red():
    """[BIO-026] Conexión rechazada: `OSError`, que la revocación trata como pendiente."""
    from app.bio_client import HttpBioClient

    with pytest.raises(OSError):  # noqa: PT011
        HttpBioClient("http://127.0.0.1:1", timeout_s=1).delete_templates(
            uuid.uuid4(), before=REVOKED_AT, token="t", correlation_id=uuid.uuid4()
        )


def test_bio_026_un_bio_svc_lento_no_retiene_la_revocacion(bio_server):
    """[BIO-026] Con el plazo vencido lanza `OSError` en vez de esperar."""
    from app.bio_client import HttpBioClient

    base_url, _, behaviour = bio_server
    behaviour["delay"] = 1.5
    started = time.monotonic()

    with pytest.raises(OSError):  # noqa: PT011
        HttpBioClient(base_url, timeout_s=0.3).delete_templates(
            uuid.uuid4(), before=REVOKED_AT, token="t", correlation_id=uuid.uuid4()
        )

    assert time.monotonic() - started < 1.2
