"""Solo `VerifyMismatchError` es un fallo de contraseña; el resto no cuenta."""

import pytest
from argon2.exceptions import VerificationError
from support import PASSWORD


class OutOfMemoryHasher:
    def verify(self, *_):
        raise VerificationError("Memory allocation error")


def test_aut_006_un_error_de_memoria_de_argon2_responde_503_sin_contar(
    login, add_account, repository, verifier
):
    """[AUT-006] [AUT-013] Sin memoria no hay veredicto: 503, sin fallo, sin intento, sin sesión."""
    account = add_account(failed_passwords=4)
    verifier._hasher = OutOfMemoryHasher()

    response = login(password="incorrecta")

    assert response.status_code == 503
    assert response.json() == {"error": "servicio_no_disponible"}
    assert repository.failures.get(account.user_id, 4) == 4
    assert account.user_id not in repository.locks
    assert repository.attempts == []
    assert repository.sessions == []


def test_aut_006_el_error_de_memoria_no_se_confunde_con_un_hash_inservible(verifier):
    """[AUT-005] Un hash corrupto sigue siendo `False`; la memoria agotada no."""
    from app.passwords import VerifierSaturated

    stored = verifier.hash(PASSWORD)
    verifier._hasher = OutOfMemoryHasher()

    with pytest.raises(VerifierSaturated):
        verifier.verify(stored, PASSWORD)


def test_aut_013_un_hash_inservible_responde_401_pero_no_cuenta_como_fallo(
    login, add_account, repository
):
    """[AUT-013] [AUT-004] Hash guardado corrupto: misma respuesta, sin incrementar el contador."""
    account = add_account(password_hash="$argon2id$basura", failed_passwords=2)
    expected = login(email="nadie@universidad.test", password="x")

    response = login(password=PASSWORD)

    assert (response.status_code, response.json()) == (expected.status_code, expected.json())
    assert repository.failures.get(account.user_id, 2) == 2
    assert repository.attempts[-1]["result"] == "FALLO_CREDENCIAL"
