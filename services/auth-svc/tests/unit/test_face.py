"""Orquestación del segundo factor facial y del enrolamiento (BIO, D9, D11)."""

import uuid
from datetime import UTC, datetime

import jwt
import pytest
from support import internal_token

from app.bio_client import BioUnavailable, CaptureTooLarge, Decision, InvalidChallenge

IP = "203.0.113.7"
TOKEN_BIO = "token-bio-de-prueba-sin-valor"  # noqa: S105 - ficticio
NONCE = "n" * 32
# Bytes sintéticos, no es una imagen: con saltos de línea y bytes altos para probar el multipart.
FRAME = bytes(range(256)) + b"\r\n\n\r--x\r\n" + bytes(range(255, -1, -1)) + b"\r\n"

MATCH = Decision(pad_ok=True, reto_ok=True, match=True, score=0.31)
MISMATCH = Decision(pad_ok=True, reto_ok=True, match=False, score=0.9)
PAD_FAILED = Decision(pad_ok=False, reto_ok=True, match=False, score=None)
CONTROL_FAILED = Decision(pad_ok=False, reto_ok=False, match=False, score=None)


@pytest.fixture
def user(add_account, repository):
    """Usuario enrolado y con consentimiento vigente."""
    account = add_account()
    repository.names[account.user_id] = "Ana Torres"
    return account


@pytest.fixture
def presession(repository, user):
    return repository.create_session(user.user_id, "PENDIENTE_ROSTRO", IP)


def headers(token, *, token_bio=TOKEN_BIO):
    values = {"Authorization": f"Bearer {token}", "X-Request-Id": str(uuid.uuid4())}
    if token_bio is not None:
        values["X-Token-Bio"] = token_bio
    return values


def pre_token(key, account):
    return internal_token(key, sub=str(account.user_id))


def session_token(key, account, amr=("pwd", "otp")):
    return internal_token(key, sub=str(account.user_id), roles=["ESTUDIANTE"], amr=list(amr))


def capture(session_id, frames=(FRAME,), **overrides):
    data = {
        "sesion_ref": str(session_id),
        "challenge_id": str(uuid.uuid4()),
        "nonce": NONCE,
        "ip": IP,
    }
    data.update(overrides)
    data = {name: value for name, value in data.items() if value is not None}
    files = [("frames", ("frame.jpg", frame, "image/jpeg")) for frame in frames]
    return {"data": data, "files": files}


@pytest.fixture
def verify(client, signing_key):
    def call(account, session_id, **kwargs):
        return client.post(
            "/face/verify",
            headers=headers(pre_token(signing_key, account)),
            **capture(session_id, **kwargs),
        )

    return call


@pytest.fixture
def challenge(client, signing_key):
    def call(account, session_id):
        return client.post(
            "/face/challenge",
            json={"sesion_ref": str(session_id)},
            headers=headers(pre_token(signing_key, account)),
        )

    return call


@pytest.fixture
def enroll_challenge(client, signing_key):
    def call(account, session_id, amr=("pwd", "otp")):
        return client.post(
            "/face/enroll/challenge",
            json={"sesion_ref": str(session_id)},
            headers=headers(session_token(signing_key, account, amr)),
        )

    return call


@pytest.fixture
def enroll(client, signing_key):
    def call(account, session_id, amr=("pwd", "otp")):
        return client.post(
            "/face/enroll",
            headers=headers(session_token(signing_key, account, amr)),
            **capture(session_id),
        )

    return call


# --- Reto de login -------------------------------------------------------------------------


def test_bio_001_el_reto_de_login_se_reenvia_sin_cambios(challenge, user, presession, bio):
    """[BIO-001] 201 con el reto de `bio-svc`, propósito `LOGIN` y el token reenviado."""
    response = challenge(user, presession)

    assert response.status_code == 201
    assert response.json() == bio.challenge
    [call] = bio.challenges
    assert call == (user.user_id, presession, "LOGIN", TOKEN_BIO)


@pytest.mark.parametrize("state", ["PENDIENTE_TOTP", "ACTIVA", "REVOCADA"])
def test_bio_001_solo_una_presesion_pendiente_de_rostro_recibe_reto(
    challenge, repository, user, bio, state
):
    """[BIO-001] Otro estado o sesión ajena: 401 sin llamar a `bio-svc`."""
    session_id = repository.create_session(user.user_id, state, IP)

    assert challenge(user, session_id).status_code == 401
    assert challenge(user, uuid.uuid4()).status_code == 401
    assert bio.challenges == []


def test_bio_028_sin_consentimiento_vigente_no_se_llama_a_bio_svc(
    add_account, challenge, verify, repository, bio
):
    """[BIO-028] 403 `prohibido`, sin aserción y sin contar fallo facial."""
    account = add_account(consent_active=False)
    session_id = repository.create_session(account.user_id, "PENDIENTE_ROSTRO", IP)

    for response in (challenge(account, session_id), verify(account, session_id)):
        assert (response.status_code, response.json()) == (403, {"error": "prohibido"})
    assert (bio.challenges, bio.verifications, repository.attempts) == ([], [], [])
    assert repository.face_failures == {}


# --- Verificación --------------------------------------------------------------------------


def test_bio_004_un_rostro_que_coincide_activa_la_sesion_con_amr_pwd_face(
    verify, repository, user, presession, bio, assertion_key
):
    """[BIO-004] [AUT-006] Aserción `amr = ["pwd","face"]`, sesión `ACTIVA` e intento `FACE`."""
    bio.decision = MATCH

    response = verify(user, presession, frames=(FRAME, FRAME[::-1]))

    assert response.status_code == 200
    claims = jwt.decode(
        response.json()["asercion"],
        assertion_key.public_key(),
        algorithms=["ES256"],
        audience="bff",
    )
    assert (claims["sub"], claims["amr"]) == (str(user.user_id), ["pwd", "face"])
    assert repository.session(presession)["state"] == "ACTIVA"
    assert repository.session(presession)["amr"] == ["pwd", "face"]
    [attempt] = repository.attempts
    assert (attempt["factor"], attempt["result"], attempt["score"]) == ("FACE", "OK", 0.31)
    [(sent, token)] = bio.verifications
    assert (sent.user_id, sent.session_id, sent.nonce) == (user.user_id, presession, NONCE)
    assert sent.frames == (FRAME, FRAME[::-1])  # byte a byte: nada se altera en el camino
    assert token == TOKEN_BIO


@pytest.mark.parametrize(
    ("decision", "result"),
    [(MISMATCH, "FALLO_MATCH"), (PAD_FAILED, "FALLO_PAD"), (CONTROL_FAILED, "FALLO_PAD")],
    ids=["no-coincide", "pad", "control-de-captura"],
)
def test_bio_034_un_control_fallido_cuenta_y_responde_siempre_igual(
    verify, repository, user, presession, bio, decision, result
):
    """[BIO-034] [BIO-005] 401 con cuerpo único, nunca 403; la presesión sigue pendiente."""
    bio.decision = decision

    response = verify(user, presession)

    assert (response.status_code, response.json()) == (401, {"error": "verificacion_no_superada"})
    assert repository.session(presession)["state"] == "PENDIENTE_ROSTRO"
    assert repository.face_failures[user.user_id] == (1, 1)
    [attempt] = repository.attempts
    assert (attempt["factor"], attempt["result"], attempt["score"]) == (
        "FACE",
        result,
        decision.score,
    )


@pytest.mark.parametrize(
    "decision",
    [
        Decision(pad_ok=False, reto_ok=True, match=True, score=0.1),
        Decision(pad_ok=True, reto_ok=False, match=True, score=0.1),
    ],
    ids=["sin-pad", "sin-gesto"],
)
def test_bio_004_match_sin_pad_o_sin_gesto_no_autentica(
    verify, repository, user, presession, bio, decision
):
    """[BIO-004] Fallo cerrado: hacen falta los tres controles."""
    bio.decision = decision

    assert verify(user, presession).status_code == 401
    assert repository.session(presession)["state"] == "PENDIENTE_ROSTRO"


def test_bio_002_un_nonce_invalido_responde_409_y_cuenta_como_fallo(
    verify, repository, user, presession, bio
):
    """[BIO-002] [BIO-003] 409 genérico, intento `NONCE_INVALIDO` y suma a los contadores."""
    bio.error = InvalidChallenge()

    response = verify(user, presession)

    assert (response.status_code, response.json()) == (409, {"error": "reto_invalido"})
    assert [a["result"] for a in repository.attempts] == ["NONCE_INVALIDO"]
    assert repository.face_failures[user.user_id] == (1, 1)


def test_bio_009_el_quinto_fallo_consecutivo_bloquea_30_segundos(
    verify, challenge, repository, user, presession, bio
):
    """[BIO-009] Cuatro fallos no bloquean; el quinto sí, y ni el reto ni la verificación pasan."""
    bio.decision = MISMATCH
    for _ in range(4):
        verify(user, presession)
    assert challenge(user, presession).status_code == 201

    assert verify(user, presession).status_code == 401
    bio.challenges.clear()
    bio.verifications.clear()
    bio.decision = MATCH

    for response in (challenge(user, presession), verify(user, presession)):
        assert response.status_code == 429
        assert response.json() == {"error": "bloqueado", "reintentar_en_s": 30}
        assert response.headers["retry-after"] == "30"
    assert (bio.challenges, bio.verifications) == ([], [])
    assert repository.attempts[-1]["result"] == "BLOQUEADO"
    assert repository.session(presession)["state"] == "PENDIENTE_ROSTRO"


def test_bio_010_el_fallo_cincuenta_deshabilita_la_biometria(
    verify, challenge, repository, user, presession, bio
):
    """[BIO-010] `siguiente_factor = TOTP` solo en ese fallo; después no hay reto."""
    repository.face_failures[user.user_id] = (0, 48)
    bio.decision = MISMATCH

    assert verify(user, presession).json() == {"error": "verificacion_no_superada"}
    response = verify(user, presession)

    assert (response.status_code, response.json()) == (
        401,
        {"error": "verificacion_no_superada", "siguiente_factor": "TOTP"},
    )
    assert repository.find_account_by_id(user.user_id).biometrics_disabled
    assert "BIOMETRIA_DESHABILITADA" in [entry[1] for entry in repository.audit]
    bio.challenges.clear()
    assert challenge(user, presession).status_code == 401
    assert verify(user, presession).status_code == 401
    assert bio.challenges == []


def test_bio_011_un_acierto_reinicia_los_consecutivos_y_no_los_acumulados(
    verify, repository, user, presession, bio
):
    """[BIO-011]"""
    repository.face_failures[user.user_id] = (4, 12)
    bio.decision = MATCH

    assert verify(user, presession).status_code == 200
    assert repository.face_failures[user.user_id] == (0, 12)


@pytest.mark.parametrize("error", [BioUnavailable(), OSError("bio-svc:8000 rechazó")])
def test_bio_034_si_bio_svc_no_responde_no_cuenta_fallo_ni_autentica(
    verify, repository, user, presession, bio, error
):
    """[BIO-034] 503 genérico: una avería no es una decisión biométrica."""
    bio.error = error

    response = verify(user, presession)

    assert (response.status_code, response.json()) == (503, {"error": "servicio_no_disponible"})
    assert (repository.attempts, repository.face_failures) == ([], {})
    assert repository.session(presession)["state"] == "PENDIENTE_ROSTRO"


@pytest.mark.parametrize(
    "overrides",
    [
        {"frames": ()},
        {"frames": (FRAME,) * 16},
        {"nonce": "corto"},
        {"nonce": None},
        {"challenge_id": "no-es-uuid"},
        {"ip": "no-es-ip"},
        {"usuario_ref": str(uuid.uuid4())},
    ],
    ids=["sin-fotogramas", "demasiados", "nonce-corto", "sin-nonce", "reto", "ip", "campo-extra"],
)
def test_bio_004_una_captura_fuera_de_contrato_no_llega_a_bio_svc(
    verify, repository, user, presession, bio, overrides
):
    """[BIO-004] [AUT-006] 400 sin intento ni llamada."""
    response = verify(user, presession, **overrides)

    assert (response.status_code, response.json()) == (400, {"error": "solicitud_invalida"})
    assert (bio.verifications, repository.attempts) == ([], [])


def test_bio_004_una_captura_demasiado_grande_se_corta(verify, user, presession, bio):
    """[BIO-004] R6: el límite de tamaño no depende solo del `bff`."""
    response = verify(user, presession, frames=(b"x" * 9_000_000,))

    assert response.status_code == 400
    assert bio.verifications == []


def test_bio_004_el_413_de_bio_svc_es_una_solicitud_invalida(verify, user, presession, bio):
    bio.error = CaptureTooLarge()

    assert verify(user, presession).status_code == 400


def test_bio_004_un_token_de_otra_fase_no_verifica(client, signing_key, user, presession, bio):
    """[BIO-004] [TOK-016] Un token de sesión no vale en la presesión."""
    response = client.post(
        "/face/verify",
        headers=headers(session_token(signing_key, user)),
        **capture(presession),
    )

    assert response.status_code == 401
    assert bio.verifications == []


# --- Enrolamiento --------------------------------------------------------------------------


@pytest.fixture
def newcomer(add_account, repository):
    """Sin rostro, con consentimiento vigente y sesión `PENDIENTE_ENROLAMIENTO`."""
    account = add_account(email="nueva@universidad.test", face_enrolled=False)
    repository.names[account.user_id] = "Ana Torres"
    return account


@pytest.fixture
def enrolment(repository, newcomer):
    return repository.create_session(newcomer.user_id, "PENDIENTE_ENROLAMIENTO", IP)


@pytest.mark.parametrize("state", ["PENDIENTE_ENROLAMIENTO", "ACTIVA"])
def test_bio_023_el_reto_de_enrolamiento_acepta_pendiente_y_activa(
    enroll_challenge, repository, newcomer, bio, state
):
    """[BIO-023] [BIO-019] Propósito `ENROLAMIENTO`."""
    session_id = repository.create_session(newcomer.user_id, state, IP)

    response = enroll_challenge(newcomer, session_id)

    assert (response.status_code, response.json()) == (201, bio.challenge)
    assert bio.challenges == [(newcomer.user_id, session_id, "ENROLAMIENTO", TOKEN_BIO)]


@pytest.mark.parametrize("route", ["reto", "enrolar"])
def test_bio_020_bio_012_un_login_facial_no_puede_enrolar(
    enroll_challenge, enroll, newcomer, enrolment, bio, route
):
    """[BIO-020] [BIO-012] `amr` sin `otp`: 403 sin llamar a `bio-svc`."""
    call = enroll_challenge if route == "reto" else enroll

    response = call(newcomer, enrolment, amr=("pwd", "face"))

    assert (response.status_code, response.json()) == (403, {"error": "prohibido"})
    assert (bio.challenges, bio.enrollments) == ([], [])


@pytest.mark.parametrize("route", ["reto", "enrolar"])
def test_bio_021_sin_consentimiento_no_hay_reto_ni_captura(
    enroll_challenge, enroll, add_account, repository, bio, route
):
    """[BIO-021] [BIO-013] 403 sin llamar a `bio-svc`."""
    account = add_account(face_enrolled=False, consent_active=False)
    session_id = repository.create_session(account.user_id, "PENDIENTE_ENROLAMIENTO", IP)
    call = enroll_challenge if route == "reto" else enroll

    assert call(account, session_id).status_code == 403
    assert (bio.challenges, bio.enrollments) == ([], [])


@pytest.mark.parametrize("route", ["reto", "enrolar"])
def test_bio_012_una_sesion_ajena_o_en_otro_estado_no_enrola(
    enroll_challenge, enroll, repository, newcomer, user, bio, route
):
    """[BIO-012] Recurso de otro usuario: 401; presesión propia: 403."""
    call = enroll_challenge if route == "reto" else enroll
    foreign = repository.create_session(user.user_id, "PENDIENTE_ENROLAMIENTO", IP)
    pending = repository.create_session(newcomer.user_id, "PENDIENTE_TOTP", IP)

    assert call(newcomer, foreign).status_code == 401
    assert call(newcomer, pending).status_code == 403
    assert (bio.challenges, bio.enrollments) == ([], [])


def test_bio_026_una_supresion_pendiente_se_completa_antes_del_reto(
    enroll_challenge, repository, newcomer, enrolment, bio
):
    """[BIO-026] Primero borra la plantilla antigua y la marca; luego pide el reto."""
    revoked_at = datetime(2026, 1, 1, tzinfo=UTC)
    repository.consents.append(
        {"user_id": newcomer.user_id, "revoked_at": revoked_at, "deleted_at": None}
    )

    assert enroll_challenge(newcomer, enrolment).status_code == 201
    [deletion] = bio.calls
    assert (deletion["before"], deletion["token"]) == (revoked_at, TOKEN_BIO)
    assert repository.consents[0]["deleted_at"] is not None


@pytest.mark.parametrize("outcome", ["sin-confirmar", "caido"])
def test_bio_026_sin_confirmar_la_supresion_no_hay_reto(
    enroll_challenge, repository, newcomer, enrolment, bio, outcome
):
    """[BIO-026] 503 `intente_mas_tarde` y la supresión sigue pendiente."""
    repository.consents.append(
        {"user_id": newcomer.user_id, "revoked_at": datetime.now(UTC), "deleted_at": None}
    )
    if outcome == "caido":
        bio.error = OSError("sin respuesta")
    else:
        bio.ok = False

    response = enroll_challenge(newcomer, enrolment)

    assert (response.status_code, response.json()) == (503, {"error": "intente_mas_tarde"})
    assert bio.challenges == []
    assert repository.consents[0]["deleted_at"] is None


def test_bio_012_enrolar_registra_el_rostro_y_activa_la_sesion(
    enroll, repository, newcomer, enrolment, bio
):
    """[BIO-012] 201 `ENROLADO`, `rostro_enrolado`, auditoría y sesión `ACTIVA`."""
    response = enroll(newcomer, enrolment)

    assert (response.status_code, response.json()) == (201, {"resultado": "ENROLADO"})
    assert repository.find_account_by_id(newcomer.user_id).face_enrolled
    assert repository.session(enrolment)["state"] == "ACTIVA"
    assert "ENROLAMIENTO_OK" in [entry[1] for entry in repository.audit]
    [(sent, token)] = bio.enrollments
    assert (sent.user_id, sent.session_id, sent.frames) == (newcomer.user_id, enrolment, (FRAME,))
    assert token == TOKEN_BIO


@pytest.mark.parametrize("reason", ["FALLO_PAD", "FALLO_GESTO", "FALLO_CALIDAD", "EN_REVISION"])
def test_bio_036_un_enrolamiento_no_superado_responde_siempre_igual(
    enroll, repository, newcomer, enrolment, bio, reason
):
    """[BIO-036] [BIO-014] 422 único; el motivo solo va a la auditoría."""
    bio.rejection = reason

    response = enroll(newcomer, enrolment)

    assert (response.status_code, response.json()) == (422, {"error": "enrolamiento_no_superado"})
    assert not repository.find_account_by_id(newcomer.user_id).face_enrolled
    assert repository.session(enrolment)["state"] == "PENDIENTE_ENROLAMIENTO"
    assert repository.audit[-1][1:] == ("ENROLAMIENTO", f"usuario/{newcomer.user_id}", reason)


def test_bio_022_un_nonce_de_otro_proposito_no_enrola(enroll, repository, newcomer, enrolment, bio):
    """[BIO-022] El 409 de `bio-svc` se reenvía y nada cambia."""
    bio.error = InvalidChallenge()

    response = enroll(newcomer, enrolment)

    assert (response.status_code, response.json()) == (409, {"error": "reto_invalido"})
    assert repository.session(enrolment)["state"] == "PENDIENTE_ENROLAMIENTO"
    assert repository.face_failures == {}  # solo el login cuenta fallos


def test_bio_026_la_plantilla_se_crea_con_el_consentimiento_retenido(
    enroll, repository, newcomer, enrolment, bio
):
    """[BIO-026] La revocación no puede colarse entre la comprobación y la plantilla."""
    held = []
    bio.on_enroll = lambda: held.append(repository.consent_held)

    assert enroll(newcomer, enrolment).status_code == 201
    assert (held, repository.consent_held) == ([True], False)


def test_bio_012_si_la_sesion_se_cierra_durante_el_enrolamiento_no_se_activa(
    enroll, repository, newcomer, enrolment, bio
):
    """[BIO-012] Fallo cerrado: 403 y sin `rostro_enrolado`."""
    bio.on_enroll = lambda: repository.session(enrolment).update(state="REVOCADA")

    assert enroll(newcomer, enrolment).status_code == 403
    assert not repository.find_account_by_id(newcomer.user_id).face_enrolled
