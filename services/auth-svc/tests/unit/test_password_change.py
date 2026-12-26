"""`POST /password/cambio`: cambio de la contraseña temporal (AUT-016..018)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from support import PASSWORD, internal_token

IP = "203.0.113.7"
NEW_PASSWORD = "una-contraseña-nueva-de-prueba"
GENERIC_401 = {"error": "verificacion_no_superada", "presesion_terminada": False}


@pytest.fixture
def first_login(add_account, repository):
    """Usuario con contraseña temporal y una presesión en `PENDIENTE_CAMBIO_PASSWORD`."""

    def make(*, state="PENDIENTE_CAMBIO_PASSWORD", email=None, **fields):
        values = {"must_change_password": True, "totp_active": False} | fields
        account = add_account(**({"email": email} if email else {}), **values)
        return account, repository.create_session(account.user_id, state, IP)

    return make


@pytest.fixture
def change(client, signing_key):
    def call(account, session_id, *, actual=PASSWORD, nueva=NEW_PASSWORD, token=None, **extra):
        token = token or internal_token(signing_key, sub=str(account.user_id))
        body = {
            "sesion_ref": str(session_id),
            "password_actual": actual,
            "password_nueva": nueva,
            "ip": IP,
        } | extra
        return client.post(
            "/password/cambio",
            json=body,
            headers={"Authorization": f"Bearer {token}", "X-Request-Id": str(uuid.uuid4())},
        )

    return call


def stored(repository, account):
    return next(a for a in repository.accounts.values() if a.user_id == account.user_id)


def test_aut_016_cambiar_la_temporal_lleva_a_configurar_totp(
    first_login, change, repository, verifier
):
    """[AUT-016] 200 `CONFIGURAR_TOTP`; el hash nuevo verifica y el de la temporal ya no."""
    account, session_id = first_login()

    response = change(account, session_id)

    assert response.status_code == 200
    assert response.json() == {"siguiente_factor": "CONFIGURAR_TOTP"}
    current = stored(repository, account)
    assert verifier.verify(current.password_hash, NEW_PASSWORD)
    assert not verifier.verify(current.password_hash, PASSWORD)
    assert current.must_change_password is False
    assert repository.session(session_id)["state"] == "PENDIENTE_CONFIG_TOTP"
    assert "Set-Cookie" not in response.headers


def test_aut_016_con_totp_activo_el_siguiente_factor_es_totp(first_login, change, repository):
    """[AUT-016] Con `activado_en` no nulo nunca se vuelve a configurar: `TOTP`."""
    account, session_id = first_login(totp_active=True)

    response = change(account, session_id)

    assert response.status_code == 200
    assert response.json() == {"siguiente_factor": "TOTP"}
    assert repository.session(session_id)["state"] == "PENDIENTE_TOTP"


def test_aut_016_el_cambio_pone_a_cero_los_fallos_de_contraseña(first_login, change, repository):
    """[AUT-016] `fallos_password = 0` tras el cambio."""
    account, session_id = first_login(failed_passwords=3)

    assert change(account, session_id).status_code == 200

    assert repository.find_account_by_id(account.user_id).failed_passwords == 0


def test_aut_016_el_cambio_revoca_las_demas_sesiones_del_usuario(first_login, change, repository):
    """[AUT-016] «Cambio de contraseña … revoca todas las sesiones» (CLAUDE.md de la carpeta)."""
    account, session_id = first_login()
    other = repository.create_session(account.user_id, "PENDIENTE_TOTP", IP)
    stranger = repository.create_session(uuid.uuid4(), "PENDIENTE_TOTP", IP)

    assert change(account, session_id).status_code == 200

    assert repository.session(other)["state"] == "REVOCADA"
    assert repository.session(stranger)["state"] == "PENDIENTE_TOTP"
    assert repository.session(session_id)["state"] == "PENDIENTE_CONFIG_TOTP"


@pytest.mark.parametrize(
    "new_password",
    [PASSWORD, "a" * 11, "a" * 257, ""],
    ids=["igual-a-la-actual", "11-caracteres", "257-caracteres", "vacia"],
)
def test_aut_017_una_contraseña_nueva_fuera_de_la_politica_se_rechaza(
    first_login, change, repository, new_password
):
    """[AUT-017] 400 `solicitud_invalida`; nada cambia y no cuenta como fallo."""
    account, session_id = first_login(failed_passwords=2)
    before = stored(repository, account)

    response = change(account, session_id, nueva=new_password)

    assert response.status_code == 400
    assert response.json() == {"error": "solicitud_invalida"}
    assert stored(repository, account) == before
    assert repository.find_account_by_id(account.user_id).failed_passwords == 2
    assert repository.session(session_id)["state"] == "PENDIENTE_CAMBIO_PASSWORD"
    assert repository.attempts == []


@pytest.mark.parametrize("length", [12, 256])
def test_aut_017_los_limites_de_la_politica_son_validos(first_login, change, length):
    """[AUT-017] 12 y 256 caracteres se aceptan (la política es 12..256)."""
    account, session_id = first_login()

    assert change(account, session_id, nueva="ñ" * length).status_code == 200


def test_aut_017_una_nueva_con_sustituto_suelto_es_solicitud_invalida(
    first_login, client, signing_key, repository
):
    """[AUT-017] Un sustituto suelto (`\\ud800`) es JSON válido pero no se codifica: 400, no 500."""
    account, session_id = first_login()
    before = stored(repository, account)
    surrogates = "\\ud800" * 12  # texto JSON con escapes, no los caracteres
    body = (
        f'{{"sesion_ref":"{session_id}","password_actual":"{PASSWORD}",'
        f'"password_nueva":"{surrogates}","ip":"{IP}"}}'
    )

    response = client.post(
        "/password/cambio",
        content=body.encode(),
        headers={
            "Authorization": f"Bearer {internal_token(signing_key, sub=str(account.user_id))}",
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 400
    assert response.json() == {"error": "solicitud_invalida"}
    assert stored(repository, account) == before


def test_aut_018_una_actual_incorrecta_cuenta_como_fallo(first_login, change, repository):
    """[AUT-018] [AUT-009] Con menos de 4 fallos: 401 genérico, +1 fallo y la presesión sigue viva.

    Con la actual incorrecta el hash no cambia.
    """
    account, session_id = first_login(failed_passwords=1)
    before = stored(repository, account)

    response = change(account, session_id, actual="otra-contraseña-cualquiera")

    assert response.status_code == 401
    assert response.json() == GENERIC_401
    assert stored(repository, account) == before
    assert repository.find_account_by_id(account.user_id).failed_passwords == 2
    assert repository.session(session_id)["state"] == "PENDIENTE_CAMBIO_PASSWORD"
    assert [(a["factor"], a["result"]) for a in repository.attempts] == [
        ("PASSWORD", "FALLO_CREDENCIAL")
    ]


@pytest.mark.parametrize("actual", [None, ""], ids=["ausente", "vacia"])
def test_aut_009_sin_la_contraseña_actual_no_cambia_nada(
    first_login, client, signing_key, repository, actual
):
    """[AUT-009] 400 `solicitud_invalida` y el hash no cambia."""
    account, session_id = first_login()
    before = stored(repository, account)
    body = {"sesion_ref": str(session_id), "password_nueva": NEW_PASSWORD, "ip": IP}
    if actual is not None:
        body["password_actual"] = actual

    token = internal_token(signing_key, sub=str(account.user_id))

    response = client.post(
        "/password/cambio", json=body, headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 400
    assert response.json() == {"error": "solicitud_invalida"}
    assert stored(repository, account) == before


def test_aut_018_el_quinto_fallo_bloquea_la_cuenta_y_termina_la_presesion(
    first_login, change, repository
):
    """[AUT-018] Con `fallos_password = 4`: bloqueo de 15 min y `presesion_terminada = true`."""
    account, session_id = first_login(failed_passwords=4)

    response = change(account, session_id, actual="otra-contraseña-cualquiera")

    assert response.status_code == 401
    assert response.json() == {"error": "verificacion_no_superada", "presesion_terminada": True}
    locked_until = repository.find_account_by_id(account.user_id).locked_until
    assert locked_until is not None
    assert timedelta(minutes=14) < locked_until - datetime.now(UTC) <= timedelta(minutes=15)
    assert [(a["factor"], a["result"]) for a in repository.attempts] == [("PASSWORD", "BLOQUEADO")]


def test_aut_018_con_la_cuenta_bloqueada_una_actual_correcta_tampoco_cambia_nada(
    first_login, change, repository
):
    """[AUT-018] Bloqueada desde otra presesión: 401 terminada aunque la actual sea correcta."""
    account, session_id = first_login(locked_until=datetime.now(UTC) + timedelta(minutes=10))
    before = stored(repository, account)

    response = change(account, session_id)

    assert response.status_code == 401
    assert response.json() == {"error": "verificacion_no_superada", "presesion_terminada": True}
    assert stored(repository, account) == before
    assert before.must_change_password is True
    assert repository.session(session_id)["state"] == "PENDIENTE_CAMBIO_PASSWORD"


@pytest.mark.parametrize(
    "state", ["PENDIENTE_TOTP", "PENDIENTE_ROSTRO", "PENDIENTE_CONFIG_TOTP", "ACTIVA", "REVOCADA"]
)
def test_aut_019_una_sesion_en_otro_estado_no_puede_cambiar_la_contraseña(
    first_login, change, repository, state
):
    """[AUT-019] Solo `PENDIENTE_CAMBIO_PASSWORD`; 401 genérico y nada cambia."""
    account, session_id = first_login(state=state)
    before = stored(repository, account)

    response = change(account, session_id)

    assert response.status_code == 401
    assert response.json() == GENERIC_401
    assert stored(repository, account) == before
    assert repository.session(session_id)["state"] == state


def test_aut_019_una_sesion_ajena_o_inexistente_recibe_la_misma_respuesta(
    first_login, change, repository
):
    """[AUT-019] [R14] Ajena e inexistente no se distinguen de una contraseña incorrecta."""
    account, _ = first_login()
    _, foreign_session = first_login(email="otra@universidad.test")
    before = stored(repository, account)

    foreign = change(account, foreign_session)
    missing = change(account, uuid.uuid4())

    assert (foreign.status_code, foreign.json()) == (401, GENERIC_401)
    assert (missing.status_code, missing.json()) == (401, GENERIC_401)
    assert stored(repository, account) == before


@pytest.mark.parametrize(
    "claims",
    [{"sub": "bff"}, {"aud": "bio-svc"}, {"roles": ["ESTUDIANTE"]}, {"amr": ["pwd", "otp"]}],
    ids=["sub-bff", "aud-ajeno", "con-roles", "con-amr"],
)
def test_aut_018_un_token_que_no_es_de_presesion_se_rechaza(
    first_login, change, signing_key, repository, claims
):
    """[AUT-018] [TOK-016] Fallo cerrado: no se lee la sesión ni se toca la cuenta."""
    account, session_id = first_login()
    before = stored(repository, account)
    claims = {"sub": str(account.user_id)} | claims

    response = change(account, session_id, token=internal_token(signing_key, **claims))

    assert response.status_code == 401
    assert response.json() == {"error": "no_autorizado"}
    assert stored(repository, account) == before


def test_aut_018_la_respuesta_nunca_incluye_las_contraseñas(first_login, change):
    """[AUT-018] [R11] Ni la actual ni la nueva vuelven en el cuerpo."""
    account, session_id = first_login()

    body = change(account, session_id, actual="incorrecta-pero-larga").text

    assert "incorrecta-pero-larga" not in body
    assert NEW_PASSWORD not in body


def test_aut_017_un_cuerpo_con_campos_de_mas_es_solicitud_invalida(first_login, change):
    """[AUT-017] El esquema no admite propiedades adicionales."""
    account, session_id = first_login()

    response = change(account, session_id, rol="ADMIN")

    assert response.status_code == 400
    assert response.json() == {"error": "solicitud_invalida"}
