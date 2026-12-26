"""Todo servicio de larga vida declara healthcheck (issue #26, tarea 3). python3 -B -m unittest discover infra/tests"""
import json
import pathlib
import re
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
DOCKERFILES = {
    **{u: RAIZ / v["path"] / "Dockerfile" for u, v in json.loads((RAIZ / ".github/unidades.json").read_text()).items()
       if u != "edge-proxy"},
    "edge-proxy": RAIZ / "infra/edge/Dockerfile",
    "biblioteca-web": RAIZ / "services/biblioteca-svc/Dockerfile.web",
}


def healthcheck(path):
    m = re.search(r"^HEALTHCHECK\b.*$", path.read_text(), re.M)
    return m.group(0) if m else None


class TestHealthchecks(unittest.TestCase):
    def test_toda_imagen_de_larga_vida_tiene_healthcheck(self):
        sin = sorted(u for u, f in DOCKERFILES.items() if healthcheck(f) is None)
        self.assertEqual(sin, [], f"sin HEALTHCHECK: {sin}")

    def test_edge_proxy_usa_la_api_de_admin_local(self):
        self.assertIn("127.0.0.1:2019", healthcheck(DOCKERFILES["edge-proxy"]) or "")

    def test_biblioteca_web_consulta_healthz(self):
        self.assertIn("/healthz", healthcheck(DOCKERFILES["biblioteca-web"]) or "")

    def test_biblioteca_svc_hace_ping_fastcgi(self):
        hc = healthcheck(DOCKERFILES["biblioteca-svc"]) or ""
        for parte in ("cgi-fcgi", "SCRIPT_NAME=/ping", "SCRIPT_FILENAME=/ping", "REQUEST_METHOD=GET", "127.0.0.1:9000"):
            self.assertIn(parte, hc)

    def test_biblioteca_svc_instala_fcgi_y_configura_el_ping(self):
        docker = DOCKERFILES["biblioteca-svc"].read_text()
        self.assertRegex(docker, r"apk add --no-cache[^\n]*\bfcgi\b")
        pool = (RAIZ / "services/biblioteca-svc/docker/php-fpm-ping.conf").read_text()
        self.assertRegex(pool, r"(?m)^ping\.path\s*=\s*/ping$")
        self.assertRegex(pool, r"(?m)^ping\.response\s*=\s*pong$")
        self.assertIn("php-fpm-ping.conf", docker)

    def test_el_ping_no_se_expone_por_biblioteca_web(self):
        conf = (RAIZ / "services/biblioteca-svc/docker/nginx.conf").read_text()
        self.assertNotIn("ping", conf)
        self.assertNotIn("status", conf)


if __name__ == "__main__":
    unittest.main()
