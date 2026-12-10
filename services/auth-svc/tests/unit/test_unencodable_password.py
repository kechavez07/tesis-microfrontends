"""Una contraseña no codificable nunca cuenta como «contraseña incorrecta» en silencio."""

import uuid

import pytest
from support import EMAIL, internal_token

UNENCODABLE = "clave-\ud800"


@pytest.mark.parametrize("stored", ["valido", "ficticio", "inservible"])
def test_aut_005_verify_lanza_ante_una_contrasena_no_codificable(verifier, stored):
    """[AUT-005] Si llegara a `verify`, excepción y no `False`."""
    password_hash = {
        "valido": verifier.hash("correcta"),
        "ficticio": verifier.dummy_hash,
        "inservible": "no-es-un-hash",
    }[stored]

    with pytest.raises(UnicodeEncodeError):
        verifier.verify(password_hash, UNENCODABLE)


def test_aut_006_una_contrasena_no_codificable_no_registra_un_fallo(
    repository, add_account, verifier
):
    """[AUT-006] Sin intento `FALLO_CREDENCIAL` que cuente para un bloqueo."""
    from app.login import verify_password

    add_account()

    with pytest.raises(UnicodeEncodeError):
        verify_password(
            repository,
            verifier,
            email=EMAIL,
            password=UNENCODABLE,
            ip="203.0.113.7",
            correlation_id=uuid.uuid4(),
        )

    assert repository.attempts == []
    assert repository.sessions == []


def test_aut_005_por_http_se_rechaza_en_la_entrada_con_400(
    client, signing_key, add_account, repository
):
    """[AUT-005] La validación de entrada la detiene antes de `verify`."""
    add_account()
    # JSON en crudo: el cliente no puede serializar un sustituto suelto, el escape sí es válido.
    body = b'{"email":"ana@universidad.test","password":"clave-\\ud800","ip":"203.0.113.7"}'

    response = client.post(
        "/password",
        content=body,
        headers={
            "Authorization": f"Bearer {internal_token(signing_key)}",
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 400
    assert response.json() == {"error": "solicitud_invalida"}
    assert repository.attempts == []
