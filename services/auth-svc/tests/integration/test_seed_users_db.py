"""`python -m app.seed_users`: usuarios de prueba de `modulos-de-negocio` («Semillas»)."""

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

from app.passwords import PasswordVerifier

SERVICE_ROOT = Path(__file__).parents[2]
SEED_PASSWORD = "semilla-ficticia-de-prueba"
ENV_VAR = "SEMILLAS_PASSWORD_INICIAL_FILE"


def _id(suffix: int) -> uuid.UUID:
    return uuid.UUID(f"00000000-0000-4000-8000-000000000{suffix}")


EXPECTED = {
    _id(101): ("docente.primero@universidad.test", "Docente Primero", "DOCENTE"),
    _id(102): ("estudiante.primero.a@universidad.test", "Estudiante Primero A", "ESTUDIANTE"),
    _id(103): ("estudiante.primero.b@universidad.test", "Estudiante Primero B", "ESTUDIANTE"),
    _id(201): ("docente.segundo@universidad.test", "Docente Segundo", "DOCENTE"),
    _id(202): ("estudiante.segundo.a@universidad.test", "Estudiante Segundo A", "ESTUDIANTE"),
    _id(203): ("estudiante.segundo.b@universidad.test", "Estudiante Segundo B", "ESTUDIANTE"),
}


@pytest.fixture(autouse=True)
def without_seed_users(engine):
    """`auditoria` es solo inserción y no tiene clave foránea: no se toca."""
    ids = {"ids": list(EXPECTED)}
    with engine.begin() as connection:
        for table in (
            "intento_autenticacion",
            "sesion",
            "usuario_rol",
            "credencial_password",
            "estado_bloqueo",
        ):
            connection.execute(text(f"DELETE FROM {table} WHERE usuario_id = ANY(:ids)"), ids)
        connection.execute(text("DELETE FROM usuario WHERE id = ANY(:ids)"), ids)


def seed(secret_file):
    env = {name: value for name, value in os.environ.items() if name != ENV_VAR}
    env[ENV_VAR] = str(secret_file)
    return subprocess.run(
        [sys.executable, "-m", "app.seed_users"],
        cwd=SERVICE_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def seeded_rows(engine):
    query = text(
        "SELECT u.id, u.email::text, u.nombre_completo, u.estado::text, r.codigo::text, "
        "c.hash, c.debe_cambiar FROM usuario u "
        "JOIN usuario_rol ur ON ur.usuario_id = u.id JOIN rol r ON r.id = ur.rol_id "
        "JOIN credencial_password c ON c.usuario_id = u.id "
        "WHERE u.id = ANY(:ids) ORDER BY u.id"
    )
    with engine.connect() as connection:
        return connection.execute(query, {"ids": list(EXPECTED)}).all()


def test_adm_009_seeds_the_six_test_users_once(engine, tmp_path):
    """[ADM-009] UUID fijos, un rol, cambio obligatorio, idempotente y sin imprimir la clave."""
    secret = tmp_path / "password"
    secret.write_text(f"{SEED_PASSWORD}\n")

    first = seed(secret)
    after_first = seeded_rows(engine)
    second = seed(secret)

    assert (first.returncode, second.returncode) == (0, 0), first.stderr + second.stderr
    assert len(after_first) == len(EXPECTED)  # una fila por usuario: un solo rol
    for row in after_first:
        assert (row.email, row.nombre_completo, row.codigo) == EXPECTED[row.id]
        assert (row.estado, row.debe_cambiar) == ("ACTIVO", True)
        assert PasswordVerifier().verify(row.hash, SEED_PASSWORD)
    assert seeded_rows(engine) == after_first  # mismos hashes: la segunda carga no escribió
    for result in (first, second):
        assert SEED_PASSWORD not in result.stdout + result.stderr


@pytest.mark.parametrize("content", [None, "", "corta"], ids=["missing", "empty", "too-short"])
def test_adm_009_without_a_usable_secret_creates_nothing(engine, tmp_path, content):
    """[ADM-009] Fallo cerrado (R12); el mensaje nombra la variable, nunca el valor."""
    secret = tmp_path / "password"
    if content is not None:
        secret.write_text(content)

    result = seed(secret)

    assert result.returncode != 0
    assert ENV_VAR in result.stdout + result.stderr
    assert "corta" not in result.stdout + result.stderr
    assert seeded_rows(engine) == []
