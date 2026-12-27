"""[PLT-006] Compose provides every variable and secret the services require to start (R12; issue #86)."""
import pathlib
import re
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
GENERAR = RAIZ / "infra/secrets/generar.sh"

# Calls that make a variable mandatory in each service's config loader.
PY_REQUIRED = r'_(?:required|secret|signing_key|template_key|public_keys|tau)\(\s*env,\s*"([A-Z0-9_]+)"'
TS_REQUIRED = r"(?:required|secret|p256Key|port|httpsOrigin|internalUrl)\(\s*env,\s*'([A-Z0-9_]+)'"
CONFIGS = {
    "auth-svc": ("services/auth-svc/app/config.py", PY_REQUIRED),
    "bio-svc": ("services/bio-svc/app/config.py", PY_REQUIRED),
    "bff": ("services/bff/src/config.ts", TS_REQUIRED),
}


def compose(nombre="docker-compose.yml"):
    return cargar(RAIZ / "infra/compose" / nombre)


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestVariablesObligatorias(unittest.TestCase):
    def setUp(self):
        self.c = compose()
        self.s = self.c["services"]

    def test_plt_006_cada_variable_obligatoria_esta_definida(self):
        for servicio, (ruta, patron) in CONFIGS.items():
            exigidas = set(re.findall(patron, (RAIZ / ruta).read_text()))
            self.assertTrue(exigidas, f"[PLT-006] no se extrajo ninguna variable de {ruta}")
            faltan = exigidas - set(self.s[servicio]["environment"])
            self.assertEqual(faltan, set(), f"[PLT-006] {servicio} no recibe {sorted(faltan)}")

    def test_plt_006_cada_archivo_apuntado_esta_montado(self):
        for nombre, svc in self.s.items():
            for var, valor in (svc.get("environment") or {}).items():
                if var.endswith("_FILE"):
                    secreto = valor.removeprefix("/run/secrets/")
                    self.assertIn(secreto, svc.get("secrets", []), f"[PLT-006] {nombre}: {var} sin montar")

    def test_valores_de_red_interna(self):
        self.assertEqual(self.s["auth-svc"]["environment"].get("BFF_JWKS_URL"), "http://bff:3000/internal/jwks.json")
        self.assertEqual(self.s["bff"]["environment"].get("AUTH_SVC_URL"), "http://auth-svc:8000")
        self.assertEqual(self.s["bff"]["environment"].get("REDIS_HOST"), "session-store")

    def test_app_origin_sigue_al_dominio_en_produccion(self):
        self.assertEqual(self.s["bff"]["environment"].get("APP_ORIGIN"), "https://localhost")
        prod = compose("docker-compose.prod.yml")["services"]["bff"]["environment"]
        self.assertEqual(prod["APP_ORIGIN"], "https://${DOMINIO}")

    def test_el_bff_solo_confia_en_la_ip_del_borde(self):
        """Any other peer on net-edge could forge X-Forwarded-For, so no subnet is trusted."""
        ip = self.s["edge-proxy"]["networks"]
        self.assertIsInstance(ip, dict, "edge-proxy necesita una IP fija en net-edge")
        ip = ip["net-edge"]["ipv4_address"]
        self.assertEqual(self.s["bff"]["environment"].get("TRUSTED_PROXIES"), ip)
        ipam = self.c["networks"]["net-edge"]["ipam"]["config"][0]
        import ipaddress

        self.assertIn(ipaddress.ip_address(ip), ipaddress.ip_network(ipam["subnet"]))
        # Dynamic addresses must never take the proxy's one.
        self.assertNotIn(ipaddress.ip_address(ip), ipaddress.ip_network(ipam["ip_range"]))

    def test_secretos_de_supresion_separados_por_servicio(self):
        """ADR-0019: auth-svc holds the private key, bio-svc only the public one."""
        for secreto, duenio in (("auth_supresion_signing_key", "auth-svc"), ("auth_supresion_public_key", "bio-svc")):
            montan = [n for n, s in self.s.items() if secreto in s.get("secrets", [])]
            self.assertEqual(montan, [duenio], secreto)
        self.assertEqual(
            self.s["bio-svc"]["environment"].get("SUPRESION_PUBLIC_KEY_FILE"),
            "/run/secrets/auth_supresion_public_key",
        )

    def test_admin_password_inicial_solo_en_auth_svc(self):
        montan = [n for n, s in self.s.items() if "admin_password_inicial" in s.get("secrets", [])]
        self.assertEqual(montan, ["auth-svc"])
        self.assertEqual(
            self.s["auth-svc"]["environment"].get("ADMIN_PASSWORD_INICIAL_FILE"),
            "/run/secrets/admin_password_inicial",
        )


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestVariablesDeLosServiciosDeDominio(unittest.TestCase):
    """Explicit list: the loaders that require these are not merged into develop yet."""

    def setUp(self):
        self.s = compose()["services"]

    def test_plt_006_academico_svc_recibe_el_jwks_del_bff(self):
        self.assertEqual(
            self.s["academico-svc"]["environment"].get("BFF_JWKS_URL"), "http://bff:3000/internal/jwks.json"
        )

    def test_plt_006_admin_svc_recibe_las_urls_internas(self):
        env = self.s["admin-svc"]["environment"]
        self.assertEqual(env.get("BFF_URL"), "http://bff:3000")
        self.assertEqual(env.get("AUTH_SVC_URL"), "http://auth-svc:8000")

    def test_plt_006_semillas_password_inicial_solo_en_auth_svc(self):
        self.assertEqual(
            self.s["auth-svc"]["environment"].get("SEMILLAS_PASSWORD_INICIAL_FILE"),
            "/run/secrets/semillas_password_inicial",
        )
        montan = [n for n, s in self.s.items() if "semillas_password_inicial" in s.get("secrets", [])]
        self.assertEqual(montan, ["auth-svc"])


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestCriteriosIssue86(unittest.TestCase):
    def setUp(self):
        self.s = compose()["services"]

    def test_tau_sin_valor_en_el_repo(self):
        """The operator supplies τ; left unset it is empty and bio-svc refuses to start."""
        self.assertEqual(self.s["bio-svc"]["environment"]["BIO_UMBRAL_TAU"], "${BIO_UMBRAL_TAU:-}")

    def test_tau_llega_al_release_del_vps(self):
        deploy = (RAIZ / "infra/vps/bin/deploy.sh").read_text()
        self.assertIn("BIO_UMBRAL_TAU=%s", deploy)
        self.assertIn("BIO_UMBRAL_TAU=", (RAIZ / "infra/vps/plataforma.env.example").read_text())

    def test_auth_svc_limita_la_memoria(self):
        """4 concurrent Argon2id checks of ~64 MiB plus the process itself."""
        self.assertEqual(self.s["auth-svc"].get("mem_limit"), "512m")
        self.assertEqual(self.s["auth-svc"]["environment"].get("ARGON2_CONCURRENCIA"), "4")
        for override in ("docker-compose.ci.yml", "docker-compose.prod.yml"):
            self.assertNotIn("mem_limit", compose(override)["services"].get("auth-svc", {}))

    def test_academico_svc_tiene_tmp_escribible(self):
        self.assertIn("/tmp", self.s["academico-svc"]["tmpfs"])

    def test_biblioteca_web_solo_en_net_app(self):
        self.assertEqual(self.s["biblioteca-web"]["networks"], ["net-app"])
        self.assertIn("net-data-biblioteca", self.s["biblioteca-svc"]["networks"])


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestGenerarSecretos(unittest.TestCase):
    def test_plt_006_generar_sh_crea_cada_secreto_declarado(self):
        """Runs the generator in a throwaway directory and checks names and sizes, never contents."""
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["bash", str(GENERAR), tmp], check=True, capture_output=True)
            for nombre, definicion in compose()["secrets"].items():
                archivo = pathlib.Path(tmp) / definicion["file"].removeprefix("${SECRETS_DIR}/")
                self.assertTrue(archivo.is_file(), f"[PLT-006] generar.sh no crea {nombre}")
                self.assertGreater(archivo.stat().st_size, 0, nombre)
                self.assertEqual(archivo.stat().st_mode & 0o777, 0o644, nombre)


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestVariablesDeDemostracion(unittest.TestCase):
    def setUp(self):
        self.s = compose()["services"]

    def test_plt_006_biblioteca_svc_declara_bff_jwks_url(self):  # issue #235 (R4)
        self.assertEqual(
            self.s["biblioteca-svc"]["environment"].get("BFF_JWKS_URL"),
            "http://bff:3000/internal/jwks.json",
        )

    def test_plt_006_bio_tau_sin_default_en_compose_y_documentado_en_make_up(self):  # issue #240 (ADR-0013)
        # Fail closed: compose must not invent a tau; the Makefile documents the export before `make up`.
        self.assertEqual(self.s["bio-svc"]["environment"]["BIO_UMBRAL_TAU"], "${BIO_UMBRAL_TAU:-}")
        makefile = (RAIZ / "Makefile").read_text()
        antes_de_up = makefile.split("\nup:")[0]
        self.assertIn("export BIO_UMBRAL_TAU=", antes_de_up)
        self.assertNotRegex(makefile, r"BIO_UMBRAL_TAU\s*\?=")


if __name__ == "__main__":
    unittest.main()
