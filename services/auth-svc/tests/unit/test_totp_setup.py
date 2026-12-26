"""Configuración y confirmación del primer TOTP (AUT-020..022)."""

import base64
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from support import EMAIL, NOW, internal_token, totp_code

IP = "203.0.113.7"
GENERIC_401 = {"error": "verificacion_no_superada", "presesion_terminada": False}
TERMINATED_401 = {"error": "verificacion_no_superada", "presesion_terminada": True}


@pytest.fixture
def pending(add_account, repository):
    """Usuario sin TOTP activo y una presesión en `PENDIENTE_CONFIG_TOTP`."""

    def make(*, state="PENDIENTE_CONFIG_TOTP", email=EMAIL, **fields):
        account = add_account(email=email, totp_active=False, **fields)
        repository.user_roles[account.user_id] = ["ESTUDIANTE"]
        return account, repository.create_session(account.user_id, state, IP)

    return make


def _headers(signing_key, account, **claims):
    token = internal_token(signing_key, sub=str(account.user_id), **claims)
    return {"Authorization": f"Bearer {token}", "X-Request-Id": str(uuid.uuid4())}


@pytest.fixture
def configure(client, signing_key):
    def call(account, session_id, *, token_claims=None, **extra):
        return client.post(
            "/totp/configuracion",
            json={"sesion_ref": str(session_id)} | extra,
            headers=_headers(signing_key, account, **(token_claims or {})),
        )

    return call


@pytest.fixture
def confirm(client, signing_key):
    def call(account, session_id, code, *, token_claims=None):
        return client.post(
            "/totp/configuracion/confirmacion",
            json={"sesion_ref": str(session_id), "codigo": code, "ip": IP},
            headers=_headers(signing_key, account, **(token_claims or {})),
        )

    return call


def secret_of(uri: str) -> bytes:
    encoded = parse_qs(urlparse(uri).query)["secret"][0]
    return base64.b32decode(encoded + "=" * (-len(encoded) % 8))


# --- AUT-020: configurar ---------------------------------------------------------------------


def test_aut_020_configurar_entrega_un_secreto_provisional_de_al_menos_160_bits(
    pending, configure, repository
):
    """[AUT-020] 200 `otpauth://totp/`, secreto ≥ 160 bits, `no-store`; en la base, provisional."""
    account, session_id = pending()

    response = configure(account, session_id)

    assert response.status_code == 200
    assert set(response.json()) == {"otpauth_uri"}
    uri = response.json()["otpauth_uri"]
    assert uri.startswith("otpauth://totp/")
    assert len(secret_of(uri)) * 8 >= 160
    assert response.headers["Cache-Control"] == "no-store"
    factor = repository.get_totp(account.user_id)
    assert factor.active is False  # `activado_en` nulo
    assert factor.secret == secret_of(uri)
    assert repository.session(session_id)["state"] == "PENDIENTE_CONFIG_TOTP"


def test_aut_020_la_uri_lleva_el_correo_como_etiqueta(pending, configure):
    """[AUT-020] La app autenticadora muestra la cuenta del usuario."""
    account, session_id = pending()

    uri = configure(account, session_id).json()["otpauth_uri"]

    assert urlparse(uri).path.endswith(f":{EMAIL.replace('@', '%40')}")


def test_aut_020_una_segunda_llamada_sustituye_el_secreto_provisional(
    pending, configure, confirm, repository
):
    """[AUT-020] El secreto anterior deja de confirmar; el nuevo sí."""
    account, session_id = pending()
    first = secret_of(configure(account, session_id).json()["otpauth_uri"])
    second = secret_of(configure(account, session_id).json()["otpauth_uri"])

    assert first != second
    assert repository.get_totp(account.user_id).secret == second
    assert confirm(account, session_id, totp_code(first)).status_code == 401
    assert confirm(account, session_id, totp_code(second)).status_code == 200


def test_aut_020_ni_el_secreto_ni_la_uri_llegan_a_los_logs(pending, configure, capfd):
    """[AUT-020] [R11] Ningún log contiene el secreto (ni en base32) ni la URI."""
    account, session_id = pending()

    uri = configure(account, session_id).json()["otpauth_uri"]

    logged = capfd.readouterr()
    base32 = parse_qs(urlparse(uri).query)["secret"][0]
    for text in (logged.out, logged.err):
        assert uri not in text
        assert base32 not in text
        assert "otpauth" not in text


def test_aut_016_con_totp_activo_configurar_responde_403_sin_cambiar_nada(
    add_account, configure, repository
):
    """[AUT-016] Un secreto activo nunca se reemplaza: 403 `prohibido` y `factor_totp` igual."""
    from types import SimpleNamespace

    account = add_account(totp_active=True)
    active = SimpleNamespace(secret=b"x" * 20, active=True, last_step=7)
    repository.totp[account.user_id] = active
    session_id = repository.create_session(account.user_id, "PENDIENTE_TOTP", IP)

    response = configure(account, session_id)

    assert response.status_code == 403
    assert response.json() == {"error": "prohibido"}
    assert repository.get_totp(account.user_id) == SimpleNamespace(
        secret=b"x" * 20, active=True, last_step=7
    )


@pytest.mark.parametrize(
    "state", ["PENDIENTE_CAMBIO_PASSWORD", "PENDIENTE_TOTP", "ACTIVA", "REVOCADA"]
)
def test_aut_019_configurar_desde_otro_estado_es_401_y_no_escribe(
    pending, configure, repository, state
):
    """[AUT-019] Solo `PENDIENTE_CONFIG_TOTP`; 401 genérico y sin secreto guardado."""
    account, session_id = pending(state=state)

    response = configure(account, session_id)

    assert (response.status_code, response.json()) == (401, GENERIC_401)
    assert repository.get_totp(account.user_id) is None


def test_aut_019_configurar_con_sesion_ajena_o_inexistente_es_401(pending, configure, repository):
    """[AUT-019] [R14] Misma respuesta para ajena e inexistente."""
    account, _ = pending()
    _, foreign = pending(email="otra@universidad.test")

    for session_id in (foreign, uuid.uuid4()):
        response = configure(account, session_id)
        assert (response.status_code, response.json()) == (401, GENERIC_401)
    assert repository.get_totp(account.user_id) is None


def test_aut_022_configurar_con_la_cuenta_bloqueada_termina_la_presesion(
    pending, configure, repository
):
    """[AUT-022] Bloqueada desde otra presesión: 401 `presesion_terminada` y nada se guarda."""
    account, session_id = pending(locked_until=datetime.now(UTC) + timedelta(minutes=10))

    response = configure(account, session_id)

    assert (response.status_code, response.json()) == (401, TERMINATED_401)
    assert repository.get_totp(account.user_id) is None


@pytest.mark.parametrize(
    "claims",
    [{"sub": "bff"}, {"aud": "bio-svc"}, {"amr": ["pwd", "otp"]}, {"roles": ["ESTUDIANTE"]}],
    ids=["sub-bff", "aud-ajeno", "con-amr", "con-roles"],
)
def test_aut_020_un_token_que_no_es_de_presesion_se_rechaza(
    pending, client, signing_key, repository, claims
):
    """[AUT-020] [TOK-016] Fallo cerrado: 401 `no_autorizado` y sin secreto."""
    account, session_id = pending()
    claims = {"sub": str(account.user_id)} | claims

    response = client.post(
        "/totp/configuracion",
        json={"sesion_ref": str(session_id)},
        headers={"Authorization": f"Bearer {internal_token(signing_key, **claims)}"},
    )

    assert (response.status_code, response.json()) == (401, {"error": "no_autorizado"})
    assert repository.get_totp(account.user_id) is None


def test_aut_020_un_cuerpo_con_campos_de_mas_es_solicitud_invalida(pending, configure):
    """[AUT-020] `PeticionReto` no admite propiedades adicionales."""
    account, session_id = pending()

    response = configure(account, session_id, ip=IP)

    assert (response.status_code, response.json()) == (400, {"error": "solicitud_invalida"})


# --- AUT-021 / AUT-022: confirmar ------------------------------------------------------------


def _provision(configure, account, session_id) -> bytes:
    return secret_of(configure(account, session_id).json()["otpauth_uri"])


def test_aut_021_un_codigo_valido_activa_el_factor_y_deja_la_sesion_pendiente_de_enrolamiento(
    pending, configure, confirm, repository, assertion_key
):
    """[AUT-021] Aserción `amr = [pwd, otp]`; `activado_en`, paso usado y sesión actualizados."""
    account, session_id = pending()
    secret = _provision(configure, account, session_id)

    response = confirm(account, session_id, totp_code(secret))

    assert response.status_code == 200
    assert set(response.json()) == {"asercion"}
    claims = jwt.decode(
        response.json()["asercion"],
        assertion_key.public_key(),
        algorithms=["ES256"],
        audience="bff",
    )
    assert (claims["sub"], claims["roles"], claims["amr"]) == (
        str(account.user_id),
        ["ESTUDIANTE"],
        ["pwd", "otp"],
    )
    factor = repository.get_totp(account.user_id)
    assert (factor.active, factor.last_step) == (True, int(NOW // 30))
    session = repository.session(session_id)
    assert (session["state"], session["amr"]) == ("PENDIENTE_ENROLAMIENTO", ["pwd", "otp"])
    assert [(a["factor"], a["result"]) for a in repository.attempts] == [("TOTP", "OK")]


def test_aut_021_confirmar_pone_a_cero_los_fallos_de_totp_de_la_cuenta(
    pending, configure, confirm, repository
):
    """[AUT-021] Un acierto reinicia el contador de la cuenta, como en `/totp`."""
    account, session_id = pending()
    secret = _provision(configure, account, session_id)
    assert confirm(account, session_id, totp_code(secret, offset=9)).status_code == 401
    assert repository.totp_failures[account.user_id] == 1

    assert confirm(account, session_id, totp_code(secret)).status_code == 200

    assert repository.totp_failures[account.user_id] == 0


@pytest.mark.parametrize("offset", [-1, 1])
def test_aut_021_la_ventana_de_confirmacion_es_de_mas_menos_un_paso(
    pending, configure, confirm, offset
):
    """[AUT-021] Los pasos N-1 y N+1 también confirman."""
    account, session_id = pending()
    secret = _provision(configure, account, session_id)

    assert confirm(account, session_id, totp_code(secret, offset=offset)).status_code == 200


def test_aut_022_un_codigo_incorrecto_no_activa_y_cuenta_como_fallo(
    pending, configure, confirm, repository
):
    """[AUT-022] 401 genérico; `activado_en` nulo; `FALLO_CREDENCIAL`; cuenta y presesión."""
    account, session_id = pending()
    secret = _provision(configure, account, session_id)

    response = confirm(account, session_id, totp_code(secret, offset=5))

    assert (response.status_code, response.json()) == (401, GENERIC_401)
    assert repository.get_totp(account.user_id).active is False
    assert [(a["factor"], a["result"]) for a in repository.attempts] == [
        ("TOTP", "FALLO_CREDENCIAL")
    ]
    assert repository.session_failures[session_id] == 1
    assert repository.totp_failures[account.user_id] == 1
    assert repository.session(session_id)["state"] == "PENDIENTE_CONFIG_TOTP"


def test_aut_022_el_fallo_registra_contador_e_intento_en_una_sola_llamada(
    pending, configure, confirm, repository, monkeypatch
):
    """[AUT-022] [AUT-011] La confirmación comparte el camino de fallo unificado (#204)."""
    account, session_id = pending()
    secret = _provision(configure, account, session_id)

    def separate(*_, **__):
        raise AssertionError("el intento de un fallo no se escribe en una transacción aparte")

    monkeypatch.setattr(repository, "record_attempt", separate)

    response = confirm(account, session_id, totp_code(secret, offset=5))

    assert (response.status_code, response.json()) == (401, GENERIC_401)
    assert repository.session_failures[session_id] == 1
    assert [(a["factor"], a["result"]) for a in repository.attempts] == [
        ("TOTP", "FALLO_CREDENCIAL")
    ]


def test_aut_022_el_quinto_fallo_termina_la_presesion(pending, configure, confirm, repository):
    """[AUT-022] [AUT-011] Al quinto fallo `presesion_terminada = true`; antes, `false`."""
    account, session_id = pending()
    secret = _provision(configure, account, session_id)
    wrong = totp_code(secret, offset=5)

    first_four = [confirm(account, session_id, wrong).json() for _ in range(4)]
    fifth = confirm(account, session_id, wrong)

    assert first_four == [GENERIC_401] * 4
    assert (fifth.status_code, fifth.json()) == (401, TERMINATED_401)
    assert repository.get_totp(account.user_id).active is False


def test_aut_022_sin_secreto_provisional_se_rechaza_y_cuenta_como_fallo(
    pending, confirm, repository
):
    """[AUT-022] Nunca se llamó a configurar: 401 y el fallo se registra."""
    account, session_id = pending()

    response = confirm(account, session_id, "123456")

    assert (response.status_code, response.json()) == (401, GENERIC_401)
    assert repository.get_totp(account.user_id) is None
    assert repository.attempts[-1]["result"] == "FALLO_CREDENCIAL"
    assert repository.totp_failures[account.user_id] == 1


def test_aut_022_con_la_cuenta_bloqueada_un_codigo_valido_no_activa(
    pending, configure, confirm, repository
):
    """[AUT-022] Bloqueada desde otra presesión: 401 terminada, `activado_en` nulo, sin aserción."""
    account, session_id = pending()
    secret = _provision(configure, account, session_id)
    repository.locks[account.user_id] = datetime.now(UTC) + timedelta(minutes=10)

    response = confirm(account, session_id, totp_code(secret))

    assert (response.status_code, response.json()) == (401, TERMINATED_401)
    assert "asercion" not in response.text
    assert repository.get_totp(account.user_id).active is False
    assert repository.session(session_id)["state"] == "PENDIENTE_CONFIG_TOTP"


@pytest.mark.parametrize("state", ["PENDIENTE_TOTP", "PENDIENTE_ROSTRO", "ACTIVA", "REVOCADA"])
def test_aut_019_confirmar_desde_otro_estado_no_activa_nada(
    pending, configure, confirm, repository, state
):
    """[AUT-019] Fuera de `PENDIENTE_CONFIG_TOTP`: 401 sin intento ni contador."""
    account, session_id = pending()
    secret = _provision(configure, account, session_id)
    repository.session(session_id)["state"] = state

    response = confirm(account, session_id, totp_code(secret))

    assert (response.status_code, response.json()) == (401, GENERIC_401)
    assert repository.get_totp(account.user_id).active is False
    assert repository.attempts == []
    assert repository.totp_failures.get(account.user_id, 0) == 0


def test_aut_021_un_secreto_ya_activo_no_se_confirma_otra_vez(
    pending, configure, confirm, repository
):
    """[AUT-021] Un paso ya consumido no activa una segunda vez ni da otra aserción."""
    account, session_id = pending()
    secret = _provision(configure, account, session_id)
    assert confirm(account, session_id, totp_code(secret)).status_code == 200
    other = repository.create_session(account.user_id, "PENDIENTE_CONFIG_TOTP", IP)

    response = confirm(account, other, totp_code(secret))

    assert response.status_code == 401
    assert repository.session(other)["state"] == "PENDIENTE_CONFIG_TOTP"


@pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", "١٢٣٤٥٦"])
def test_aut_021_un_codigo_mal_formado_es_solicitud_invalida(pending, confirm, code):
    """[AUT-021] Seis dígitos ASCII; el resto, 400 sin tocar nada."""
    account, session_id = pending()

    response = confirm(account, session_id, code)

    assert (response.status_code, response.json()) == (400, {"error": "solicitud_invalida"})
