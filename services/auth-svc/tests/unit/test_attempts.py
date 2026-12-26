"""Registro de intentos del factor contraseña. TOTP llega en #65 y rostro en #70."""

import uuid

import pytest
from support import EMAIL, PASSWORD, internal_token

IP = "203.0.113.7"


@pytest.fixture
def post(client, signing_key):
    def call(password=PASSWORD, email=EMAIL, request_id=None, ip=IP, token=None):
        headers = {"Authorization": f"Bearer {token or internal_token(signing_key)}"}
        if request_id is not None:
            headers["X-Request-Id"] = request_id
        return client.post(
            "/password",
            json={"email": email, "password": password, "ip": ip},
            headers=headers,
        )

    return call


@pytest.mark.parametrize(
    ("email", "password", "active", "known", "result"),
    [
        (EMAIL, PASSWORD, True, True, "OK"),
        (EMAIL, "incorrecta", True, True, "FALLO_CREDENCIAL"),
        ("nadie@universidad.test", PASSWORD, True, False, "FALLO_CREDENCIAL"),
        (EMAIL, PASSWORD, False, True, "BLOQUEADO"),
    ],
    ids=["correcto", "incorrecto", "inexistente", "cuenta_inactiva"],
)
def test_aut_006_cada_intento_de_password_queda_registrado(
    post, add_account, repository, email, password, active, known, result
):
    """[AUT-006] Factor, resultado, IP y `correlation_id`, sin la contraseña."""
    account = add_account(active=active)
    request_id = str(uuid.uuid4())

    post(email=email, password=password, request_id=request_id)

    assert repository.attempts == [
        {
            "user_id": account.user_id if known else None,
            "factor": "PASSWORD",
            "result": result,
            "ip": IP,
            "correlation_id": uuid.UUID(request_id),
        }
    ]


@pytest.mark.parametrize("request_id", [None, "no-es-un-uuid"], ids=["ausente", "invalido"])
def test_aut_006_sin_request_id_valido_se_genera_un_correlation_id(
    post, add_account, repository, request_id
):
    """[AUT-006] La columna es UUID: nunca se guarda texto arbitrario del llamador."""
    add_account()

    response = post(request_id=request_id)

    assert response.status_code == 200
    assert isinstance(repository.attempts[0]["correlation_id"], uuid.UUID)


def test_aut_006_si_no_se_puede_registrar_no_se_crea_la_sesion(
    add_account, repository, signing_key, verifier
):
    """[AUT-006] Fallo cerrado y error genérico (R14)."""
    from fastapi.testclient import TestClient
    from support import KID

    from app.main import create_app

    add_account()

    def fail(**_):
        raise ConnectionError("db.interna:5432 sin respuesta")

    repository.record_attempt = fail
    client = TestClient(
        create_app(
            repository=repository,
            key_resolver={KID: signing_key.public_key()}.get,
            verifier=verifier,
        ),
        raise_server_exceptions=False,
    )

    response = client.post(
        "/password",
        json={"email": EMAIL, "password": PASSWORD, "ip": IP},
        headers={"Authorization": f"Bearer {internal_token(signing_key)}"},
    )

    assert response.status_code == 500
    assert response.json() == {"error": "error_interno"}
    assert repository.sessions == []


def test_aut_006_una_llamada_rechazada_antes_de_la_credencial_no_es_un_intento(
    post, add_account, repository
):
    """[AUT-006] Sin token válido o con cuerpo inválido no hay intento que registrar."""
    add_account()

    assert post(token="no-es-un-jwt").status_code == 401
    assert post(ip="no-es-una-ip").status_code == 400
    assert repository.attempts == []
