"""El CI de PR construye y valida el borde antes de main. Ejecutar: python3 -B -m unittest discover infra/tests"""
import pathlib
import re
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


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestCiAceptacion(unittest.TestCase):
    """The acceptance job must boot the whole system with the seed users loaded."""

    def setUp(self):
        ci = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text())
        self.pasos = ci["jobs"]["aceptacion"]["steps"]
        self.cmds = "\n".join(p.get("run", "") for p in self.pasos)

    def test_adm_009_playwright_sabe_donde_esta_la_contrasena_semilla(self):
        """[ADM-009] The tests read the password from the file generar.sh wrote on the runner."""
        paso = next(p for p in self.pasos if "npx playwright test" in p.get("run", ""))
        self.assertEqual(
            paso.get("env", {}).get("SEMILLAS_PASSWORD_INICIAL_FILE"),
            "${{ github.workspace }}/.secrets/semillas_password_inicial",
            "[ADM-009] el paso de Playwright no recibe la ruta de la contraseña semilla",
        )
        self.assertIn('generar.sh "$PWD/.secrets"', self.cmds)

    def test_plt_006_el_borde_recibe_cada_variable_del_caddyfile(self):
        """[PLT-006] Caddy does not start when a variable of its Caddyfile is empty."""
        usadas = set(re.findall(r"\{\$([A-Z0-9_]+)\}", (RAIZ / "infra/edge/Caddyfile").read_text()))
        override = yaml.safe_load((RAIZ / "infra/compose/docker-compose.ci.yml").read_text())
        definidas = override["services"]["edge-proxy"]["environment"]
        faltan = {v for v in usadas if not definidas.get(v)}
        self.assertEqual(faltan, set(), f"[PLT-006] edge-proxy no recibe {sorted(faltan)} en CI")

    def test_adm_009_carga_las_semillas_antes_de_las_pruebas(self):
        """[ADM-009] Seeding needs the migrated schema and the running auth-svc."""
        orden = [
            '--profile migrate run --rm "$m-migrate"',
            "exec -T auth-svc python -m app.seed_users",
            "npx playwright test",
        ]
        posiciones = [self.cmds.find(c) for c in orden]
        self.assertNotIn(-1, posiciones, f"[ADM-009] falta un paso de {orden}")
        self.assertEqual(posiciones, sorted(posiciones), "[ADM-009] pasos fuera de orden")

@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestCiComposeValido(unittest.TestCase):
    def test_plt_011_verifica_base_mas_ci(self):
        """[PLT-011] base + ci debe seguir cumpliendo [PLT-001]."""
        ci = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text())
        pasos = [p.get("run", "") for p in ci["jobs"]["compose-valido"]["steps"]]
        self.assertTrue(
            any("docker-compose.ci.yml" in p and "ci_compose.py --verificar" in p for p in pasos),
            "[PLT-011] ningún paso de compose-valido ejecuta --verificar sobre base + ci",
        )


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestCiRepositorio(unittest.TestCase):
    """Documentation (#51) and PR convention (#77) checks run on every PR."""

    def setUp(self):
        self.jobs = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text())["jobs"]

    def test_job_runs_on_every_pr_and_is_required(self):
        job = self.jobs.get("repositorio")
        self.assertIsNotNone(job, "falta el job `repositorio` en ci.yml")
        self.assertNotIn("if", job)
        cmds = "\n".join(p.get("run", "") for p in job["steps"])
        for esperado in ("python3 scripts/ci_docs.py", "test_ci_docs.py", "test_verificar_pr.py"):
            self.assertIn(esperado, cmds)
        self.assertIn("repositorio", self.jobs["ci-ok"]["needs"])


if __name__ == "__main__":
    unittest.main()
