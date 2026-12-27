"""`python -m app.crear_admin --email C`: primer administrador desde un Docker secret."""

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

from app.passwords import PasswordVerifier

SERVICE_ROOT = Path(__file__).parents[2]
ADMIN_PASSWORD = "admin-ficticio-de-prueba"  # noqa: S105
ENV_VAR = "ADMIN_PASSWORD_INICIAL_FILE"
CHILD_TABLES = (
    "intento_autenticacion",
    "sesion",
    "usuario_rol",
    "credencial_password",
    "estado_bloqueo",
    "factor_totp",
)


@pytest.fixture
def email(engine):
    value = f"admin-{uuid.uuid4()}@universidad.test"
    yield value
    with engine.begin() as connection:
        ids = {"e": value}
        for table in CHILD_TABLES:
            connection.execute(
                text(
                    f"DELETE FROM {table} WHERE usuario_id IN "  # noqa: S608 - tabla fija
                    "(SELECT id FROM usuario WHERE email = :e)"
                ),
                ids,
            )
        connection.execute(text("DELETE FROM usuario WHERE email = :e"), ids)


def run(email_arg, secret_file=None, *extra):
    values = {name: value for name, value in os.environ.items() if name != ENV_VAR}
    if secret_file is not None:
        values[ENV_VAR] = str(secret_file)
    return subprocess.run(
        [sys.executable, "-m", "app.crear_admin", "--email", email_arg, *extra],
        cwd=SERVICE_ROOT,
        env=values,
        capture_output=True,
        text=True,
        timeout=60,
    )


def rows(engine, email_value):
    query = text(
        "SELECT u.id, u.email::text AS email, u.estado::text AS estado, r.codigo::text AS rol, "
        "c.hash, c.debe_cambiar, "
        "(SELECT count(*) FROM factor_totp f WHERE f.usuario_id = u.id) AS totp "
        "FROM usuario u LEFT JOIN usuario_rol ur ON ur.usuario_id = u.id "
        "LEFT JOIN rol r ON r.id = ur.rol_id "
        "LEFT JOIN credencial_password c ON c.usuario_id = u.id WHERE u.email = :e"
    )
    with engine.connect() as connection:
        return connection.execute(query, {"e": email_value}).all()


@pytest.fixture
def secret(tmp_path):
    path = tmp_path / "admin_password_inicial"
    path.write_text(f"{ADMIN_PASSWORD}\n")
    return path


def test_aut_024_crea_el_primer_administrador_con_contraseña_temporal(engine, email, secret):
    """[AUT-024] ACTIVO, `ADMIN`, `debe_cambiar`, sin TOTP y con la contraseña del secreto."""
    result = run(email, secret)

    assert result.returncode == 0, result.stderr
    [row] = rows(engine, email)
    assert (row.estado, row.rol, row.debe_cambiar, row.totp) == ("ACTIVO", "ADMIN", True, 0)
    assert PasswordVerifier().verify(row.hash, ADMIN_PASSWORD)
    assert row.hash.startswith("$argon2id$")
    assert ADMIN_PASSWORD not in result.stdout + result.stderr


def test_aut_024_ejecutarlo_otra_vez_no_crea_otro_usuario_ni_cambia_el_hash(engine, email, secret):
    """[AUT-024] Idempotente: código 0, una sola fila y el mismo hash."""
    first = run(email, secret)
    [created] = rows(engine, email)

    second = run(email, secret)

    assert (first.returncode, second.returncode) == (0, 0), first.stderr + second.stderr
    assert rows(engine, email) == [created]
    assert ADMIN_PASSWORD not in second.stdout + second.stderr


def test_aut_024_el_correo_no_distingue_mayusculas(engine, email, secret):
    """[AUT-024] CITEXT: otra capitalización del mismo correo tampoco crea un segundo usuario."""
    assert run(email, secret).returncode == 0

    again = run(email.upper().replace("@UNIVERSIDAD.TEST", "@universidad.test"), secret)

    assert again.returncode == 0
    assert len(rows(engine, email)) == 1


def test_aut_024_un_usuario_existente_no_se_asciende_a_administrador(
    engine, email, secret, make_user
):
    """[AUT-024] Si el correo ya es de otro usuario no se toca su rol ni su contraseña."""
    user_id, _ = make_user()
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE usuario SET email = :e WHERE id = :id"), {"e": email, "id": user_id}
        )
        connection.execute(
            text(
                "INSERT INTO usuario_rol (usuario_id, rol_id) "
                "SELECT :u, id FROM rol WHERE codigo::text = 'ESTUDIANTE'"
            ),
            {"u": user_id},
        )
    before = rows(engine, email)

    result = run(email, secret)

    assert result.returncode == 0, result.stderr
    assert rows(engine, email) == before
    assert before[0].rol == "ESTUDIANTE"


@pytest.mark.parametrize(
    "content",
    [None, "", "\n", "   \n", "corta", "x" * 257],
    ids=["inexistente", "vacio", "salto", "en-blanco", "corta", "demasiado-larga"],
)
def test_aut_025_sin_un_secreto_usable_no_se_crea_nada(engine, email, tmp_path, content):
    """[AUT-025] Código ≠ 0, el mensaje nombra el secreto y nunca su valor."""
    path = tmp_path / "admin_password_inicial"
    if content is not None:
        path.write_text(content)

    result = run(email, path)

    assert result.returncode != 0
    assert ENV_VAR in result.stdout + result.stderr
    assert "corta" not in result.stdout + result.stderr
    assert rows(engine, email) == []


def test_aut_025_sin_la_variable_se_lee_el_secreto_por_defecto_y_si_falta_falla(engine, email):
    """[AUT-025] Por defecto `/run/secrets/admin_password_inicial`; ausente, falla y lo nombra."""
    if Path("/run/secrets/admin_password_inicial").exists():
        pytest.skip("el entorno de la prueba trae un secreto real")

    result = run(email)

    assert result.returncode != 0
    assert ENV_VAR in result.stdout + result.stderr
    assert rows(engine, email) == []


@pytest.mark.parametrize("bad", ["sin-arroba", "dos@@arroba.test", "con espacio@x.test", ""])
def test_aut_025_un_correo_invalido_no_crea_nada(engine, secret, bad):
    """[AUT-025] Argumento inválido: código ≠ 0 y nada escrito."""
    result = run(bad, secret)

    assert result.returncode != 0
    with engine.connect() as connection:
        found = connection.execute(
            text("SELECT count(*) FROM usuario WHERE email = :e"), {"e": bad}
        ).scalar_one()
    assert found == 0


def test_aut_025_sin_el_argumento_email_falla(secret):
    """[AUT-025] `--email` es obligatorio."""
    result = subprocess.run(
        [sys.executable, "-m", "app.crear_admin"],
        cwd=SERVICE_ROOT,
        env={**os.environ, ENV_VAR: str(secret)},
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode != 0
    assert ADMIN_PASSWORD not in result.stdout + result.stderr
