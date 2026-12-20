"""verificar_repo.sh no deja __pycache__ (issue #26, tarea 5). python3 -B -m unittest discover infra/tests"""
import os
import pathlib
import shutil
import subprocess
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]


def caches():
    return sorted(p for p in RAIZ.rglob("__pycache__") if "node_modules" not in p.parts and ".git" not in p.parts)


class TestVerificarRepo(unittest.TestCase):
    def test_no_deja_pycache(self):
        for c in caches():
            shutil.rmtree(c)
        env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
        subprocess.run(["bash", "scripts/verificar_repo.sh"], cwd=RAIZ, env=env, capture_output=True, text=True)
        self.assertEqual([str(c.relative_to(RAIZ)) for c in caches()], [])

    def test_gitignore_excluye_pycache(self):
        self.assertIn("__pycache__/", (RAIZ / ".gitignore").read_text().splitlines())


if __name__ == "__main__":
    unittest.main()
