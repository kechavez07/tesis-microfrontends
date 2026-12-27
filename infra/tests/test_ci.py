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
else:
    from compose_yaml import cargar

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
        override = cargar(RAIZ / "infra/compose/docker-compose.ci.yml")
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


def render(valor, unidad):
    """What a workflow value becomes for one unit of the matrix.

    Covers the operators these workflows use; step outputs are replaced by a placeholder.
    """
    def evaluar(expr):
        expr = re.sub(r"steps\.[\w.-]+", repr("<step>"), expr)
        expr = expr.replace("matrix.unidad", repr(unidad)).replace("&&", " and ").replace("||", " or ")
        expr = re.sub(r"!(?!=)", " not ", expr)
        return eval(expr.strip(), {"__builtins__": {}, "format": lambda s, *a: s.format(*a)})

    if not isinstance(valor, str):
        return valor
    entera = re.fullmatch(r"\$\{\{((?:(?!\}\}).)*)\}\}", valor.strip())
    if entera:
        return evaluar(entera[1])
    return re.sub(r"\$\{\{(.*?)\}\}", lambda m: str(evaluar(m[1])), valor)


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestCiBioSvcSinCache(unittest.TestCase):
    """The bio-svc image carries weights that cannot be redistributed and the repository is
    public, so nothing of it leaves the runner (#360; licencias-modelos.md, consequence 2)."""

    def setUp(self):
        self.unidades = json.loads((RAIZ / ".github/unidades.json").read_text())
        self.job = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text())["jobs"]["unidad"]
        self.builds = [p for p in self.job["steps"] if "build-push-action" in p.get("uses", "")]
        self.assertEqual([p["with"]["target"] for p in self.builds], ["test", "runtime"])

    def con(self, paso, clave, unidad):
        return render(paso["with"].get(clave, ""), unidad)

    def test_bio_svc_no_escribe_en_cache_ni_en_un_registro(self):
        for paso in self.builds:
            for clave in ("cache-to", "push", "outputs"):
                with self.subTest(paso["name"], clave=clave):
                    self.assertFalse(self.con(paso, clave, "bio-svc"))

    def test_bio_svc_tampoco_lee_la_cache(self):
        """Nothing refreshes it any more: reading would reuse the old entries until eviction."""
        for paso in self.builds:
            with self.subTest(paso["name"]):
                self.assertFalse(self.con(paso, "cache-from", "bio-svc"))

    def test_las_demas_unidades_conservan_su_cache(self):
        pruebas, runtime = self.builds
        for unidad in sorted(set(self.unidades) - {"bio-svc"}):
            with self.subTest(unidad):
                origen = f"type=gha,scope={unidad}"
                self.assertEqual(self.con(pruebas, "cache-to", unidad), f"{origen},mode=max")
                self.assertEqual(self.con(pruebas, "cache-from", unidad), origen)
                self.assertEqual(self.con(runtime, "cache-from", unidad), origen)

    def test_solo_bio_svc_informa_del_disco_libre_tras_construir(self):
        """The first build with the big image must show how much room the runner had left."""
        nombres = [p.get("uses", "") + p.get("run", "") for p in self.job["steps"]]
        discos = [i for i, texto in enumerate(nombres) if "df -h /" in texto]
        self.assertEqual(len(discos), 1, "falta el paso `df -h /`")
        self.assertGreater(discos[0], self.job["steps"].index(self.builds[-1]))
        # `always()`: a build that runs out of space is exactly when the figure matters.
        condicion = self.job["steps"][discos[0]].get("if", "")
        self.assertIn("always()", condicion)
        for unidad in ("bio-svc", "auth-svc"):
            corre = render(condicion.replace("always()", "True"), unidad)
            self.assertEqual(bool(corre), unidad == "bio-svc", unidad)

    def test_bio_svc_no_sube_el_registro_de_build(self):
        """build-push-action uploads a `.dockerbuild` artifact unless told not to."""
        for paso in self.builds:
            env = {**self.job.get("env", {}), **paso.get("env", {})}
            with self.subTest(paso["name"]):
                subir = str(render(env.get("DOCKER_BUILD_RECORD_UPLOAD", "true"), "bio-svc"))
                self.assertEqual(subir.lower(), "false")

    def test_el_job_unidad_no_sube_artefactos_de_bio_svc(self):
        for paso in self.job["steps"]:
            if "upload-artifact" in paso.get("uses", ""):
                # Without an `if` it uploads for every unit; write the `if` as `${{ … }}`.
                self.assertIn("if", paso)
                self.assertFalse(render(paso["if"], "bio-svc"))

    def test_ningun_workflow_saca_imagenes_por_linea_de_ordenes(self):
        for ruta in sorted((RAIZ / ".github/workflows").glob("*.yml")):
            for nombre, job in yaml.safe_load(ruta.read_text())["jobs"].items():
                cmds = "\n".join(p.get("run", "") for p in job.get("steps", []))
                with self.subTest(f"{ruta.name}:{nombre}"):
                    self.assertNotRegex(cmds, r"docker (image )?(push|save)|--push\b|--cache-to")

    def test_el_compose_de_ci_no_exporta_cache_de_bio_svc(self):
        """The acceptance job builds bio-svc with `docker compose build`."""
        compose = cargar(RAIZ / "infra/compose/docker-compose.ci.yml")
        for nombre in ("bio-svc", "bio-migrate"):
            with self.subTest(nombre):
                self.assertNotIn("cache_to", compose["services"][nombre].get("build", {}))


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestFiltrosContratos(unittest.TestCase):
    """A contract change must run the tests of the service that implements it (#360)."""

    def setUp(self):
        self.filtros = yaml.safe_load((RAIZ / ".github/filters.yml").read_text())

    def unidades(self, ruta):
        """Filters matching a path, with the `*` and `**` globs the file uses."""
        def planos(lista):
            return [p for x in lista for p in (planos(x) if isinstance(x, list) else [x])]

        def patron(glob):
            partes = re.split(r"(\*\*|\*)", glob)
            return "".join({"**": ".*", "*": "[^/]*"}.get(p, re.escape(p)) for p in partes)

        return {nombre for nombre, globs in self.filtros.items()
                if any(re.fullmatch(patron(g), ruta) for g in planos(globs))}

    def test_el_contrato_auth_bio_prueba_bio_svc(self):
        self.assertIn("bio-svc", self.unidades("contracts/openapi/auth-bio.yaml"))

    def test_el_contrato_auth_svc_prueba_auth_svc(self):
        self.assertIn("auth-svc", self.unidades("contracts/openapi/auth-svc.yaml"))

    def test_el_contrato_auth_bio_prueba_tambien_a_su_cliente(self):
        self.assertIn("auth-svc", self.unidades("contracts/openapi/auth-bio.yaml"))

    def test_un_contrato_ajeno_no_los_prueba(self):
        """Guards against widening the filters to `contracts/**`."""
        self.assertNotIn("bio-svc", self.unidades("contracts/openapi/auth-svc.yaml"))
        for unidad in ("bio-svc", "auth-svc"):
            with self.subTest(unidad):
                self.assertNotIn(unidad, self.unidades("contracts/openapi/bff-auth.yaml"))


LIBRE = "LISTEN 0 4096 127.0.0.1:5432 0.0.0.0:*\nLISTEN 0 4096 0.0.0.0:8443 0.0.0.0:*\n"
OCUPADO_443 = 'LISTEN 0 4096 0.0.0.0:443 0.0.0.0:* users:(("intruso",pid=4242,fd=6))\n'
OCUPADO_80 = 'LISTEN 0 511 [::]:80 [::]:* users:(("otro",pid=77,fd=3))\n'
# actions/runner-images#15496: a GitHub process on another loopback address. It is there from boot
# and never leaves, so the fix is not the wait but publishing on 127.0.0.1.
OTRA_LOOPBACK = 'LISTEN 0 4096 127.0.0.2:443 0.0.0.0:* users:(("outbound-proxy",pid=900,fd=3))\n'
PUBLICADOS = ["127.0.0.1:443:443", "127.0.0.1:80:80"]


@unittest.skipIf(shutil.which("bash") is None, "bash no instalado")
class TestCiPuertos(unittest.TestCase):
    """scripts/ci_puertos.sh with a fake `ss` and `sleep` on PATH (#373). Never runs sudo."""

    def correr(self, modo, *lecturas, ss_falla=False):
        """Run the script; the n-th call to `ss` prints the n-th reading, then the last one."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            for i, texto in enumerate(lecturas, 1):
                (tmp / f"lectura{i}").write_text(texto)
            falsos = {
                "ss": "exit 1" if ss_falla else (
                    'n=$(($(cat "$D/n" 2>/dev/null || echo 0) + 1)); echo $n > "$D/n"\n'
                    f'[ $n -le {len(lecturas)} ] || n={len(lecturas)}; cat "$D/lectura$n"'
                ),
                "sleep": 'echo "$1" >> "$D/esperas"',
            }
            for nombre, cuerpo in falsos.items():
                (tmp / nombre).write_text(f"#!/usr/bin/env bash\n{cuerpo}\n")
                (tmp / nombre).chmod(0o755)
            env = {k: v for k, v in os.environ.items() if k != "SS_CMD"}
            env.update(PATH=f"{tmp}:{env['PATH']}", D=str(tmp))
            r = subprocess.run(
                ["bash", str(RAIZ / "scripts/ci_puertos.sh"), modo], env=env,
                capture_output=True, timeout=30,
            )
            esperas = tmp / "esperas"
            segundos = sum(map(int, esperas.read_text().split())) if esperas.exists() else 0
        # Decoded by hand: text mode would turn every \r into \n and hide it.
        return r.returncode, (r.stdout + r.stderr).decode(), segundos

    def test_registrar_libre_no_avisa(self):
        codigo, salida, segundos = self.correr("registrar", LIBRE)
        self.assertEqual((codigo, segundos), (0, 0), salida)
        self.assertNotIn("::warning::", salida)
        self.assertIn("80 y 443 libres", salida)

    def test_registrar_ocupado_avisa_y_continua(self):
        codigo, salida, segundos = self.correr("registrar", OCUPADO_80 + OCUPADO_443)
        self.assertEqual((codigo, segundos), (0, 0), salida)
        self.assertRegex(salida, r"::warning::.*puerto 80 .*otro.*pid=77")
        self.assertRegex(salida, r"::warning::.*puerto 443 .*intruso.*pid=4242")

    def test_registrar_no_bloquea_si_ss_falla(self):
        codigo, salida, _ = self.correr("registrar", ss_falla=True)
        self.assertEqual(codigo, 0, salida)
        self.assertIn("::warning::", salida)
        self.assertNotIn("libres", salida)

    def test_esperar_libre_no_espera(self):
        codigo, salida, segundos = self.correr("esperar", LIBRE)
        self.assertEqual((codigo, segundos), (0, 0), salida)

    def test_esperar_ocupado_que_se_libera(self):
        codigo, salida, segundos = self.correr("esperar", OCUPADO_443, OCUPADO_443, LIBRE)
        self.assertEqual(codigo, 0, salida)
        self.assertTrue(0 < segundos < 60, segundos)
        self.assertNotIn("::error::", salida)

    def test_esperar_ocupado_que_no_se_libera_falla_a_los_60_s(self):
        codigo, salida, segundos = self.correr("esperar", OCUPADO_443)
        self.assertEqual((codigo, segundos), (1, 60), salida)
        self.assertRegex(salida, r"::error::.*puerto 443 .*60 s.*intruso.*pid=4242")
        self.assertNotRegex(salida, r"puerto 80 ")

    def test_esperar_sin_nombre_de_proceso_lo_dice(self):
        codigo, salida, _ = self.correr("esperar", "LISTEN 0 4096 *:80 *:*\n")
        self.assertEqual(codigo, 1, salida)
        self.assertRegex(salida, r"::error::.*puerto 80 .*proceso desconocido")

    def test_esperar_falla_si_ss_falla(self):
        """An unreadable socket table must not pass for two free ports."""
        codigo, salida, _ = self.correr("esperar", ss_falla=True)
        self.assertEqual(codigo, 1, salida)
        self.assertIn("::error::", salida)

    def test_registrar_otra_loopback_informa_sin_avisar(self):
        codigo, salida, segundos = self.correr("registrar", OTRA_LOOPBACK)
        self.assertEqual((codigo, segundos), (0, 0), salida)
        self.assertNotIn("::warning::", salida)
        self.assertRegex(salida, r"127\.0\.0\.2:443.*outbound-proxy.*pid=900")
        self.assertIn("80 y 443 libres", salida)

    def test_esperar_otra_loopback_no_espera(self):
        codigo, salida, segundos = self.correr("esperar", OTRA_LOOPBACK)
        self.assertEqual((codigo, segundos), (0, 0), salida)
        self.assertNotIn("::error::", salida)
        self.assertRegex(salida, r"127\.0\.0\.2:443.*outbound-proxy")

    def test_esperar_bloquean_127_0_0_1_y_los_comodines(self):
        for direccion in ("127.0.0.1", "0.0.0.0", "*", "[::]"):
            with self.subTest(direccion):
                linea = f'LISTEN 0 4096 {direccion}:443 0.0.0.0:* users:(("intruso",pid=4242,fd=6))\n'
                codigo, salida, segundos = self.correr("esperar", OTRA_LOOPBACK + linea)
                self.assertEqual((codigo, segundos), (1, 60), salida)
                self.assertRegex(salida, rf"::error::.*puerto 443 .*{re.escape(direccion)}:443.*intruso")
                self.assertNotRegex(salida, r"::error::.*127\.0\.0\.2")

    def test_registrar_avisa_con_la_direccion(self):
        codigo, salida, _ = self.correr("registrar", OCUPADO_443)
        self.assertEqual(codigo, 0, salida)
        self.assertRegex(salida, r"::warning::.*puerto 443 .*0\.0\.0\.0:443")

    def test_no_imprime_retornos_de_carro(self):
        """Actions reads what follows a \r as a new line, so it could carry a workflow command."""
        for direccion in ("0.0.0.0", "127.0.0.2"):
            linea = f'LISTEN 0 1 {direccion}:443 0.0.0.0:* users:(("x\r::error::falso",pid=1,fd=2))\r\n'
            for modo in ("registrar", "esperar"):
                with self.subTest(f"{modo} {direccion}"):
                    _, salida, _ = self.correr(modo, linea)
                    self.assertIn("falso", salida)
                    self.assertNotIn("\r", salida)

    def test_no_mata_procesos_ni_llama_a_sudo(self):
        script = (RAIZ / "scripts/ci_puertos.sh").read_text()
        codigo = "\n".join(l for l in script.splitlines() if not l.lstrip().startswith("#"))
        self.assertNotRegex(codigo, r"\b(kill|pkill|killall|fuser|sudo|systemctl)\b")


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestCiAceptacionPuertos(unittest.TestCase):
    """The acceptance job records and waits for ports 80 and 443 (#373)."""

    def setUp(self):
        ci = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text())
        self.pasos = ci["jobs"]["aceptacion"]["steps"]

    def indices(self, modo):
        orden = f'SS_CMD="sudo ss" bash scripts/ci_puertos.sh {modo}'
        return [i for i, p in enumerate(self.pasos) if orden in p.get("run", "")]

    def indice(self, texto):
        return next(i for i, p in enumerate(self.pasos) if texto in p.get("run", ""))

    def test_registra_los_puertos_antes_de_construir(self):
        registros = self.indices("registrar")
        self.assertTrue(registros, "no registra los puertos")
        self.assertLess(registros[0], self.indice("$C build"))
        self.assertNotIn("if", self.pasos[registros[0]])

    def test_espera_justo_antes_del_up_final(self):
        lineas = [l.strip() for l in self.pasos[self.indice("$C build")]["run"].splitlines()]
        final = lineas.index("$C up -d --wait")
        self.assertEqual(lineas[final - 1], 'SS_CMD="sudo ss" bash scripts/ci_puertos.sh esperar')

    def test_vuelve_a_registrar_cuando_falla(self):
        fallo = [i for i in self.indices("registrar") if self.pasos[i].get("if") == "failure()"]
        self.assertTrue(fallo, "ningún paso de failure() registra los puertos")

    def test_prueba_los_mismos_puertos_y_origen_que_el_sistema_real(self):
        def compose(nombre):
            return cargar(RAIZ / "infra/compose" / nombre)["services"]

        base, ci = compose("docker-compose.yml"), compose("docker-compose.ci.yml")
        self.assertEqual(base["edge-proxy"]["ports"], ["443:443", "80:80"])
        self.assertEqual(base["bff"]["environment"]["APP_ORIGIN"], "https://localhost")
        self.assertEqual(ci["edge-proxy"]["ports"], PUBLICADOS)
        self.assertNotIn("APP_ORIGIN", ci.get("bff", {}).get("environment", {}))
        cmds = "\n".join(p.get("run", "") for p in self.pasos)
        self.assertEqual(
            set(re.findall(r"infra/compose/[\w.-]+", cmds)),
            {"infra/compose/docker-compose.yml", "infra/compose/docker-compose.ci.yml"},
        )
        entorno = next(p for p in self.pasos if "npx playwright test" in p.get("run", ""))["env"]
        self.assertEqual(entorno["BASE_URL"], "https://localhost")
        self.assertNotIn("HTTP_BASE_URL", entorno)

    @unittest.skipUnless(shutil.which("docker"), "docker no disponible")
    def test_el_compose_combinado_publica_solo_en_127_0_0_1(self):
        """Without `!override` Compose appends both lists and 0.0.0.0 stays published."""
        with tempfile.TemporaryDirectory() as secretos:
            env = dict(os.environ, SECRETS_DIR=secretos, REGISTRY="local", TAG="ci")
            r = subprocess.run(
                ["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.ci.yml",
                 "config", "--format", "json"],
                cwd=RAIZ / "infra/compose", env=env, capture_output=True, text=True,
            )
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        puertos = json.loads(r.stdout)["services"]["edge-proxy"]["ports"]
        self.assertEqual(
            sorted(f'{p.get("host_ip")}:{p["published"]}:{p["target"]}' for p in puertos),
            sorted(PUBLICADOS),
        )


class TestCiSinOmisiones(unittest.TestCase):
    """Without PyYAML most of this file is skipped and the job stays green."""

    @unittest.skipUnless(os.environ.get("CI"), "solo en CI")
    def test_in_ci_pyyaml_is_available(self):
        self.assertIsNotNone(yaml, "falta PyYAML: las pruebas de los workflows se omitirían")


if __name__ == "__main__":
    unittest.main()
