"""El CI de PR construye y valida el borde antes de main. Ejecutar: python3 -B -m unittest discover infra/tests"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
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

    def test_crea_el_administrador_despues_de_las_semillas(self):
        """`crear_admin` is not a seed: the job must run it, or no admin test can sign in."""
        orden = [
            "exec -T auth-svc python -m app.seed_users",
            "exec -T auth-svc python -m app.crear_admin --email admin@universidad.test",
            "npx playwright test",
        ]
        posiciones = [self.cmds.find(c) for c in orden]
        self.assertNotIn(-1, posiciones, f"falta un paso de {orden}")
        self.assertEqual(posiciones, sorted(posiciones), "pasos fuera de orden")

    def test_playwright_sabe_donde_esta_la_contrasena_del_administrador(self):
        paso = next(p for p in self.pasos if "npx playwright test" in p.get("run", ""))
        self.assertEqual(
            paso.get("env", {}).get("ADMIN_PASSWORD_INICIAL_FILE"),
            "${{ github.workspace }}/.secrets/admin_password_inicial",
        )


@unittest.skipIf(yaml is None or shutil.which("jq") is None, "PyYAML o jq no instalado")
class TestCdSinBioSvc(unittest.TestCase):
    """The bio-svc image is never published (licencias-modelos.md, consequence 2)."""

    def setUp(self):
        self.jobs = yaml.safe_load((RAIZ / ".github/workflows/cd.yml").read_text())["jobs"]

    def listas(self, completo, cambios):
        """Run the real script of the step that decides what cd.yml builds and re-tags."""
        script = next(p for p in self.jobs["changes"]["steps"] if p.get("id") == "u")["run"]
        with tempfile.NamedTemporaryFile("r") as salida:
            subprocess.run(
                ["bash", "-eo", "pipefail", "-c", script], check=True, capture_output=True,
                env={**os.environ, "COMPLETO": completo, "CAMBIOS": json.dumps(cambios),
                     "GITHUB_OUTPUT": salida.name},
                stdin=subprocess.DEVNULL,
            )
            pares = dict(linea.split("=", 1) for linea in salida.read().splitlines())
        return {k: json.loads(v or "null") for k, v in pares.items()}

    def test_completo_no_etiqueta_ni_promueve_bio_svc(self):
        todas = self.listas("true", [])["todas"]
        self.assertNotIn("bio-svc", todas)
        self.assertIn("auth-svc", todas)
        self.assertIn("edge-proxy", todas)

    def test_la_lista_a_construir_no_depende_de_la_entrada_estandar(self):
        """Without `-n`, jq emits nothing when stdin is empty and the build matrix breaks."""
        listas = self.listas("true", [])
        self.assertEqual(listas["cambiadas"], listas["todas"])

    def test_un_cambio_en_bio_svc_no_lo_construye(self):
        self.assertEqual(self.listas("false", ["bio-svc", "bff"])["cambiadas"], ["bff"])

    def test_construir_etiquetar_y_promover_salen_solo_de_esas_listas(self):
        """A hard-coded image list elsewhere would publish bio-svc behind the filter's back."""
        self.assertEqual(
            self.jobs["build"]["strategy"]["matrix"]["img"],
            "${{ fromJSON(needs.changes.outputs.cambiadas) }}",
        )
        for job in ("etiquetar", "promover"):
            with self.subTest(job):
                envs = [p.get("env", {}).get("TODAS") for p in self.jobs[job]["steps"]]
                self.assertIn("${{ needs.changes.outputs.todas }}", envs)
        for job in ("build", "etiquetar", "deploy", "promover"):
            with self.subTest(job):
                self.assertNotIn("bio-svc", json.dumps(self.jobs[job]))


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestCdJobsOmitidos(unittest.TestCase):
    """A release with nothing to build (only bio-svc changed) must still be deployed.

    Static model of how Actions decides whether a job runs: an `if` without a status function
    has an implicit `success()`, false when ANY ancestor failed or was skipped.
    """

    def setUp(self):
        self.jobs = yaml.safe_load((RAIZ / ".github/workflows/cd.yml").read_text())["jobs"]

    def ancestros(self, nombre):
        directos = self.jobs[nombre].get("needs", [])
        directos = [directos] if isinstance(directos, str) else directos
        return set(directos).union(*(self.ancestros(d) for d in directos))

    def simular(self, fallan=(), cambiadas='["bff"]', cancelado=False):
        """Result of each job, visiting them in the order of the file (which respects `needs`)."""
        resultados = {}
        for nombre, job in self.jobs.items():
            expr = str(job.get("if", "success()")).removeprefix("${{").removesuffix("}}").strip()
            exito = all(resultados[a] == "success" for a in self.ancestros(nombre))
            implicito = not re.search(r"\b(always|cancelled|success|failure)\(\)", expr)
            expr = re.sub(r"needs\.([\w-]+)\.result", lambda m: repr(resultados[m[1]]), expr)
            expr = expr.replace("needs.changes.outputs.cambiadas", repr(cambiadas))
            for de, a in (("!cancelled()", str(not cancelado)), ("always()", "True"),
                          ("success()", str(exito)), ("&&", " and "), ("||", " or ")):
                expr = expr.replace(de, a)
            corre = eval(expr, {"__builtins__": {}}) and (exito or not implicito)
            resultados[nombre] = ("failure" if nombre in fallan else "success") if corre else "skipped"
        return resultados

    def test_sin_nada_que_construir_despliega_y_promueve(self):
        r = self.simular(cambiadas="[]")
        self.assertEqual(r["build"], "skipped")
        self.assertEqual((r["etiquetar"], r["deploy"], r["promover"]), ("success",) * 3)

    def test_con_imagenes_que_construir_tambien(self):
        self.assertEqual(set(self.simular().values()), {"success"})

    def test_un_fallo_anterior_no_despliega_ni_promueve(self):
        for job in ("changes", "build", "etiquetar"):
            with self.subTest(job):
                r = self.simular(fallan=[job])
                self.assertEqual((r["deploy"], r["promover"]), ("skipped", "skipped"))

    def test_un_despliegue_fallido_no_se_promueve(self):
        for cambiadas in ('["bff"]', "[]"):
            with self.subTest(cambiadas):
                r = self.simular(fallan=["deploy"], cambiadas=cambiadas)
                self.assertEqual(r["promover"], "skipped")

    def test_cancelado_no_despliega_ni_promueve(self):
        r = self.simular(cambiadas="[]", cancelado=True)
        self.assertEqual((r["deploy"], r["promover"]), ("skipped", "skipped"))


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

    def test_deploy_and_cd_tests_run_on_every_pr_with_pyyaml(self):
        """`borde` does not run when only cd.yml, infra/vps or infra/compose change (#343)."""
        cmds = "\n".join(p.get("run", "") for p in self.jobs["repositorio"]["steps"])
        instalacion = re.search(r"pip install [^\n]*PyYAML==\d", cmds)
        self.assertIsNotNone(instalacion, "`repositorio` no instala PyYAML con versión fijada")
        for prueba in ("-p 'test_ci.py'", "-p 'test_despliegue.py'"):
            with self.subTest(prueba):
                self.assertIn(prueba, cmds)
                self.assertGreater(cmds.find(prueba), instalacion.start(), "instala después de probar")


class TestCiSinOmisiones(unittest.TestCase):
    """Without PyYAML most of this file is skipped and the job stays green."""

    @unittest.skipUnless(os.environ.get("CI"), "solo en CI")
    def test_in_ci_pyyaml_is_available(self):
        self.assertIsNotNone(yaml, "falta PyYAML: las pruebas de los workflows se omitirían")


if __name__ == "__main__":
    unittest.main()
