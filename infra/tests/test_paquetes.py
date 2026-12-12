"""packages/ llega al build del shell y tiene su propio job de CI (issue #171).

Ejecutar: python3 -B -m unittest discover infra/tests
"""
import json
import pathlib
import unittest

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

RAIZ = pathlib.Path(__file__).resolve().parents[2]


class TestContextoDelShell(unittest.TestCase):
    def setUp(self):
        self.unidades = json.loads((RAIZ / ".github/unidades.json").read_text())
        self.dockerfile = (RAIZ / "apps/shell/Dockerfile").read_text()

    def test_unidades_declara_el_contexto_packages_del_shell(self):
        self.assertEqual(self.unidades["shell"].get("build_contexts"), {"packages": "packages"})

    def test_el_dockerfile_conserva_la_ruta_relativa_del_monorepo(self):
        # `file:../../packages/shell-contract` solo resuelve si la app vive en <raíz>/apps/shell.
        self.assertIn("WORKDIR /repo/apps/shell", self.dockerfile)

    def test_el_paquete_esta_en_la_imagen_antes_de_npm_ci(self):
        antes = self.dockerfile.split("RUN npm ci")[0]
        for origen in ("shell-contract/package.json", "shell-contract/src"):
            self.assertRegex(antes, rf"COPY --from=packages {origen} /repo/packages/")

    def test_no_copia_el_paquete_entero(self):
        # El contexto `packages` no tiene .dockerignore: copiarlo entero arrastraría node_modules locales.
        self.assertNotRegex(self.dockerfile, r"COPY --from=packages (\.|shell-contract/?) ")


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestBuildsYCi(unittest.TestCase):
    def leer(self, ruta):
        return yaml.safe_load((RAIZ / ruta).read_text())

    def test_compose_ci_pasa_packages_al_shell(self):
        build = self.leer("infra/compose/docker-compose.ci.yml")["services"]["static-shell"]["build"]
        ruta = build.get("additional_contexts", {}).get("packages")
        self.assertIsNotNone(ruta, "static-shell no declara el contexto `packages`")
        self.assertEqual((RAIZ / "infra/compose" / ruta).resolve(), RAIZ / "packages")

    def test_ci_y_cd_pasan_los_contextos_al_construir_unidades(self):
        for ruta, job, esperados in (("ci.yml", "unidad", 2), ("cd.yml", "build", 1)):
            pasos = self.leer(f".github/workflows/{ruta}")["jobs"][job]["steps"]
            builds = [p for p in pasos if "build-push-action" in p.get("uses", "")]
            self.assertEqual(len(builds), esperados, ruta)
            for p in builds:
                self.assertIn("build_contexts", p["with"].get("build-contexts", ""), ruta)
            self.assertIn(".build_contexts", "\n".join(p.get("run", "") for p in pasos), ruta)

    def test_el_job_paquetes_corre_cuando_cambia_packages(self):
        jobs = self.leer(".github/workflows/ci.yml")["jobs"]
        self.assertIn("paquetes", jobs, "falta el job `paquetes` en ci.yml")
        self.assertIn("changes", jobs["paquetes"]["needs"])
        self.assertIn("shared-front", jobs["paquetes"]["if"])
        self.assertEqual(self.leer(".github/filters.yml")["shared-front"], ["packages/**"])
        cmds = "\n".join(p.get("run", "") for p in jobs["paquetes"]["steps"])
        self.assertIn("npm ci", cmds)
        self.assertIn("make -C packages/shell-contract ci", cmds)

    def test_ci_ok_exige_los_paquetes(self):
        self.assertIn("paquetes", self.leer(".github/workflows/ci.yml")["jobs"]["ci-ok"]["needs"])


if __name__ == "__main__":
    unittest.main()
