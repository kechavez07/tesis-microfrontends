import json
import uuid

import pytest


def _client(ping=lambda: None):
    from fastapi.testclient import TestClient

    from app.main import create_app

    return TestClient(create_app(ping=ping))


def _records(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_r14_health_ok_has_nothing_but_the_status():
    response = _client().get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "server" not in response.headers


def test_r14_health_without_database_is_a_generic_503(capsys):
    def ping():
        raise ConnectionError("bio-db.internal:5432 refused")

    response = _client(ping).get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error"}
    assert "bio-db.internal" not in capsys.readouterr().out


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_r15_no_interactive_documentation(path):
    assert _client().get(path).status_code == 404


def test_r11_log_is_json_and_keeps_the_request_id(capsys):
    request_id = str(uuid.uuid4())

    _client().get("/nothing", headers={"X-Request-Id": request_id})

    [record] = _records(capsys)
    assert record["service"] == "bio-svc"
    assert record["correlation_id"] == request_id
    assert record["status"] == 404


@pytest.mark.parametrize("header", [None, "not-a-uuid-and-maybe-secret"])
def test_r11_correlation_id_is_generated_when_missing_or_invalid(capsys, header):
    headers = {"X-Request-Id": header} if header else {}

    _client().get("/nothing", headers=headers)

    out = capsys.readouterr().out
    uuid.UUID(json.loads(out)["correlation_id"])
    assert "maybe-secret" not in out


def test_r11_log_never_holds_headers_query_path_or_body(capsys):
    _client().post(
        "/secret-path?nonce=secret-nonce",
        headers={"Authorization": "Bearer secret-token", "Cookie": "sid=secret-cookie"},
        content=b"secret-image-bytes",
    )

    assert "secret" not in capsys.readouterr().out


def test_r14_unhandled_error_is_generic_and_logs_only_its_type(capsys):
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app(ping=lambda: None)

    @app.get("/boom")
    def boom():
        raise ValueError("secret-embedding-values")

    response = TestClient(app).get("/boom")

    assert response.status_code == 500
    assert response.json() == {"error": "error_interno"}
    out = capsys.readouterr()
    assert "secret-embedding" not in out.out + out.err
    assert "ValueError" in out.out
