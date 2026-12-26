"""Verificaciones de scripts/ci_compose.py --verificar (PLT-001, PLT-004; issue #35). Estática: JSON mínimo en un directorio temporal."""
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

BASE = {
    "networks": {
        "net-app": {"internal": True},
        "net-bio": {"internal": True},
        "net-data-auth": {"internal": True},
        "net-egress": {},
    },
    "services": {
        "auth-svc": {"networks": {"net-app": None, "net-bio": None, "net-data-auth": None, "net-egress": None}},
        "auth-db": {"networks": {"net-data-auth": None}},
        "bio-svc": {"networks": {"net-bio": None}},
        "bio-db": {"networks": {"net-bio": None}},
        "edge-proxy": {"networks": {"net-app": None}, "ports": [{"target": 443, "published": "443"}]},
    },
}


class TestCiComposePlt004(unittest.TestCase):
    def verificar(self, mutar=None):
        cfg = copy.deepcopy(BASE)
        if mutar:
            mutar(cfg["services"])
        with tempfile.TemporaryDirectory() as d:
            ruta = pathlib.Path(d) / "compose.json"
            ruta.write_text(json.dumps(cfg))
            r = subprocess.run([sys.executable, "-B", str(SCRIPT), "--verificar", str(ruta)], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def test_plt_004_configuracion_base_valida(self):
        code, out = self.verificar()
        self.assertEqual(code, 0, out)
        self.assertIn("compose cumple", out)
        self.assertNotIn("✗", out)

    def test_plt_004_bio_svc_en_net_egress_falla(self):
        code, out = self.verificar(lambda s: s["bio-svc"]["networks"].update({"net-egress": None}))
        self.assertEqual(code, 1, out)
        self.assertIn("[PLT-004]", out)
        self.assertIn("bio-svc", out)
        self.assertIn("net-egress", out)

    def test_plt_004_bio_db_en_net_egress_falla(self):
        code, out = self.verificar(lambda s: s["bio-db"]["networks"].update({"net-egress": None}))
        self.assertEqual(code, 1, out)
        self.assertIn("[PLT-004]", out)
        self.assertIn("bio-db", out)
        self.assertIn("net-egress", out)

    def test_plt_004_bio_svc_y_bio_db_solo_en_net_bio_pasan(self):
        code, out = self.verificar()
        self.assertEqual(code, 0, out)
        self.assertNotIn("[PLT-004]", out)

    def test_plt_004_auth_svc_conserva_net_egress(self):
        code, out = self.verificar()
        self.assertIn("net-egress", BASE["services"]["auth-svc"]["networks"])
        self.assertEqual(code, 0, out)
        self.assertNotIn("[PLT-004]", out)

    def test_plt_001_servicio_distinto_de_edge_proxy_con_ports_falla(self):
        code, out = self.verificar(lambda s: s["auth-svc"].update({"ports": [{"target": 8000}]}))
        self.assertEqual(code, 1, out)
        self.assertIn("[PLT-001]", out)
        self.assertIn("auth-svc", out)

    def test_plt_004_miembro_no_permitido_en_net_bio_falla(self):
        code, out = self.verificar(lambda s: s.update({"intruso": {"networks": {"net-bio": None}}}))
        self.assertEqual(code, 1, out)
        self.assertIn("[PLT-004]", out)
        self.assertIn("intruso", out)

    def test_plt_001_network_mode_host_falla(self):
        for nombre in ("auth-svc", "edge-proxy"):
            with self.subTest(servicio=nombre):
                code, out = self.verificar(lambda s: s[nombre].update({"network_mode": "host"}))
                self.assertEqual(code, 1, out)
                self.assertIn(f"[PLT-001] {nombre} usa network_mode: host", out)


@unittest.skipUnless(shutil.which("docker"), "docker no disponible")
class TestCiComposeRealBaseMasCi(unittest.TestCase):
    def test_plt_001_config_real_base_mas_ci_cumple(self):
        """[PLT-011] La combinación base + ci sigue cumpliendo [PLT-001]."""
        compose = RAIZ / "infra" / "compose"
        # R12: archivos de secretos vacíos y ficticios, sin generar.sh.
        nombres = set(re.findall(r'\$\{SECRETS_DIR\}/([^"\s}]+)', (compose / "docker-compose.yml").read_text()))
        self.assertTrue(nombres)
        with tempfile.TemporaryDirectory() as secretos:
            for n in nombres:
                (pathlib.Path(secretos) / n).touch()
            env = dict(os.environ, SECRETS_DIR=secretos, REGISTRY="local", TAG="ci")
            r = subprocess.run(
                ["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.ci.yml", "config", "--format", "json"],
                cwd=compose, env=env, capture_output=True, text=True,
            )
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        with tempfile.TemporaryDirectory() as d:
            ruta = pathlib.Path(d) / "compose.json"
            ruta.write_text(r.stdout)
            v = subprocess.run([sys.executable, "-B", str(SCRIPT), "--verificar", str(ruta)], capture_output=True, text=True)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)


if __name__ == "__main__":
    unittest.main()
