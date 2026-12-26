"""Segundo factor TOTP en `POST /totp` (RFC 6238, ventana ±1, anti-replay, límites)."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from support import TOTP_SECRET, internal_token, totp_code, totp_step

IP = "203.0.113.7"
UNIFORM_401 = {"error": "verificacion_no_superada", "presesion_terminada": False}


@pytest.fixture
def enroll(add_account, repository):
    """Usuario con TOTP y una presesión abierta."""

    def make(
        *,
        active=True,
        account_active=True,
        last_step=None,
        state="PENDIENTE_TOTP",
        roles=("ESTUDIANTE",),
        **fields,
    ):
        account = add_account(totp_active=active, active=account_active, **fields)
        repository.totp[account.user_id] = SimpleNamespace(
            secret=TOTP_SECRET, active=active, last_step=last_step
        )
        repository.user_roles[account.user_id] = list(roles)
        return account, repository.create_session(account.user_id, state, IP)

    return make


@pytest.fixture
def verify(client, signing_key):
    def call(account, session_id, code, *, token=None, request_id=None):
        token = token or internal_token(signing_key, sub=str(account.user_id))
        return client.post(
            "/totp",
            json={"sesion_ref": str(session_id), "codigo": code, "ip": IP},
            headers={
                "Authorization": f"Bearer {token}",
                "X-Request-Id": str(request_id or uuid.uuid4()),
            },
        )

    return call


def _wrong(offset=5):
    return totp_code(offset=offset)  # fuera de la ventana ±1


def test_aut_007_un_totp_valido_activa_la_sesion_con_amr_pwd_otp(
    enroll, verify, repository, assertion_key
):
    """[AUT-007] 200 con aserción `amr = [pwd, otp]` y la fila `sesion` en ACTIVA."""
    account, session_id = enroll()

    response = verify(account, session_id, totp_code())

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
    session = repository.session(session_id)
    assert (session["state"], session["amr"]) == ("ACTIVA", ["pwd", "otp"])
    assert [(a["factor"], a["result"]) for a in repository.attempts] == [("TOTP", "OK")]


def test_aut_007_tambien_se_acepta_desde_una_presesion_de_rostro(enroll, verify, repository):
    """[AUT-007] Alternativa al rostro: `PENDIENTE_ROSTRO` también admite TOTP."""
    account, session_id = enroll(state="PENDIENTE_ROSTRO")

    assert verify(account, session_id, totp_code()).status_code == 200


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_aut_007_la_ventana_es_de_mas_menos_un_paso(enroll, verify, offset):
    """[AUT-007] Los pasos N-1, N y N+1 son válidos."""
    account, session_id = enroll()

    assert verify(account, session_id, totp_code(offset=offset)).status_code == 200


@pytest.mark.parametrize("offset", [-2, 2])
def test_aut_007_fuera_de_la_ventana_se_rechaza(enroll, verify, repository, offset):
    """[AUT-007] Triangula: N-2 y N+2 no valen."""
    account, session_id = enroll()

    response = verify(account, session_id, totp_code(offset=offset))

    assert (response.status_code, response.json()) == (401, UNIFORM_401)
    assert repository.session(session_id)["state"] == "PENDIENTE_TOTP"


def test_aut_023_sin_rostro_registrado_la_sesion_queda_pendiente_de_enrolamiento(
    enroll, verify, repository
):
    """[AUT-023] TOTP válido sin plantilla: la sesión no llega a ACTIVA."""
    account, session_id = enroll(face_enrolled=False)

    response = verify(account, session_id, totp_code())

    assert response.status_code == 200
    session = repository.session(session_id)
    assert (session["state"], session["amr"]) == ("PENDIENTE_ENROLAMIENTO", ["pwd", "otp"])


def test_aut_008_un_codigo_reutilizado_se_rechaza_y_se_registra_el_fallo(
    enroll, verify, repository
):
    """[AUT-008] [AUT-006] El mismo código dos veces: la segunda, FALLO_CREDENCIAL."""
    account, first_session = enroll()
    second_session = repository.create_session(account.user_id, "PENDIENTE_TOTP", IP)
    code = totp_code()
    assert verify(account, first_session, code).status_code == 200

    response = verify(account, second_session, code)

    assert (response.status_code, response.json()) == (401, UNIFORM_401)
    assert repository.attempts[-1]["result"] == "FALLO_CREDENCIAL"
    assert repository.session(second_session)["state"] == "PENDIENTE_TOTP"


def test_aut_008_un_paso_anterior_al_ultimo_usado_tambien_se_rechaza(enroll, verify):
    """[AUT-008] Triangula: tras aceptar N, el código de N-1 (aún en ventana) no vale."""
    account, session_id = enroll(last_step=totp_step())

    assert verify(account, session_id, totp_code(offset=-1)).status_code == 401
    assert verify(account, session_id, totp_code(offset=0)).status_code == 401
    assert verify(account, session_id, totp_code(offset=1)).status_code == 200


def test_aut_006_los_intentos_de_totp_se_registran_sin_el_codigo(
    enroll, verify, repository, capsys
):
    """[AUT-006] Factor, resultado, IP y `correlation_id`; el código no aparece en ningún sitio."""
    account, session_id = enroll()
    request_id = uuid.uuid4()
    code, wrong = totp_code(), _wrong()

    verify(account, session_id, wrong, request_id=request_id)
    verify(account, session_id, code)

    first = repository.attempts[0]
    assert first == {
        "user_id": account.user_id,
        "factor": "TOTP",
        "result": "FALLO_CREDENCIAL",
        "ip": IP,
        "correlation_id": request_id,
    }
    assert repository.attempts[1]["result"] == "OK"
    everything = repr(repository.attempts) + repr(repository.audit) + capsys.readouterr().out
    assert code not in everything and wrong not in everything


def test_aut_011_cinco_fallos_en_la_presesion_la_terminan(enroll, verify, repository):
    """[AUT-011] El quinto fallo devuelve `presesion_terminada` y un código válido ya no sirve."""
    account, session_id = enroll()

    first_four = [verify(account, session_id, _wrong()) for _ in range(4)]
    fifth = verify(account, session_id, _wrong())
    later = verify(account, session_id, totp_code())

    assert [r.json() for r in first_four] == [UNIFORM_401] * 4
    assert fifth.status_code == 401
    assert fifth.json() == {**UNIFORM_401, "presesion_terminada": True}
    assert later.status_code == 401
    assert "asercion" not in later.json()
    assert repository.session(session_id)["state"] == "REVOCADA"
    assert repository.totp[account.user_id].last_step is None, "no debe consumirse el paso"


def test_aut_012_cinco_fallos_acumulados_en_la_cuenta_la_bloquean_15_minutos(
    enroll, verify, repository
):
    """[AUT-012] Cuatro fallos previos en otras presesiones; el quinto bloquea la cuenta."""
    account, session_id = enroll()
    repository.totp_failures[account.user_id] = 4

    response = verify(account, session_id, _wrong())

    assert response.json() == {**UNIFORM_401, "presesion_terminada": True}
    locked_until = repository.locks.get(account.user_id)
    assert locked_until is not None, "el quinto fallo acumulado debe bloquear la cuenta"
    assert repository.totp_failures[account.user_id] == 0, "al bloquear el contador se reinicia"
    assert abs((locked_until - datetime.now(UTC)) - timedelta(minutes=15)) < timedelta(seconds=5)
    assert (repository.attempts[-1]["factor"], repository.attempts[-1]["result"]) == (
        "TOTP",
        "BLOQUEADO",
    )


def _no_separate_attempt(*_, **__):
    raise AssertionError("el intento de un fallo no se escribe en una transacción aparte")


def test_aut_011_el_fallo_registra_contador_e_intento_en_una_sola_llamada(
    enroll, verify, repository, monkeypatch
):
    """[AUT-011] Contador de presesión e `intento_autenticacion` se confirman juntos (#204)."""
    account, session_id = enroll()
    monkeypatch.setattr(repository, "record_attempt", _no_separate_attempt)
    request_id = uuid.uuid4()

    response = verify(account, session_id, _wrong(), request_id=request_id)

    assert (response.status_code, response.json()) == (401, UNIFORM_401)
    assert repository.session_failures[session_id] == 1
    assert repository.attempts == [
        {
            "user_id": account.user_id,
            "factor": "TOTP",
            "result": "FALLO_CREDENCIAL",
            "ip": IP,
            "correlation_id": request_id,
        }
    ]


def test_aut_012_el_fallo_que_bloquea_registra_bloqueado_en_la_misma_llamada(
    enroll, verify, repository, monkeypatch
):
    """[AUT-012] El quinto fallo acumulado fija el bloqueo y el intento `BLOQUEADO` a la vez."""
    account, session_id = enroll()
    repository.totp_failures[account.user_id] = 4
    monkeypatch.setattr(repository, "record_attempt", _no_separate_attempt)

    response = verify(account, session_id, _wrong())

    assert response.json() == {**UNIFORM_401, "presesion_terminada": True}
    assert repository.locks[account.user_id] > datetime.now(UTC)
    assert [(a["factor"], a["result"]) for a in repository.attempts] == [("TOTP", "BLOQUEADO")]


def test_aut_012_durante_el_bloqueo_un_totp_valido_se_rechaza(enroll, verify, repository):
    """[AUT-012] Presesión previa, código válido y cuenta bloqueada: 401, sin sesión ni paso."""
    account, session_id = enroll(locked_until=datetime.now(UTC) + timedelta(minutes=10))

    response = verify(account, session_id, totp_code())

    assert response.status_code == 401
    assert response.json() == {**UNIFORM_401, "presesion_terminada": True}
    assert repository.session(session_id)["state"] != "ACTIVA"
    assert repository.totp[account.user_id].last_step is None


def test_aut_012_un_totp_correcto_pone_los_fallos_acumulados_a_cero(enroll, verify, repository):
    """[AUT-012] Fuera del bloqueo, un acierto reinicia `fallos_totp`."""
    account, session_id = enroll()
    repository.totp_failures[account.user_id] = 3

    assert verify(account, session_id, totp_code()).status_code == 200
    assert repository.totp_failures[account.user_id] == 0


def test_aut_007_una_presesion_ajena_no_cuenta_ni_consume_el_paso(
    enroll, verify, repository, signing_key
):
    """[AUT-007] Un token de otro usuario sobre esta `sesion_ref`: 401 sin tocar nada."""
    victim, session_id = enroll()
    other, _ = enroll(email="otra@universidad.test")
    token = internal_token(signing_key, sub=str(other.user_id))

    response = verify(victim, session_id, totp_code(), token=token)

    assert (response.status_code, response.json()) == (401, UNIFORM_401)
    assert repository.totp_failures.get(victim.user_id, 0) == 0
    assert repository.totp[victim.user_id].last_step is None
    assert repository.session(session_id)["state"] == "PENDIENTE_TOTP"
    assert repository.attempts == [], "rechazada antes de evaluar el código: no es un intento"


@pytest.mark.parametrize(
    "state", ["PENDIENTE_CONFIG_TOTP", "PENDIENTE_CAMBIO_PASSWORD", "ACTIVA", "REVOCADA"]
)
def test_aut_019_solo_las_presesiones_de_segundo_factor_admiten_totp(
    enroll, verify, repository, state
):
    """[AUT-019] Una presesión de primer ingreso no se salta pasos."""
    account, session_id = enroll(state=state)

    response = verify(account, session_id, totp_code())

    assert response.status_code == 401
    assert repository.session(session_id)["state"] == state
    assert repository.totp[account.user_id].last_step is None
    assert repository.attempts == [], "rechazada antes de evaluar el código: no es un intento"
    assert repository.totp_failures.get(account.user_id, 0) == 0


def test_aut_004_una_cuenta_suspendida_no_completa_el_segundo_factor(enroll, verify, repository):
    """[AUT-004] R4: suspendida tras la contraseña, un código válido no da aserción."""
    account, session_id = enroll(account_active=False)

    response = verify(account, session_id, totp_code())

    assert (response.status_code, response.json()) == (401, UNIFORM_401)
    assert repository.session(session_id)["state"] == "PENDIENTE_TOTP"
    assert repository.totp[account.user_id].last_step is None
    assert repository.attempts == []


def _unavailable(*_, **__):
    raise ConnectionError("dependencia sin respuesta")


@pytest.mark.parametrize("broken", ["roles", "sign_assertion", "complete_totp_success"])
def test_aut_006_si_falla_antes_de_confirmar_no_hay_ok_y_la_sesion_sigue_pendiente(
    enroll, verify, repository, monkeypatch, broken
):
    """[AUT-006] [AUT-007] Sin aserción o sin transacción no hay OK ni sesión activa."""
    account, session_id = enroll()
    if broken == "sign_assertion":
        monkeypatch.setattr("app.second_factor.sign_assertion", _unavailable)
    else:
        monkeypatch.setattr(repository, broken, _unavailable)

    response = verify(account, session_id, totp_code())

    assert (response.status_code, response.json()) == (500, {"error": "error_interno"})
    session = repository.session(session_id)
    assert (session["state"], session["amr"]) == ("PENDIENTE_TOTP", [])
    assert repository.attempts == []


def test_aut_006_si_la_presesion_se_cierra_entretanto_no_hay_asercion_y_queda_el_fallo(
    enroll, verify, repository, monkeypatch
):
    """[AUT-006] [AUT-007] La presesión se revoca mientras se firma: se descarta la aserción."""
    account, session_id = enroll()

    def revoke_meanwhile(_user_id):
        repository.session(session_id)["state"] = "REVOCADA"
        return []

    monkeypatch.setattr(repository, "roles", revoke_meanwhile)

    response = verify(account, session_id, totp_code())

    assert (response.status_code, response.json()) == (401, UNIFORM_401)
    assert [a["result"] for a in repository.attempts] == ["FALLO_CREDENCIAL"]


def test_aut_007_si_falla_el_reinicio_del_contador_el_acceso_confirmado_se_entrega(
    enroll, verify, repository, monkeypatch
):
    """[AUT-007] El reinicio va tras la transacción: su fallo no deja una sesión sin aserción."""
    account, session_id = enroll()
    monkeypatch.setattr(repository, "reset_totp_failures", _unavailable)

    response = verify(account, session_id, totp_code())

    assert response.status_code == 200
    assert "asercion" in response.json()
    assert repository.session(session_id)["state"] == "ACTIVA"
    assert [a["result"] for a in repository.attempts] == ["OK"]


def test_aut_019_un_secreto_provisional_nunca_verifica(enroll, verify, repository):
    """[AUT-019] `activado_en` nulo: el código correcto del secreto provisional no sirve."""
    account, session_id = enroll(active=False)

    assert verify(account, session_id, totp_code()).status_code == 401
    assert repository.session(session_id)["state"] == "PENDIENTE_TOTP"


@pytest.mark.parametrize(
    "claims",
    [{"sub": "bff"}, {"amr": ["pwd", "otp"]}, {"aud": "bio-svc"}],
    ids=["sub_bff", "token_de_sesion", "audiencia_ajena"],
)
def test_aut_007_un_token_que_no_es_de_presesion_se_rechaza(
    enroll, verify, repository, signing_key, claims
):
    """[AUT-007] Token interno inválido para esta fase: 401 `no_autorizado`, sin tocar nada."""
    account, session_id = enroll()
    claims = {"sub": str(account.user_id), **claims}

    response = verify(account, session_id, totp_code(), token=internal_token(signing_key, **claims))

    assert (response.status_code, response.json()) == (401, {"error": "no_autorizado"})
    assert repository.attempts == []
    assert repository.totp[account.user_id].last_step is None


@pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", "12 456", "123456\n", 123456, None])
def test_aut_007_un_codigo_mal_formado_es_400_y_no_cuenta(enroll, verify, repository, code):
    """[AUT-007] Fuera de `^[0-9]{6}$`: 400 `solicitud_invalida`, ni intento ni contador."""
    account, session_id = enroll()

    response = verify(account, session_id, code)

    assert (response.status_code, response.json()) == (400, {"error": "solicitud_invalida"})
    assert repository.attempts == []
    assert repository.totp_failures.get(account.user_id, 0) == 0
