"""Bloqueo por contraseña, primer ingreso y rehash contra PostgreSQL real."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from argon2 import PasswordHasher
from sqlalchemy import text
from support import KID, PASSWORD, ec_key, internal_token

LIMIT = 5
LOCK = timedelta(minutes=15)


@pytest.fixture
def repository(engine):
    from app.repository import SqlRepository

    return SqlRepository(engine)


@pytest.fixture
def make_user(engine):
    from app.passwords import PasswordVerifier

    verifier = PasswordVerifier()

    def make(*, password_hash=None, must_change=False, totp=False, failures=None):
        user_id = uuid.uuid4()
        email = f"{user_id}@universidad.test"
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO usuario (id, email, nombre_completo, estado) "
                    "VALUES (:id, :email, 'Persona de prueba', 'ACTIVO')"
                ),
                {"id": user_id, "email": email},
            )
            connection.execute(
                text(
                    "INSERT INTO credencial_password (usuario_id, hash, debe_cambiar) "
                    "VALUES (:id, :hash, :must_change)"
                ),
                {
                    "id": user_id,
                    "hash": password_hash or verifier.hash(PASSWORD),
                    "must_change": must_change,
                },
            )
            if failures is not None:
                connection.execute(
                    text(
                        "INSERT INTO estado_bloqueo (usuario_id, fallos_password) VALUES (:id, :n)"
                    ),
                    {"id": user_id, "n": failures},
                )
            if totp:
                connection.execute(
                    text(
                        "INSERT INTO factor_totp (id, usuario_id, secreto_cifrado, key_id, "
                        "activado_en) VALUES (:fid, :id, :secret, 'k1', now())"
                    ),
                    {"fid": uuid.uuid4(), "id": user_id, "secret": b"cifrado-ficticio"},
                )
        return user_id, email

    return make


@pytest.fixture
def client(repository):
    from fastapi.testclient import TestClient

    from app.main import create_app

    key = ec_key()
    http = TestClient(create_app(repository=repository, key_resolver={KID: key.public_key()}.get))
    http.headers["Authorization"] = f"Bearer {internal_token(key)}"
    return http


def _login(client, email, password):
    return client.post(
        "/password", json={"email": email, "password": password, "ip": "203.0.113.7"}
    )


def _state(engine, user_id):
    with engine.connect() as connection:
        return connection.execute(
            text(
                "SELECT fallos_password, cuenta_bloqueada_hasta "
                "FROM estado_bloqueo WHERE usuario_id = :id"
            ),
            {"id": user_id},
        ).one_or_none()


def _fail(repository, user_id):
    return repository.register_password_failure(user_id, limit=LIMIT, lock_for=LOCK)


def test_aut_013_sin_fila_en_estado_bloqueo_el_primer_fallo_la_crea(engine, repository, make_user):
    """[AUT-013] Un usuario sin `estado_bloqueo` también acumula: la sentencia inserta o suma."""
    user_id, _ = make_user()

    assert _fail(repository, user_id) is None

    row = _state(engine, user_id)
    assert (row.fallos_password, row.cuenta_bloqueada_hasta) == (1, None)


def test_aut_013_el_quinto_fallo_bloquea_15_minutos_y_los_anteriores_no(
    engine, repository, make_user
):
    """[AUT-013] El bloqueo ocurre exactamente al quinto fallo."""
    user_id, _ = make_user()

    assert [_fail(repository, user_id) for _ in range(4)] == [None] * 4
    locked_until = _fail(repository, user_id)

    assert locked_until is not None
    assert abs((locked_until - datetime.now(UTC)) - LOCK) < timedelta(seconds=10)
    assert _state(engine, user_id).fallos_password == LIMIT


def test_aut_013_fallos_concurrentes_no_se_pierden_y_bloquean_una_sola_vez(
    engine, repository, make_user
):
    """[AUT-013] 24 fallos simultáneos desde 4: contador exacto y un único `bloqueada_hasta`."""
    user_id, _ = make_user(failures=4)
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda _: _fail(repository, user_id), range(24)))

    row = _state(engine, user_id)
    assert row.fallos_password == 28, "se perdió algún incremento"
    assert all(result is not None for result in results)
    assert set(results) == {row.cuenta_bloqueada_hasta}, "el bloqueo se fijó más de una vez"


def test_aut_013_un_fallo_con_el_bloqueo_vigente_no_lo_extiende(engine, repository, make_user):
    """[AUT-013] Triangula: tras el bloqueo, otro fallo cuenta pero no mueve la hora."""
    user_id, _ = make_user()
    for _ in range(LIMIT):
        locked_until = _fail(repository, user_id)

    assert _fail(repository, user_id) == locked_until
    assert _state(engine, user_id).cuenta_bloqueada_hasta == locked_until


def test_aut_013_cinco_contrasenas_incorrectas_bloquean_y_la_correcta_deja_de_entrar(
    engine, client, make_user
):
    """[AUT-013] [AUT-004] [AUT-006] De extremo a extremo con filas reales."""
    user_id, email = make_user(totp=True)

    wrong = [_login(client, email, "incorrecta") for _ in range(LIMIT)]
    correct = _login(client, email, PASSWORD)

    assert {r.status_code for r in wrong + [correct]} == {401}
    assert {r.content for r in wrong + [correct]} == {b'{"error":"credenciales_invalidas"}'}
    assert _state(engine, user_id).cuenta_bloqueada_hasta is not None
    with engine.connect() as connection:
        results = (
            connection.execute(
                text(
                    "SELECT resultado::text FROM intento_autenticacion "
                    "WHERE usuario_id = :id ORDER BY id"
                ),
                {"id": user_id},
            )
            .scalars()
            .all()
        )
        sessions = connection.execute(
            text("SELECT count(*) FROM sesion WHERE usuario_id = :id"), {"id": user_id}
        ).scalar_one()
    assert results == ["FALLO_CREDENCIAL"] * 4 + ["BLOQUEADO"] * 2
    assert sessions == 0


def test_aut_013_pasado_el_bloqueo_la_correcta_entra_y_reinicia_el_contador(
    engine, client, make_user
):
    """[AUT-013] Bloqueo vencido en la base: 200 y `fallos_password = 0`."""
    user_id, email = make_user(totp=True, failures=LIMIT)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE estado_bloqueo SET cuenta_bloqueada_hasta = now() - interval '1 second' "
                "WHERE usuario_id = :id"
            ),
            {"id": user_id},
        )

    response = _login(client, email, PASSWORD)

    assert response.status_code == 200
    assert _state(engine, user_id).fallos_password == 0


@pytest.mark.parametrize(
    ("fields", "factor", "state"),
    [
        ({"must_change": True, "totp": True}, "CAMBIO_PASSWORD", "PENDIENTE_CAMBIO_PASSWORD"),
        ({"must_change": False, "totp": False}, "CONFIGURAR_TOTP", "PENDIENTE_CONFIG_TOTP"),
        ({"must_change": False, "totp": True}, "TOTP", "PENDIENTE_TOTP"),
    ],
)
def test_aut_015_el_primer_ingreso_guarda_la_sesion_en_el_estado_del_paso(
    engine, client, make_user, fields, factor, state
):
    """[AUT-015] [AUT-003] `debe_cambiar` y `activado_en` deciden el siguiente factor."""
    user_id, email = make_user(**fields)

    response = _login(client, email, PASSWORD)

    assert response.json()["siguiente_factor"] == factor
    with engine.connect() as connection:
        stored = connection.execute(
            text("SELECT estado::text FROM sesion WHERE id = :id"),
            {"id": response.json()["sesion_ref"]},
        ).scalar_one()
    assert stored == state


def test_aut_005_el_rehash_guarda_el_hash_nuevo_sin_tocar_cambiado_en(engine, client, make_user):
    """[AUT-005] El rehash cambia `hash`, no `cambiado_en` ni `debe_cambiar`."""
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)
    user_id, email = make_user(password_hash=weak, totp=True)
    with engine.connect() as connection:
        before = connection.execute(
            text("SELECT cambiado_en FROM credencial_password WHERE usuario_id = :id"),
            {"id": user_id},
        ).scalar_one()

    assert _login(client, email, PASSWORD).status_code == 200

    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT hash, cambiado_en, debe_cambiar FROM credencial_password "
                "WHERE usuario_id = :id"
            ),
            {"id": user_id},
        ).one()
    assert row.hash != weak
    assert PasswordHasher().verify(row.hash, PASSWORD)
    assert PasswordHasher().check_needs_rehash(row.hash) is False
    assert (row.cambiado_en, row.debe_cambiar) == (before, False)


def test_aut_005_el_rehash_no_pisa_una_contrasena_cambiada_entretanto(
    repository, engine, make_user
):
    """[AUT-005] Compara y cambia: si el hash ya no es el leído, no se escribe."""
    user_id, _ = make_user(password_hash="hash-actual")

    repository.update_password_hash(user_id, "hash-que-ya-no-esta", "hash-nuevo")

    with engine.connect() as connection:
        stored = connection.execute(
            text("SELECT hash FROM credencial_password WHERE usuario_id = :id"), {"id": user_id}
        ).scalar_one()
    assert stored == "hash-actual"
