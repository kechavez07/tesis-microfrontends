"""Rehash del hash Argon2id al iniciar sesión cuando los parámetros han cambiado."""

from argon2 import PasswordHasher
from support import PASSWORD

WEAK = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


def test_aut_005_un_hash_con_parametros_antiguos_se_rehace_al_entrar(
    login, add_account, repository, verifier
):
    """[AUT-005] Contraseña correcta con hash débil: se guarda uno con los parámetros vigentes."""
    old = WEAK.hash(PASSWORD)
    account = add_account(password_hash=old)

    response = login()

    assert response.status_code == 200
    assert len(repository.rehashed) == 1
    user_id, previous, new = repository.rehashed[0]
    assert (user_id, previous) == (account.user_id, old)
    assert verifier.verify(new, PASSWORD) is True
    assert PasswordHasher().check_needs_rehash(new) is False


def test_aut_005_con_los_parametros_vigentes_no_se_toca_el_hash(login, add_account, repository):
    """[AUT-005] Triangula: nada que rehacer."""
    add_account()

    assert login().status_code == 200
    assert repository.rehashed == []


def test_aut_005_una_contrasena_incorrecta_no_rehace_el_hash(login, add_account, repository):
    """[AUT-005] Triangula: sin acierto no hay contraseña con la que rehacerlo."""
    add_account(password_hash=WEAK.hash(PASSWORD))

    assert login(password="incorrecta").status_code == 401
    assert repository.rehashed == []


def test_aut_005_si_el_rehash_falla_el_inicio_de_sesion_sigue_adelante(
    login, add_account, repository
):
    """[AUT-005] El rehash es oportunista: un fallo al guardarlo no impide entrar."""
    add_account(password_hash=WEAK.hash(PASSWORD))
    repository.fail_rehash = True

    response = login()

    assert response.status_code == 200
    assert len(repository.sessions) == 1
