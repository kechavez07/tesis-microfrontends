import pytest
from support import PASSWORD


def test_aut_001_password_valida_crea_sesion_pendiente_de_rostro(login, add_account, repository):
    """[AUT-001] Respuesta exacta del contrato y fila `sesion` pendiente."""
    account = add_account()

    response = login()

    assert response.status_code == 200
    assert len(repository.sessions) == 1
    session = repository.sessions[0]
    assert response.json() == {
        "usuario_ref": str(account.user_id),
        "sesion_ref": str(session["id"]),
        "siguiente_factor": "FACE",
    }
    assert session["state"] == "PENDIENTE_ROSTRO"
    assert session["user_id"] == account.user_id
    assert session["ip"] == "203.0.113.7"


def test_aut_002_el_primer_factor_no_entrega_credenciales(login, add_account, repository):
    """[AUT-002] Sin aserción, token ni cookie; la sesión queda pendiente."""
    add_account()

    response = login()

    assert response.status_code == 200
    assert set(response.json()) == {"usuario_ref", "sesion_ref", "siguiente_factor"}
    assert "set-cookie" not in response.headers
    assert repository.sessions[0]["state"].startswith("PENDIENTE_")


@pytest.mark.parametrize(
    "fields",
    [{"face_enrolled": False}, {"biometrics_disabled": True}],
    ids=["sin_plantilla", "biometria_deshabilitada"],
)
def test_aut_003_sin_biometria_el_siguiente_factor_es_totp(login, add_account, repository, fields):
    """[AUT-003] Sin plantilla activa o con biometría deshabilitada."""
    add_account(**fields)

    response = login()

    assert response.json()["siguiente_factor"] == "TOTP"
    assert repository.sessions[0]["state"] == "PENDIENTE_TOTP"


def test_aut_004_inexistente_incorrecta_e_inactiva_responden_igual(login, add_account, repository):
    """[AUT-004] Mismo código y mismo cuerpo; no se crea ninguna sesión."""
    add_account()
    add_account(email="suspendida@universidad.test", active=False)

    responses = [
        login(email="nadie@universidad.test"),
        login(password="incorrecta"),
        login(email="suspendida@universidad.test", password=PASSWORD),
    ]

    assert {r.status_code for r in responses} == {401}
    assert {r.content for r in responses} == {b'{"error":"credenciales_invalidas"}'}
    assert repository.sessions == []


@pytest.mark.parametrize("email", ["nadie@universidad.test", "ana@universidad.test"])
def test_aut_005_siempre_se_ejecuta_una_verificacion_argon2id(login, add_account, verifier, email):
    """[AUT-005] La cuenta inexistente se verifica contra un hash ficticio."""
    add_account()
    calls = []
    original = verifier.verify

    def spy(password_hash, password):
        calls.append(password_hash)
        return original(password_hash, password)

    verifier.verify = spy

    login(email=email, password="incorrecta")

    assert len(calls) == 1
    assert calls[0].startswith("$argon2id$")


def test_el_hash_es_argon2id(verifier):
    password_hash = verifier.hash(PASSWORD)

    assert password_hash.startswith("$argon2id$")
    assert verifier.verify(password_hash, PASSWORD) is True
    assert verifier.verify(password_hash, "otra") is False


def test_r14_una_password_que_no_es_utf8_se_rechaza_sin_error_interno(
    client, signing_key, repository, add_account
):
    from support import internal_token

    add_account()

    response = client.post(
        "/password",
        content=b'{"email":"ana@universidad.test","password":"\\ud800","ip":"203.0.113.7"}',
        headers={
            "Authorization": f"Bearer {internal_token(signing_key)}",
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 400
    assert response.json() == {"error": "solicitud_invalida"}
    assert repository.sessions == []


def test_r14_un_cuerpo_invalido_no_devuelve_la_entrada(client, signing_key, repository):
    from support import internal_token

    response = client.post(
        "/password",
        json={"email": "no-es-correo", "password": "secreto-que-no-vuelve", "ip": "x", "otro": 1},
        headers={"Authorization": f"Bearer {internal_token(signing_key)}"},
    )

    assert response.status_code == 400
    assert response.json() == {"error": "solicitud_invalida"}
    assert repository.sessions == []
