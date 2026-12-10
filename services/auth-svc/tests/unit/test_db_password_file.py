"""La contraseña de la base solo entra por `DB_PASSWORD_FILE` (R12)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SERVICE = Path(__file__).parents[2]
DB = {"DB_HOST": "localhost", "DB_PORT": "5432", "DB_NAME": "auth", "DB_USER": "auth"}
URL = "postgresql://otro:clave-en-claro@localhost:5432/otra"


def _migrate_offline(env):
    """`alembic upgrade head --sql`: ejecuta `migrations/env.py` sin base de datos."""
    return subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=SERVICE,
        env={"PYTHONPATH": ":".join(sys.path), "PYTHONDONTWRITEBYTECODE": "1", **env},
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("env", [{}, DB], ids=["solo_url", "url_y_datos_sin_fichero"])
def test_r12_database_url_no_sustituye_al_fichero(env):
    result = _migrate_offline({**env, "DATABASE_URL": URL})

    assert result.returncode != 0
    assert "ConfigError" in result.stderr
    assert "clave-en-claro" not in result.stderr


def test_r12_las_migraciones_leen_el_fichero(tmp_path):
    secret = tmp_path / "db_password"
    secret.write_text("valor-ficticio")

    result = _migrate_offline({**DB, "DB_PASSWORD_FILE": str(secret), "DATABASE_URL": "basura"})

    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE usuario" in result.stdout


def _make(target, tmp_path, env):
    """Ejecuta el objetivo con `alembic` y `pytest` falsos que muestran lo que reciben."""
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    for name in ("alembic", "pytest"):
        script = fake / name
        script.write_text(
            '#!/bin/sh\necho "fichero=$DB_PASSWORD_FILE"\n'
            'echo "contenido=$(cat "$DB_PASSWORD_FILE")"\n'
        )
        script.chmod(0o755)
    result = subprocess.run(
        ["make", "--silent", "--no-print-directory", target],
        cwd=SERVICE,
        env={"PATH": f"{fake}:{os.environ['PATH']}", "TMPDIR": str(tmp_path), **env},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return dict(line.split("=", 1) for line in result.stdout.splitlines())


@pytest.mark.parametrize("target", ["migrate", "test-integration"])
def test_r12_make_pasa_la_contrasena_del_ci_a_un_fichero_temporal(tmp_path, target):
    seen = _make(target, tmp_path, {"DB_PASSWORD": "del-ci"})

    assert seen["contenido"] == "del-ci"
    assert not Path(seen["fichero"]).exists()  # se borra al terminar


@pytest.mark.parametrize("target", ["migrate", "test-integration"])
def test_r12_make_respeta_el_fichero_que_ya_viene(tmp_path, target):
    secret = tmp_path / "db_password"
    secret.write_text("del-fichero")

    seen = _make(target, tmp_path, {"DB_PASSWORD_FILE": str(secret), "DB_PASSWORD": "otra"})

    assert seen == {"fichero": str(secret), "contenido": "del-fichero"}
    assert secret.exists()
