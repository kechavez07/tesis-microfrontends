"""El squash usa el título y el cuerpo del PR (issue #26, tarea 8). Estática: no ejecuta el script contra GitHub."""
import pathlib
import re
import subprocess
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts/configurar_github.sh"


class TestConfigurarGithub(unittest.TestCase):
    def setUp(self):
        self.texto = SCRIPT.read_text()

    def test_fija_el_titulo_y_el_cuerpo_del_squash_con_gh_api(self):
        self.assertRegex(self.texto, r'gh api -X PATCH "repos/\$REPO"[^\n]*(\\\n[^\n]*)*')
        llamada = re.search(r'gh api -X PATCH "repos/\$REPO"(?:[^\n]*\\\n)*[^\n]*', self.texto)
        self.assertIsNotNone(llamada, "falta gh api -X PATCH")
        self.assertIn("squash_merge_commit_title=PR_TITLE", llamada.group(0))
        self.assertIn("squash_merge_commit_message=PR_BODY", llamada.group(0))

    def test_va_en_la_seccion_ajustes_del_repo(self):
        ajustes = self.texto.split("# --- Ajustes del repo")[1].split("# --- Etiquetas")[0]
        self.assertIn("squash_merge_commit_title=PR_TITLE", ajustes)

    def test_sintaxis_bash_valida(self):
        r = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
