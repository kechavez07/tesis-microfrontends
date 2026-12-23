"""Verificaciones de scripts/ci_compose.py --dev (PLT-011; issue #42). Estática: JSON sintético con la forma de `docker compose config --format json`."""
import copy
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "ci_compose.py"
COMPOSE = RAIZ / "infra" / "compose"


def puerto(published, target=5432, host_ip="127.0.0.1"):
    p = {"mode": "ingress", "target": target, "published": str(published), "protocol": "tcp"}
    if host_ip is not None:
        p["host_ip"] = host_ip
    return p


BASE = {
    "networks": {"net-app": {"internal": True}},
    "services": {
        "auth-svc": {"networks": {"net-app": None}},
        "auth-db": {"networks": {"net-app": None}, "ports": [puerto(5433)]},
        "bio-db": {"networks": {"net-app": None}, "ports": [puerto(5434)]},
        "edge-proxy": {
            "networks": {"net-app": None},
            "ports": [puerto(443, 443, None), puerto(80, 80, None)],
        },
    },
}


def ejecutar_dev(ruta):
    r = subprocess.run([sys.executable, "-B", str(SCRIPT), "--dev", str(ruta)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class TestCiComposeDevPlt011(unittest.TestCase):
    def dev(self, mutar=None):
        cfg = copy.deepcopy(BASE)
        if mutar:
            mutar(cfg["services"])
        with tempfile.TemporaryDirectory() as d:
            ruta = pathlib.Path(d) / "compose.json"
            ruta.write_text(json.dumps(cfg))
            return ejecutar_dev(ruta)

    def test_plt_011_db_en_loopback_y_edge_proxy_con_puertos_pasan(self):
        code, out = self.dev()
        self.assertEqual(code, 0, out)
        self.assertNotIn("✗", out)
        self.assertIn("PLT-011", out)

    def test_plt_011_servicio_ajeno_publicando_puertos_falla(self):
        code, out = self.dev(lambda s: s["auth-svc"].update({"ports": [puerto(8000, 8000)]}))
        self.assertEqual(code, 1, out)
        self.assertIn("[PLT-011]", out)
        self.assertIn("auth-svc", out)

    def test_plt_011_db_sin_host_ip_falla(self):
        code, out = self.dev(lambda s: s["auth-db"].update({"ports": [puerto(5433, host_ip=None)]}))
        self.assertEqual(code, 1, out)
        self.assertIn("[PLT-011]", out)
        self.assertIn("auth-db", out)

    def test_plt_011_db_en_0_0_0_0_falla(self):
        code, out = self.dev(lambda s: s["bio-db"].update({"ports": [puerto(5434, host_ip="0.0.0.0")]}))
        self.assertEqual(code, 1, out)
        self.assertIn("[PLT-011]", out)
        self.assertIn("bio-db", out)

    def test_plt_011_un_puerto_db_en_loopback_y_otro_abierto_falla(self):
        code, out = self.dev(lambda s: s["auth-db"].update({"ports": [puerto(5433), puerto(5440, host_ip="0.0.0.0")]}))
        self.assertEqual(code, 1, out)
        self.assertIn("[PLT-011]", out)
        self.assertIn("auth-db", out)

    def test_plt_011_sin_clave_services_o_vacia_falla_cerrado(self):
        for cfg in ({}, {"services": {}}, {"services": None}):
            with self.subTest(cfg=cfg), tempfile.TemporaryDirectory() as d:
                ruta = pathlib.Path(d) / "compose.json"
                ruta.write_text(json.dumps(cfg))
                code, out = ejecutar_dev(ruta)
                self.assertEqual(code, 1, out)
                self.assertIn("[PLT-011]", out)

    def test_plt_011_network_mode_host_falla_en_cualquier_servicio(self):
        for nombre in ("auth-svc", "auth-db", "edge-proxy"):
            with self.subTest(servicio=nombre):
                code, out = self.dev(lambda s: s[nombre].update({"network_mode": "host"}))
                self.assertEqual(code, 1, out)
                self.assertIn(f"[PLT-011] {nombre} usa network_mode: host", out)

    def test_plt_011_modo_verificar_sigue_rechazando_db_con_puertos(self):
        # PLT-001 intacto: sin --dev, una *-db publicando sigue siendo error.
        with tempfile.TemporaryDirectory() as d:
            ruta = pathlib.Path(d) / "compose.json"
            ruta.write_text(json.dumps(BASE))
            r = subprocess.run([sys.executable, "-B", str(SCRIPT), "--verificar", str(ruta)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("[PLT-001]", r.stdout)


@unittest.skipUnless(shutil.which("docker"), "docker no disponible")
class TestCiComposeDevRealPlt011(unittest.TestCase):
    def test_plt_011_config_real_base_mas_dev_cumple(self):
        # R12: nunca secretos reales. Archivos VACÍOS con los nombres que referencia el compose base,
        # en un directorio temporal que se borra al salir.
        nombres = set(re.findall(r'\$\{SECRETS_DIR\}/([^"\s}]+)', (COMPOSE / "docker-compose.yml").read_text()))
        self.assertTrue(nombres, "no se encontró ninguna referencia a ${SECRETS_DIR}/<nombre> en docker-compose.yml")
        with tempfile.TemporaryDirectory() as secretos:
            for n in nombres:
                (pathlib.Path(secretos) / n).touch()
            env = dict(os.environ, SECRETS_DIR=secretos)
            r = subprocess.run(
                ["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.dev.yml", "config", "--format", "json"],
                cwd=COMPOSE, env=env, capture_output=True, text=True,
            )
        self.assertEqual(r.returncode, 0, f"docker compose config falló: {r.stderr[-500:]}")
        with tempfile.TemporaryDirectory() as d:
            ruta = pathlib.Path(d) / "compose.json"
            ruta.write_text(r.stdout)
            code, out = ejecutar_dev(ruta)
        self.assertEqual(code, 0, out)
        self.assertIn("PLT-011", out)


if __name__ == "__main__":
    unittest.main()
