"""`POST /sesiones/{sesion_ref}/revocacion`: registro del logout (SES-012)."""

import uuid

import pytest
from support import internal_token

IP = "203.0.113.7"
NOT_FOUND = {"error": "no_encontrado"}


@pytest.fixture
def revoke(client, signing_key):
    def call(user_id, session_id, *, body=None, amr=("pwd", "otp"), token=None):
        token = token or internal_token(
            signing_key, sub=str(user_id), roles=["ESTUDIANTE"], amr=list(amr)
        )
        return client.post(
            f"/sesiones/{session_id}/revocacion",
            json={"motivo": "LOGOUT"} if body is None else body,
            headers={"Authorization": f"Bearer {token}", "X-Request-Id": str(uuid.uuid4())},
        )

    return call


@pytest.mark.parametrize("amr", [("pwd", "otp"), ("pwd", "face")], ids=["otp", "face"])
@pytest.mark.parametrize("state", ["ACTIVA", "PENDIENTE_ENROLAMIENTO"])
def test_ses_012_el_logout_revoca_la_sesion(revoke, repository, state, amr):
    """[SES-012] Los dos estados con los que el `bff` hace logout: 204 y solo esa fila cambia."""
    user_id = uuid.uuid4()
    session_id = repository.create_session(user_id, state, IP)
    other = repository.create_session(user_id, "ACTIVA", IP)

    response = revoke(user_id, session_id, amr=amr)

    assert response.status_code == 204
    assert response.content == b""
    row = repository.session(session_id)
    assert (row["state"], row["reason"]) == ("REVOCADA", "LOGOUT")
    assert row["revoked_at"] is not None
    assert repository.session(other)["state"] == "ACTIVA"


def test_ses_012_repetir_el_logout_no_cambia_revocada_en(revoke, repository):
    """[SES-012] Idempotente: 204 y la marca de tiempo es la de la primera revocación."""
    user_id = uuid.uuid4()
    session_id = repository.create_session(user_id, "ACTIVA", IP)
    assert revoke(user_id, session_id).status_code == 204
    first = dict(repository.session(session_id))

    assert revoke(user_id, session_id).status_code == 204

    assert repository.session(session_id) == first


def test_ses_012_una_sesion_ajena_y_una_inexistente_reciben_el_mismo_404(revoke, repository):
    """[SES-012] [R14] No se distinguen y la sesión ajena no cambia."""
    foreign = repository.create_session(uuid.uuid4(), "ACTIVA", IP)
    before = dict(repository.session(foreign))
    caller = uuid.uuid4()

    responses = [revoke(caller, foreign), revoke(caller, uuid.uuid4())]

    assert [(r.status_code, r.json()) for r in responses] == [(404, NOT_FOUND)] * 2
    assert repository.session(foreign) == before


@pytest.mark.parametrize(
    "body",
    [{}, {"motivo": "DESACTIVACION"}, {"motivo": "LOGOUT", "ip": IP}],
    ids=["sin-motivo", "otro-motivo", "campo-de-mas"],
)
def test_ses_012_logout_es_el_unico_motivo(revoke, repository, body):
    """[SES-012] 400 `solicitud_invalida` y la sesión sigue viva."""
    user_id = uuid.uuid4()
    session_id = repository.create_session(user_id, "ACTIVA", IP)

    response = revoke(user_id, session_id, body=body)

    assert response.status_code == 400
    assert response.json() == {"error": "solicitud_invalida"}
    assert repository.session(session_id)["state"] == "ACTIVA"


@pytest.mark.parametrize(
    "claims",
    [
        {"sub": "bff"},
        {"sub": "bff", "roles": ["ESTUDIANTE"], "amr": ["pwd", "otp"]},
        {"aud": "bio-svc", "amr": ["pwd", "otp"]},
        {},
        {"amr": ["pwd", "otp"], "act": {"sub": "admin-svc"}},
    ],
    ids=["sub-bff", "sub-bff-con-amr", "aud-ajeno", "de-presesion", "intercambiado"],
)
def test_tok_016_un_token_que_no_es_de_la_sesion_se_rechaza(
    revoke, signing_key, repository, claims
):
    """[TOK-016] [SES-012] 401 y la sesión sigue viva."""
    user_id = uuid.uuid4()
    session_id = repository.create_session(user_id, "ACTIVA", IP)

    token = internal_token(signing_key, **({"sub": str(user_id)} | claims))
    response = revoke(user_id, session_id, token=token)

    assert response.status_code == 401
    assert response.json() == {"error": "no_autorizado"}
    assert repository.session(session_id)["state"] == "ACTIVA"
