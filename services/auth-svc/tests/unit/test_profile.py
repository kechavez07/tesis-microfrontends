"""`GET /perfil`: lo que el `bff` guarda en `sess:*` al activar la sesión."""

import uuid
from types import SimpleNamespace

import pytest
from support import internal_token


@pytest.fixture
def read_profile(client, signing_key):
    def call(account, **claims):
        claims = {"roles": ["ESTUDIANTE"], "amr": ["pwd", "otp"]} | claims
        token = internal_token(signing_key, sub=str(account.user_id), **claims)
        return client.get("/perfil", headers={"Authorization": f"Bearer {token}"})

    return call


@pytest.mark.parametrize(("face_enrolled", "enrollment_required"), [(True, False), (False, True)])
def test_aut_023_el_perfil_exige_enrolamiento_solo_sin_rostro_registrado(
    add_account, repository, read_profile, face_enrolled, enrollment_required
):
    """[AUT-023] `enrolamiento_requerido` es la negación de `rostro_enrolado` (INTERIM #70/#103)."""
    account = add_account(face_enrolled=face_enrolled)
    repository.names[account.user_id] = "Ana Torres"

    response = read_profile(account)

    assert response.status_code == 200
    assert response.json() == {
        "usuario_id": str(account.user_id),
        "nombre": "Ana Torres",
        "enrolamiento_requerido": enrollment_required,
    }


def test_aut_023_el_perfil_rechaza_un_token_intercambiado(add_account, repository, read_profile):
    """[AUT-023] Un token con `act` solo vale en administración (TOK-020)."""
    account = add_account()
    repository.names[account.user_id] = "Ana Torres"

    response = read_profile(account, roles=["ADMIN"], act={"sub": "admin-svc"})

    assert response.status_code == 401
    assert response.json() == {"error": "no_autorizado"}


@pytest.mark.parametrize(
    "claims",
    [{"aud": "bio-svc"}, {"amr": ["pwd"]}, {"amr": None}, {"lifetime": 301}],
    ids=str,
)
def test_aut_023_el_perfil_rechaza_un_token_que_no_es_de_sesion(
    add_account, repository, read_profile, claims
):
    """[AUT-023] Fallo cerrado: 401 genérico y sin datos del usuario."""
    account = add_account()
    repository.names[account.user_id] = "Ana Torres"

    response = read_profile(account, **claims)

    assert response.status_code == 401
    assert response.json() == {"error": "no_autorizado"}


def test_aut_023_el_perfil_sin_token_se_rechaza(client):
    """[AUT-023] Sin `Authorization` no hay perfil."""
    response = client.get("/perfil")

    assert response.status_code == 401
    assert response.json() == {"error": "no_autorizado"}


def test_aut_023_el_perfil_de_un_usuario_que_no_existe_se_rechaza(read_profile):
    """[AUT-023] Un `sub` válido sin usuario recibe el mismo 401."""
    ghost = SimpleNamespace(user_id=uuid.uuid4())

    response = read_profile(ghost)

    assert response.status_code == 401
    assert response.json() == {"error": "no_autorizado"}
