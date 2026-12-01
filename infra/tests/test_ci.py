"""El CI de PR construye y valida el borde antes de main. Ejecutar: python3 -B -m unittest discover infra/tests"""
import pathlib
import unittest

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

RAIZ = pathlib.Path(__file__).resolve().parents[2]


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestCiBorde(unittest.TestCase):
    def setUp(self):
        self.ci = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text())
        self.job = self.ci["jobs"].get("borde")

    def pasos(self):
        return self.job["steps"]

    def test_existe_el_job_borde_y_depende_de_changes(self):
        self.assertIsNotNone(self.job, "falta el job `borde` en ci.yml")
        self.assertIn("changes", self.job["needs"])
        self.assertIn("edge-proxy", self.job["if"])

    def test_construye_infra_edge(self):
        build = [p for p in self.pasos() if "build-push-action" in p.get("uses", "")]
        self.assertTrue(build, "no construye la imagen")
        self.assertEqual(build[0]["with"]["context"], "infra/edge")

    def test_valida_el_caddyfile_dentro_de_la_imagen(self):
        cmds = "\n".join(p.get("run", "") for p in self.pasos())
        self.assertIn("caddy validate", cmds)
        self.assertIn("--adapter caddyfile", cmds)
        self.assertIn("local/edge-proxy", cmds)

    def test_ci_ok_exige_el_borde(self):
        self.assertIn("borde", self.ci["jobs"]["ci-ok"]["needs"])


if __name__ == "__main__":
    unittest.main()
