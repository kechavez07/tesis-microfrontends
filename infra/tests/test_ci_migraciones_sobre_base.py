"""scripts/ci_migraciones_sobre_base.sh entrega el contrato de BD (DB_*, DB_PASSWORD_FILE), no DATABASE_URL (R12, #140).
Usa un `docker` falso que registra los argumentos. Ejecutar: python3 -B -m unittest discover infra/tests"""
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts/ci_migraciones_sobre_base.sh"

DOCKER_FALSO = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$DOCKER_LOG"
"""


@unittest.skipUnless(shutil.which("jq") and shutil.which("git"), "requiere jq y git")
class TestMigracionesSobreBase(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        repo = self.tmp / "repo"
        (repo / ".github").mkdir(parents=True)
        (repo / "services/auth-svc").mkdir(parents=True)
        (repo / ".github/unidades.json").write_text(
            json.dumps({"auth-svc": {"path": "services/auth-svc", "context": "services/auth-svc"}}))
        (repo / "services/auth-svc/requirements.txt").write_text("alembic\n")
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["init", "-q"], check=True)
        subprocess.run(git + ["add", "."], check=True)
        subprocess.run(git + ["commit", "-qm", "base"], check=True)
        bin_ = self.tmp / "bin"
        bin_.mkdir()
        docker = bin_ / "docker"
        docker.write_text(DOCKER_FALSO)
        docker.chmod(0o755)
        self.log = self.tmp / "docker.log"
        env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "DOCKER_LOG": str(self.log)}
        self.res = subprocess.run(
            ["bash", str(SCRIPT), "HEAD", '["auth-svc"]'], cwd=repo, env=env,
            capture_output=True, text=True, timeout=60)
        self.migraciones = [l for l in self.log.read_text().splitlines()
                            if l.startswith("run ") and "make migrate" in l]

    def test_ejecuta_las_migraciones_de_base_y_del_pr(self):
        self.assertEqual(self.res.returncode, 0, self.res.stderr)
        self.assertEqual(len(self.migraciones), 2, self.migraciones)
        self.assertIn("base/auth-svc", self.migraciones[0])
        self.assertIn("pr/auth-svc", self.migraciones[1])

    def test_pasa_las_variables_db_y_el_fichero_de_contrasena(self):
        for l in self.migraciones:
            for esperado in ("DB_HOST=pg-auth-svc", "DB_PORT=5432", "DB_NAME=test",
                             "DB_USER=test", "DB_PASSWORD_FILE="):
                self.assertIn(f"-e {esperado}", l)

    def test_no_pasa_database_url_ni_la_contrasena_por_entorno(self):
        for l in self.migraciones:
            self.assertNotIn("DATABASE_URL", l)
            self.assertNotIn("DB_PASSWORD=", l)

    def test_monta_el_fichero_de_contrasena_en_el_contenedor(self):
        for l in self.migraciones:
            destinos = [t.split("=", 1)[1] for t in l.split() if t.startswith("DB_PASSWORD_FILE=")]
            self.assertTrue(destinos, f"no define DB_PASSWORD_FILE: {l}")
            self.assertRegex(l, r"-v \S+:" + destinos[0] + r"(:ro)?\b")


if __name__ == "__main__":
    unittest.main()
