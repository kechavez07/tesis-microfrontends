"""Bloqueo de la cuenta por contraseñas fallidas: 5 → 15 min (AUT-013)."""

from datetime import UTC, datetime, timedelta

from support import EMAIL, PASSWORD

LOCK = timedelta(minutes=15)


def test_aut_013_el_quinto_fallo_bloquea_la_cuenta_15_minutos(login, add_account, repository):
    """[AUT-013] [AUT-006] Con 4 fallos, el quinto bloquea y se registra BLOQUEADO."""
    account = add_account(failed_passwords=4)

    response = login(password="incorrecta")

    assert response.status_code == 401
    locked_until = repository.locks.get(account.user_id)
    assert locked_until is not None, "el quinto fallo debe fijar cuenta_bloqueada_hasta"
    assert abs((locked_until - datetime.now(UTC)) - LOCK) < timedelta(seconds=5)
    assert [a["result"] for a in repository.attempts] == ["BLOQUEADO"]
    assert repository.attempts[0]["factor"] == "PASSWORD"
    assert repository.sessions == []
    assert repository.failures.get(account.user_id) == 0, "al bloquear el contador se reinicia"


def test_aut_013_vencido_el_bloqueo_hay_cinco_intentos_nuevos(login, add_account, repository):
    """[AUT-013] ADR-0018: tras el bloqueo vencido, cuatro fallos no bloquean y el quinto sí."""
    account = add_account(failed_passwords=4)
    login(password="incorrecta")  # quinto fallo: bloquea y reinicia
    repository.locks[account.user_id] = datetime.now(UTC) - timedelta(seconds=1)

    for _ in range(4):
        assert login(password="incorrecta").status_code == 401
    assert repository.locks[account.user_id] < datetime.now(UTC), "aún no debe bloquear"
    login(password="incorrecta")

    assert repository.locks[account.user_id] > datetime.now(UTC)


def test_aut_013_un_fallo_antes_del_quinto_solo_incrementa(login, add_account, repository):
    """[AUT-013] Con 3 fallos, el cuarto cuenta pero no bloquea."""
    account = add_account(failed_passwords=3)

    response = login(password="incorrecta")

    assert response.status_code == 401
    assert repository.failures.get(account.user_id, 0) == 4
    assert account.user_id not in repository.locks
    assert [a["result"] for a in repository.attempts] == ["FALLO_CREDENCIAL"]


def test_aut_013_durante_el_bloqueo_la_correcta_responde_igual_y_verifica_argon2(
    login, add_account, repository, verifier
):
    """[AUT-013] [AUT-004] [AUT-005] Misma respuesta, sin sesión y Argon2id contra el hash real."""
    account = add_account(locked_until=datetime.now(UTC) + LOCK)
    wrong = login(email="nadie@universidad.test", password="incorrecta")
    verified = []
    real = verifier._hasher

    class Spy:
        def verify(self, password_hash, password):
            verified.append(password_hash)
            return real.verify(password_hash, password)

    verifier._hasher = Spy()

    response = login(password=PASSWORD)

    assert (response.status_code, response.json()) == (wrong.status_code, wrong.json())
    assert "set-cookie" not in response.headers
    assert repository.sessions == []
    assert verified == [account.password_hash]
    assert repository.attempts[-1]["result"] == "BLOQUEADO"


def test_aut_013_el_bloqueo_no_se_extiende_con_mas_intentos(login, add_account, repository):
    """[AUT-013] Un intento durante el bloqueo no mueve `cuenta_bloqueada_hasta` ni cuenta."""
    until = datetime.now(UTC) + timedelta(minutes=3)
    add_account(locked_until=until, failed_passwords=5)

    login(password="incorrecta")

    stored = repository.find_account(EMAIL)
    assert stored.locked_until == until, "el bloqueo vigente no debe moverse"
    assert stored.failed_passwords == 5, "durante el bloqueo no se cuentan más fallos"


def test_aut_013_pasado_el_bloqueo_la_correcta_entra_y_pone_el_contador_a_cero(
    login, add_account, repository
):
    """[AUT-013] Bloqueo vencido: 200 y `fallos_password = 0`."""
    account = add_account(locked_until=datetime.now(UTC) - timedelta(seconds=1), failed_passwords=5)

    response = login(password=PASSWORD)

    assert response.status_code == 200
    assert repository.failures.get(account.user_id, 5) == 0
    assert [a["result"] for a in repository.attempts] == ["OK"]


def test_aut_013_una_contrasena_correcta_reinicia_los_fallos(login, add_account, repository):
    """[AUT-013] Los fallos son consecutivos: un acierto los borra."""
    account = add_account(failed_passwords=3)

    assert login(password=PASSWORD).status_code == 200
    assert repository.failures.get(account.user_id, 3) == 0


def test_aut_013_una_cuenta_inexistente_no_acumula_nada(login, repository):
    """[AUT-013] [AUT-004] Sin cuenta no hay contador que incrementar."""
    response = login(email="nadie@universidad.test", password="incorrecta")

    assert response.status_code == 401
    assert repository.failures == {}
    assert repository.locks == {}


def test_aut_013_una_cuenta_inactiva_no_acumula_fallos(login, add_account, repository):
    """[AUT-013] [AUT-004] Triangula: solo cuentas activas cuentan fallos de contraseña."""
    account = add_account(active=False)

    response = login(password="incorrecta")

    assert response.status_code == 401
    assert repository.failures.get(account.user_id, 0) == 0
