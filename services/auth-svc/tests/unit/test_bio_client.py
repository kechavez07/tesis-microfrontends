"""Cliente de `bio-svc`: `DELETE /plantillas/{usuario_ref}?creadas_antes=…` (BIO-025, BIO-026)."""

import json
import socket
import threading
import time
import uuid
from datetime import UTC, datetime
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.bio_client import (
    BioUnavailable,
    Capture,
    CaptureTooLarge,
    Decision,
    HttpBioClient,
    InvalidChallenge,
)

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


@pytest.fixture
def bio_post_server():
    """Como `bio_server`, para los `POST`: guarda el cuerpo y responde lo que diga la prueba."""
    seen = []
    behaviour = {"status": 200, "body": {}}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            body = self.rfile.read(int(self.headers["Content-Length"]))
            seen.append({"path": self.path, "headers": dict(self.headers), "body": body})
            payload = json.dumps(behaviour["body"]).encode()
            self.send_response(behaviour["status"])
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", seen, behaviour
    server.shutdown()
    server.server_close()


FRAME = bytes(range(256)) + b"\r\n"
DECISION = {"pad_ok": True, "reto_ok": True, "match": True, "puntaje": 0.25}


def _capture():
    return Capture(uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), "n" * 32, (FRAME,))


def _call(base_url, method="verify"):
    client = HttpBioClient(base_url)
    return getattr(client, method)(_capture(), token="token-bio", correlation_id=uuid.uuid4())


def test_bio_004_la_captura_se_reenvia_como_multipart_del_contrato(bio_post_server):
    """[BIO-004] `CapturaFacial` de `auth-bio.yaml`, sin `ip`, con los bytes intactos."""
    base_url, seen, behaviour = bio_post_server
    behaviour["body"] = DECISION

    assert _call(base_url) == Decision(True, True, True, 0.25)

    [request] = seen
    assert request["path"] == "/verificaciones"
    assert request["headers"]["Authorization"] == "Bearer token-bio"
    head = f"Content-Type: {request['headers']['Content-Type']}\r\n\r\n".encode()
    parts = list(BytesParser(policy=HTTP).parsebytes(head + request["body"]).iter_parts())
    names = [p.get_param("name", header="content-disposition") for p in parts]
    assert names == ["usuario_ref", "sesion_ref", "challenge_id", "nonce", "frames"]
    assert parts[-1].get_payload(decode=True) == FRAME


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (409, {"error": "reto"}, InvalidChallenge),
        (413, {"error": "grande"}, CaptureTooLarge),
        (401, {"error": "no"}, BioUnavailable),
        (500, {}, BioUnavailable),
        (200, {**DECISION, "match": "true"}, BioUnavailable),
        (200, {**DECISION, "puntaje": 7}, BioUnavailable),
        (200, [], BioUnavailable),
    ],
)
def test_bio_006_una_respuesta_fuera_de_contrato_no_es_una_decision(
    bio_post_server, status, body, error
):
    """[BIO-006] Fallo cerrado ante estados y cuerpos que el contrato no define."""
    base_url, _, behaviour = bio_post_server
    behaviour.update(status=status, body=body)

    with pytest.raises(error):
        _call(base_url)


def test_bio_036_el_cliente_devuelve_el_motivo_del_enrolamiento(bio_post_server):
    """[BIO-036] 201 `ACTIVADA` o el `motivo` del 422."""
    base_url, _, behaviour = bio_post_server
    behaviour.update(status=201, body={"resultado": "ACTIVADA"})
    assert _call(base_url, "enroll") is None

    behaviour.update(status=422, body={"resultado": "NO_SUPERADO", "motivo": "FALLO_PAD"})
    assert _call(base_url, "enroll") == "FALLO_PAD"


def test_bio_001_el_cliente_pide_el_reto_y_solo_reenvia_sus_campos(bio_post_server):
    """[BIO-001] `POST /retos` con `proposito`."""
    base_url, seen, behaviour = bio_post_server
    challenge = {"challenge_id": "c", "nonce": "n", "instruccion": "i", "expira_en": "e"}
    behaviour.update(status=201, body={**challenge, "extra": 1})
    user_id, session_id = uuid.uuid4(), uuid.uuid4()

    reply = HttpBioClient(base_url).create_challenge(
        user_id, session_id, purpose="LOGIN", token="t", correlation_id=uuid.uuid4()
    )

    assert reply == challenge
    assert json.loads(seen[0]["body"]) == {
        "usuario_ref": str(user_id),
        "sesion_ref": str(session_id),
        "proposito": "LOGIN",
    }


def test_bio_006_una_respuesta_http_rota_no_es_una_decision():
    """[BIO-006] Una línea de estado inválida es una avería, no un error interno."""
    listener = socket.create_server(("127.0.0.1", 0))

    def answer_garbage():
        connection, _ = listener.accept()
        with connection:
            connection.recv(65536)
            connection.sendall(b"esto no es HTTP\\r\\n\\r\\n")

    threading.Thread(target=answer_garbage, daemon=True).start()
    with listener, pytest.raises(BioUnavailable):
        _call(f"http://127.0.0.1:{listener.getsockname()[1]}")
