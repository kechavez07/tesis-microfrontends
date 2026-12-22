"""Condiciones, consentimiento y revocación biométricos (BIO-024..026)."""

import hashlib
import re
import uuid
from datetime import UTC, datetime

import pytest
from support import NOW, internal_token

IP = "203.0.113.7"
TOKEN_BIO = "token-bio-de-prueba-sin-valor"  # noqa: S105 - ficticio


@pytest.fixture
def conditions():
    from app.conditions import current

    return current()


@pytest.fixture
def user(add_account, repository):
    """Usuario con una sesión `PENDIENTE_ENROLAMIENTO` (sin consentimiento)."""
    account = add_account(face_enrolled=False, consent_active=False)
    repository.names[account.user_id] = "Ana Torres"
    return account


def session_token(signing_key, account, *, amr=("pwd", "otp"), **claims):
    return internal_token(
        signing_key,
        sub=str(account.user_id),
        roles=["ESTUDIANTE"],
        amr=list(amr),
        **claims,
    )


@pytest.fixture
def get_conditions(client, signing_key):
    def call(account, **claims):
        token = session_token(signing_key, account, **claims)
        return client.get(
            "/condiciones/vigente",
            headers={"Authorization": f"Bearer {token}", "X-Request-Id": str(uuid.uuid4())},
        )

    return call


@pytest.fixture
def consent(client, signing_key):
    def call(account, session_id, version, *, amr=("pwd", "otp"), token=None, ip=IP):
        token = token or session_token(signing_key, account, amr=amr)
        return client.post(
            "/consentimiento",
            json={"sesion_ref": str(session_id), "version": version, "ip": ip},
            headers={"Authorization": f"Bearer {token}", "X-Request-Id": str(uuid.uuid4())},
        )

    return call


@pytest.fixture
def revoke(client, signing_key):
    def call(account, session_id, *, amr=("pwd", "face"), token_bio=TOKEN_BIO, request_id=None):
        headers = {
            "Authorization": f"Bearer {session_token(signing_key, account, amr=amr)}",
            "X-Request-Id": str(request_id or uuid.uuid4()),
        }
        if token_bio is not None:
            headers["X-Token-Bio"] = token_bio
        return client.post(
            "/consentimiento/revocacion",
            json={"sesion_ref": str(session_id), "ip": IP},
            headers=headers,
        )

    return call


# --- Condiciones vigentes ------------------------------------------------------------------


def test_bio_024_las_condiciones_vigentes_traen_version_y_texto(get_conditions, user, conditions):
    """[BIO-024] 200 `{version, texto}` del archivo versionado de la imagen."""
    response = get_conditions(user)

    assert response.status_code == 200
    assert response.json() == {"version": conditions.version, "texto": conditions.text}
    assert 1 <= len(conditions.version) <= 32
    assert conditions.text.strip()


def test_bio_024_el_texto_cubre_lo_que_exige_el_diagrama_7(conditions):
    """[BIO-024] Finalidad, dato tratado, base legal, plazo, revocación y alternativa (D10)."""
    text = conditions.text.lower()

    for required in ("finalidad", "plantilla", "consentimiento", "plazo", "revoc", "alternativa"):
        assert required in text


@pytest.mark.parametrize(
    "claims",
    [
        {"sub": "bff", "amr": None},
        {"amr": ["pwd"]},
        {"aud": "bio-svc"},
        {"act": {"sub": "admin-svc"}},
    ],
    ids=["sub-bff", "un-solo-factor", "aud-ajeno", "token-intercambiado"],
)
def test_bio_024_las_condiciones_rechazan_tokens_que_no_son_de_sesion(
    client, signing_key, user, claims
):
    """[BIO-024] [TOK-016] 401 `no_autorizado`: fallo cerrado."""
    base = {"sub": str(user.user_id), "roles": ["ESTUDIANTE"], "amr": ["pwd", "otp"]}
    merged = {k: v for k, v in (base | claims).items() if v is not None}

    response = client.get(
        "/condiciones/vigente",
        headers={"Authorization": f"Bearer {internal_token(signing_key, **merged)}"},
    )

    assert (response.status_code, response.json()) == (401, {"error": "no_autorizado"})


def test_bio_024_sin_cabecera_de_autorizacion_las_condiciones_son_401(client):
    """[BIO-024] Sin token no hay texto."""
    assert client.get("/condiciones/vigente").status_code == 401


# --- BIO-024: aceptar ------------------------------------------------------------------------


def expected_hash(version, text, user_id, ip, granted_at):
    material = "\n".join([version, text, str(user_id), ip, granted_at.isoformat()])
    return hashlib.sha256(material.encode()).hexdigest()


def test_bio_024_aceptar_registra_el_consentimiento_con_su_evidencia(
    consent, user, repository, conditions
):
    """[BIO-024] 204; fila con versión, IP, fecha y hash de 64 caracteres; la sesión no cambia."""
    session_id = repository.create_session(user.user_id, "PENDIENTE_ENROLAMIENTO", IP)

    response = consent(user, session_id, conditions.version)

    assert response.status_code == 204
    assert response.content == b""
    [row] = repository.consents
    granted_at = datetime.fromtimestamp(NOW, UTC)
    assert row["user_id"] == user.user_id
    assert row["version"] == conditions.version
    assert row["ip"] == IP
    assert row["granted_at"] == granted_at
    assert row["revoked_at"] is None
    assert re.fullmatch(r"[0-9a-f]{64}", row["evidence_hash"])
    assert row["evidence_hash"] == expected_hash(
        conditions.version, conditions.text, user.user_id, IP, granted_at
    )
    assert repository.session(session_id)["state"] == "PENDIENTE_ENROLAMIENTO"


def test_bio_024_la_evidencia_cambia_con_cada_dato():
    """[BIO-024] Triangula: versión, texto, usuario, IP y fecha entran en el hash."""
    from app.consent import evidence_hash

    user_id = uuid.uuid4()
    at = datetime.fromtimestamp(NOW, UTC)
    base = evidence_hash("1.0", "texto", user_id, IP, at)

    variants = {
        evidence_hash("2.0", "texto", user_id, IP, at),
        evidence_hash("1.0", "otro", user_id, IP, at),
        evidence_hash("1.0", "texto", uuid.uuid4(), IP, at),
        evidence_hash("1.0", "texto", user_id, "203.0.113.8", at),
        evidence_hash("1.0", "texto", user_id, IP, datetime.fromtimestamp(NOW + 1, UTC)),
    }
    assert base not in variants
    assert len(variants) == 5


@pytest.mark.parametrize("version", ["0.0-otra", "", "v" * 33, "1.0 "])
def test_bio_024_una_version_distinta_de_la_vigente_se_rechaza(consent, user, repository, version):
    """[BIO-024] 400 `solicitud_invalida` y no se inserta ninguna fila."""
    session_id = repository.create_session(user.user_id, "PENDIENTE_ENROLAMIENTO", IP)

    response = consent(user, session_id, version)

    assert (response.status_code, response.json()) == (400, {"error": "solicitud_invalida"})
    assert repository.consents == []


def test_bio_024_aceptar_dos_veces_no_duplica_la_fila(consent, user, repository, conditions):
    """[BIO-024] Con consentimiento vigente de esa versión, 204 sin insertar otra."""
    session_id = repository.create_session(user.user_id, "PENDIENTE_ENROLAMIENTO", IP)

    assert consent(user, session_id, conditions.version).status_code == 204
    assert consent(user, session_id, conditions.version).status_code == 204

    assert len(repository.consents) == 1


@pytest.mark.parametrize(
    ("state", "status", "body"),
    [
        ("ACTIVA", 403, {"error": "prohibido"}),
        ("PENDIENTE_TOTP", 403, {"error": "prohibido"}),
        ("REVOCADA", 401, {"error": "no_autorizado"}),
        ("EXPIRADA", 401, {"error": "no_autorizado"}),
    ],
)
def test_bio_024_solo_se_acepta_desde_pendiente_de_enrolamiento(
    consent, user, repository, conditions, state, status, body
):
    """[BIO-024] Otro estado: 403 si está viva, 401 si ya terminó; nada se inserta."""
    session_id = repository.create_session(user.user_id, state, IP)

    response = consent(user, session_id, conditions.version)

    assert (response.status_code, response.json()) == (status, body)
    assert repository.consents == []


def test_bio_024_una_sesion_ajena_o_inexistente_es_401(
    consent, user, add_account, repository, conditions
):
    """[BIO-024] [R14] Misma respuesta para ajena e inexistente."""
    other = add_account(email="otra@universidad.test")
    foreign = repository.create_session(other.user_id, "PENDIENTE_ENROLAMIENTO", IP)

    for session_id in (foreign, uuid.uuid4()):
        response = consent(user, session_id, conditions.version)
        assert (response.status_code, response.json()) == (401, {"error": "no_autorizado"})
    assert repository.consents == []


def test_bio_024_sin_otp_en_amr_no_se_acepta(consent, user, repository, conditions):
    """[BIO-024] [BIO-012] El enrolamiento exige `pwd` + `otp`: con `face`, 403."""
    session_id = repository.create_session(user.user_id, "PENDIENTE_ENROLAMIENTO", IP)

    response = consent(user, session_id, conditions.version, amr=("pwd", "face"))

    assert (response.status_code, response.json()) == (403, {"error": "prohibido"})
    assert repository.consents == []


def test_bio_024_un_token_de_presesion_no_acepta_condiciones(
    consent, client, signing_key, user, repository, conditions
):
    """[BIO-024] Sin `amr` el token no es de sesión: 401."""
    session_id = repository.create_session(user.user_id, "PENDIENTE_ENROLAMIENTO", IP)
    token = internal_token(signing_key, sub=str(user.user_id))

    response = consent(user, session_id, conditions.version, token=token)

    assert response.status_code == 401
    assert repository.consents == []


# --- BIO-025 / BIO-026: revocar --------------------------------------------------------------


@pytest.fixture
def consented(add_account, repository, conditions):
    """Usuario con rostro, consentimiento vigente y tres sesiones (dos ACTIVA y una pendiente)."""
    account = add_account(face_enrolled=True, consent_active=True)
    repository.consents.append(
        {
            "user_id": account.user_id,
            "version": conditions.version,
            "ip": IP,
            "granted_at": datetime(2026, 1, 1, tzinfo=UTC),
            "evidence_hash": "0" * 64,
            "revoked_at": None,
            "deleted_at": None,
        }
    )
    sessions = {
        "active": repository.create_session(account.user_id, "ACTIVA", IP),
        "second": repository.create_session(account.user_id, "ACTIVA", IP),
        "pending": repository.create_session(account.user_id, "PENDIENTE_ENROLAMIENTO", IP),
    }
    return account, sessions


def test_bio_025_revocar_cierra_todo_y_suprime_la_plantilla(consented, revoke, repository, bio):
    """[BIO-025] Consentimiento y sesiones revocados; `bio-svc` borra con `creadas_antes`."""
    account, sessions = consented
    stranger = repository.create_session(uuid.uuid4(), "ACTIVA", IP)
    correlation_id = uuid.uuid4()

    response = revoke(account, sessions["active"], request_id=correlation_id)

    assert response.status_code == 204
    assert response.content == b""
    [row] = repository.consents
    assert row["revoked_at"] is not None
    assert row["deleted_at"] is not None
    assert repository.find_account_by_id(account.user_id).face_enrolled is False
    for session_id in sessions.values():
        session = repository.session(session_id)
        assert (session["state"], session["reason"]) == ("REVOCADA", "REVOCACION_CONSENTIMIENTO")
    assert repository.session(stranger)["state"] == "ACTIVA"
    assert bio.calls == [
        {
            "user_id": account.user_id,
            "before": row["revoked_at"],
            "token": TOKEN_BIO,
            "correlation_id": correlation_id,
        }
    ]
    assert [(action, result) for _, action, _, result in repository.audit] == [
        ("REVOCACION_CONSENTIMIENTO", "OK"),
        ("SUPRESION_PLANTILLA", "OK"),
    ]


def test_bio_025_la_auditoria_no_lleva_datos_biometricos_ni_el_token(
    consented, revoke, repository, capfd
):
    """[BIO-025] [R11] Ni la auditoría ni los logs contienen el token de `bio-svc`."""
    account, sessions = consented

    revoke(account, sessions["active"])

    assert TOKEN_BIO not in repr(repository.audit)
    logged = capfd.readouterr()
    assert TOKEN_BIO not in logged.out + logged.err


@pytest.mark.parametrize("failure", ["rechaza", "excepcion"])
def test_bio_026_si_bio_svc_no_confirma_la_revocacion_se_completa(
    consented, revoke, repository, bio, capfd, failure
):
    """[BIO-026] 204 igualmente; `suprimida_en` nulo; sesiones revocadas; fallo en el log."""
    account, sessions = consented
    bio.ok = failure != "rechaza"
    bio.error = ConnectionError("bio-svc:8000 sin respuesta") if failure == "excepcion" else None
    correlation_id = uuid.uuid4()

    response = revoke(account, sessions["active"], request_id=correlation_id)

    assert response.status_code == 204
    [row] = repository.consents
    assert row["revoked_at"] is not None
    assert row["deleted_at"] is None
    assert repository.find_account_by_id(account.user_id).face_enrolled is False
    assert {repository.session(s)["state"] for s in sessions.values()} == {"REVOCADA"}
    assert [action for _, action, _, _ in repository.audit] == ["REVOCACION_CONSENTIMIENTO"]
    logged = capfd.readouterr().out
    assert "supresion_pendiente" in logged
    assert str(correlation_id) in logged
    assert TOKEN_BIO not in logged
    assert "sin respuesta" not in logged  # solo el tipo del error (R11, R14)


def test_bio_026_sin_token_bio_la_revocacion_se_completa_y_queda_pendiente(
    consented, revoke, repository, bio
):
    """[BIO-026] Sin `X-Token-Bio` no se puede llamar a `bio-svc`: el derecho no depende de ello."""
    account, sessions = consented

    response = revoke(account, sessions["active"], token_bio=None)

    assert response.status_code == 204
    assert bio.calls == []
    assert repository.consents[0]["revoked_at"] is not None
    assert repository.consents[0]["deleted_at"] is None


def test_bio_025_una_supresion_ya_confirmada_no_vuelve_a_llamar_a_bio_svc(
    consented, revoke, repository, bio
):
    """[BIO-025] [BIO-027] Idempotente: `revocado_en` no cambia y no hay segunda llamada."""
    account, sessions = consented
    original = datetime(2026, 2, 2, tzinfo=UTC)
    repository.consents[0] |= {"revoked_at": original, "deleted_at": original}

    response = revoke(account, sessions["active"])

    assert response.status_code == 204
    assert repository.consents[0]["revoked_at"] == original
    assert bio.calls == []
    assert repository.audit == [
        (repository.audit[0][0], "REVOCACION_CONSENTIMIENTO", repository.audit[0][2], "OK")
    ]


def test_bio_025_una_revocacion_pendiente_se_reintenta_con_el_mismo_revocado_en(
    consented, revoke, repository, bio
):
    """[BIO-025] Con `suprimida_en` nulo, la llamada vuelve a pedir el borrado con el original."""
    account, sessions = consented
    original = datetime(2026, 2, 2, tzinfo=UTC)
    repository.consents[0] |= {"revoked_at": original, "deleted_at": None}

    assert revoke(account, sessions["active"]).status_code == 204

    assert [call["before"] for call in bio.calls] == [original]
    assert repository.consents[0]["revoked_at"] == original
    assert repository.consents[0]["deleted_at"] is not None


@pytest.mark.parametrize(
    ("state", "status", "body"),
    [
        ("PENDIENTE_ENROLAMIENTO", 403, {"error": "prohibido"}),
        ("PENDIENTE_TOTP", 403, {"error": "prohibido"}),
        ("REVOCADA", 401, {"error": "no_autorizado"}),
    ],
)
def test_bio_025_solo_se_revoca_desde_una_sesion_activa(
    consented, revoke, repository, bio, state, status, body
):
    """[BIO-025] Otro estado: 403 o 401 y nada cambia (ni `bio-svc` ni las demás sesiones)."""
    account, sessions = consented
    repository.session(sessions["active"])["state"] = state

    response = revoke(account, sessions["active"])

    assert (response.status_code, response.json()) == (status, body)
    assert repository.consents[0]["revoked_at"] is None
    assert bio.calls == []
    assert repository.session(sessions["second"])["state"] == "ACTIVA"


def test_bio_025_una_sesion_ajena_no_revoca_el_consentimiento(
    consented, revoke, repository, bio, add_account
):
    """[BIO-025] [R14] Sesión de otro usuario: 401 y nada cambia."""
    account, _ = consented
    other = add_account(email="otra@universidad.test")
    foreign = repository.create_session(other.user_id, "ACTIVA", IP)

    response = revoke(account, foreign)

    assert (response.status_code, response.json()) == (401, {"error": "no_autorizado"})
    assert repository.consents[0]["revoked_at"] is None
    assert bio.calls == []
    assert repository.session(foreign)["state"] == "ACTIVA"


def test_bio_025_revocar_sin_ningun_consentimiento_cierra_sesiones_y_quita_el_rostro(
    add_account, repository, revoke, bio
):
    """[BIO-025] Enrolado antes de existir la tabla: igualmente se revoca y se intenta borrar."""
    account = add_account(face_enrolled=True, consent_active=False)
    session_id = repository.create_session(account.user_id, "ACTIVA", IP)

    response = revoke(account, session_id)

    assert response.status_code == 204
    assert repository.find_account_by_id(account.user_id).face_enrolled is False
    assert repository.session(session_id)["state"] == "REVOCADA"
    assert [call["user_id"] for call in bio.calls] == [account.user_id]


# --- AUT-023: consentimiento vigente en el cálculo --------------------------------------------


@pytest.mark.parametrize(
    ("face_enrolled", "consent_active", "required"),
    [(True, True, False), (True, False, True), (False, True, True), (False, False, True)],
)
def test_aut_023_el_perfil_exige_enrolamiento_sin_rostro_o_sin_consentimiento_vigente(
    client, signing_key, add_account, repository, face_enrolled, consent_active, required
):
    """[AUT-023] `enrolamiento_requerido` = sin rostro o sin consentimiento vigente."""
    account = add_account(face_enrolled=face_enrolled, consent_active=consent_active)
    repository.names[account.user_id] = "Ana Torres"

    response = client.get(
        "/perfil", headers={"Authorization": f"Bearer {session_token(signing_key, account)}"}
    )

    assert response.status_code == 200
    assert response.json()["enrolamiento_requerido"] is required


@pytest.mark.parametrize(
    ("face_enrolled", "consent_active", "state"),
    [
        (True, True, "ACTIVA"),
        (True, False, "PENDIENTE_ENROLAMIENTO"),
        (False, True, "PENDIENTE_ENROLAMIENTO"),
    ],
)
def test_aut_023_el_totp_no_activa_la_sesion_sin_consentimiento_vigente(
    client, signing_key, add_account, repository, face_enrolled, consent_active, state
):
    """[AUT-023] Con TOTP válido, `ACTIVA` solo si hay rostro y consentimiento vigente."""
    from types import SimpleNamespace

    from support import TOTP_SECRET, totp_code

    account = add_account(
        face_enrolled=face_enrolled, consent_active=consent_active, totp_active=True
    )
    repository.totp[account.user_id] = SimpleNamespace(
        secret=TOTP_SECRET, active=True, last_step=None
    )
    session_id = repository.create_session(account.user_id, "PENDIENTE_TOTP", IP)

    response = client.post(
        "/totp",
        json={"sesion_ref": str(session_id), "codigo": totp_code(), "ip": IP},
        headers={
            "Authorization": f"Bearer {internal_token(signing_key, sub=str(account.user_id))}"
        },
    )

    assert response.status_code == 200
    assert repository.session(session_id)["state"] == state


def test_bio_025_el_siguiente_ingreso_vuelve_a_exigir_condiciones_y_rostro(
    client, signing_key, consented, revoke, consent, repository, conditions
):
    """[BIO-025] [AUT-023] ADR-0016: tras revocar, el ingreso acaba en `PENDIENTE_ENROLAMIENTO`."""
    from types import SimpleNamespace

    from support import TOTP_SECRET, totp_code

    account, sessions = consented
    repository.totp[account.user_id] = SimpleNamespace(
        secret=TOTP_SECRET, active=True, last_step=None
    )
    revoke(account, sessions["active"])
    session_id = repository.create_session(account.user_id, "PENDIENTE_TOTP", IP)

    client.post(
        "/totp",
        json={"sesion_ref": str(session_id), "codigo": totp_code(), "ip": IP},
        headers={
            "Authorization": f"Bearer {internal_token(signing_key, sub=str(account.user_id))}"
        },
    )

    assert repository.session(session_id)["state"] == "PENDIENTE_ENROLAMIENTO"
    assert consent(account, session_id, conditions.version).status_code == 204
    assert [row["revoked_at"] is None for row in repository.consents] == [False, True]
