import json
import uuid

import pytest
from support import PASSWORD, internal_token


def test_salud_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_r14_salud_sin_base_responde_503_generico(client, repository):
    repository.alive = False

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "ok"}  # scaffold §3.2: mismo cuerpo que con 200


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_r15_sin_documentacion_interactiva(client, path):
    assert client.get(path).status_code == 404


def test_r11_logs_json_con_correlation_id_y_sin_datos_sensibles(
    capsys, client, add_account, signing_key
):
    add_account()
    token = internal_token(signing_key)
    request_id = str(uuid.uuid4())
    capsys.readouterr()

    client.post(
        "/password",
        json={"email": "ana@universidad.test", "password": PASSWORD, "ip": "203.0.113.7"},
        headers={"Authorization": f"Bearer {token}", "X-Request-Id": request_id},
    )

    output = capsys.readouterr().out
    lines = [json.loads(line) for line in output.splitlines()]
    assert any(line["correlation_id"] == request_id for line in lines)
    assert PASSWORD not in output
    assert token not in output
