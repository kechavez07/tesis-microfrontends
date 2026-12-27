"""Verificaciones estáticas del borde y de los estáticos (R2, R6, R15, PLT-005, FE-001, FE-012, FE-013).

Ejecutar: python3 -B -m unittest discover infra/tests
"""
import pathlib
import re
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
CADDYFILE = RAIZ / "infra" / "edge" / "Caddyfile"
MODULOS = ("academico", "biblioteca")


def bloque(texto, cabecera):
    """Devuelve el cuerpo del primer bloque `cabecera { ... }` o None."""
    m = re.search(r"^\s*" + re.escape(cabecera) + r"\s*\{", texto, re.M)
    if not m:
        return None
    nivel, i = 1, m.end()
    while nivel and i < len(texto):
        nivel += {"{": 1, "}": -1}.get(texto[i], 0)
        i += 1
    return texto[m.end():i - 1]


class TestBorde(unittest.TestCase):
    def setUp(self):
        self.texto = CADDYFILE.read_text()

    def test_plt005_internal_responde_404_antes_que_los_demas(self):
        self.assertEqual(bloque(self.texto, "handle /internal/*").strip(), "respond 404")
        self.assertLess(self.texto.index("handle /internal/*"), self.texto.index("handle /bff/*"))
        self.assertLess(self.texto.index("handle /internal/*"), self.texto.index("handle /graphql"))

    def test_plt009_las_rutas_de_documentacion_responden_404_en_el_borde(self):
        m = re.search(r"^\s*(@\w+)\s+path\s+(.*/openapi\.json.*)$", self.texto, re.M)
        self.assertIsNotNone(m, "PLT-009: falta un matcher `path` con /openapi.json")
        matcher, rutas = m.group(1), m.group(2).split()
        # Lista exacta: un `/docs*` capturaría rutas del shell como /docsx.
        self.assertEqual(sorted(rutas), ["/docs", "/docs/*", "/openapi.json"])
        cuerpo = bloque(self.texto, f"handle {matcher}")
        self.assertIsNotNone(cuerpo, f"PLT-009: falta `handle {matcher}`")
        self.assertEqual(cuerpo.strip(), "respond 404")

    def test_r6_graphql_por_modulo_va_al_bff_con_request_id(self):
        cuerpo = bloque(self.texto, "handle /graphql/*")
        self.assertIsNotNone(cuerpo, "falta `handle /graphql/*`")
        self.assertIn("reverse_proxy bff:3000", cuerpo)
        self.assertIn("X-Request-Id {http.request.uuid}", cuerpo)

    def test_r6_graphql_conserva_el_prefijo(self):
        self.assertNotIn("handle_path /graphql", self.texto)
        self.assertNotIn("uri strip_prefix", self.texto)

    def test_r6_no_queda_el_endpoint_unico_exacto(self):
        self.assertIsNone(re.search(r"handle /graphql\s*\{", self.texto))

    def test_fe001_cada_modulo_publica_sus_activos_bajo_mf(self):
        for nombre in MODULOS:
            with self.subTest(nombre):
                cuerpo = bloque(self.texto, f"handle_path /mf/{nombre}/*")
                self.assertIsNotNone(cuerpo, f"falta `handle_path /mf/{nombre}/*`")
                self.assertEqual(cuerpo.strip(), f"reverse_proxy static-{nombre}:8080")

    def test_fe012_otro_nombre_bajo_mf_responde_404(self):
        cuerpo = bloque(self.texto, "handle /mf/*")
        self.assertIsNotNone(cuerpo, "falta `handle /mf/*`")
        self.assertEqual(cuerpo.strip(), "respond 404")
        for nombre in MODULOS:
            self.assertLess(
                self.texto.index(f"handle_path /mf/{nombre}/*"), self.texto.index("handle /mf/*")
            )

    def test_fe013_las_rutas_de_los_modulos_caen_en_el_shell(self):
        for nombre in MODULOS:
            with self.subTest(nombre):
                # Ningún matcher propio para /<nombre>…: la ruta profunda cae en el `handle` por defecto.
                self.assertIsNone(re.search(rf"^\s*(handle|handle_path|redir)\s+/{nombre}", self.texto, re.M))
        self.assertEqual(bloque(self.texto, "handle").strip(), "reverse_proxy static-shell:8080")

    def test_fe001_sso_y_admin_siguen_por_ruta(self):
        self.assertEqual(bloque(self.texto, "handle_path /sso*").strip(), "reverse_proxy static-sso:8080")
        self.assertEqual(bloque(self.texto, "handle /admin*").strip(), "reverse_proxy mf-admin-next:3000")
        self.assertIsNone(bloque(self.texto, "handle_path /mf/sso/*"))

    def test_r15_la_csp_admite_custom_elements_sin_abrir_script_src(self):
        csp = re.search(r'\?Content-Security-Policy "([^"]+)"', self.texto).group(1)
        directivas = {p.split()[0]: p.split()[1:] for p in csp.split(";") if p.strip()}
        # Los módulos son del mismo origen (ADR-0015); Angular inserta <style> en su shadowRoot.
        self.assertEqual(directivas["script-src"], ["'self'", "'wasm-unsafe-eval'"])
        self.assertIn("'unsafe-inline'", directivas["style-src"])
        self.assertNotIn("http", csp)


def location(texto, cabecera):
    """Cuerpo de un `location` de nginx cuya cabecera coincide literalmente."""
    return bloque(texto, "location " + cabecera)


class TestEstaticosDeModulo(unittest.TestCase):
    def conf(self, nombre):
        return (RAIZ / "apps" / f"mf-{nombre}" / "nginx.conf").read_text()

    def test_fe012_una_ruta_inexistente_no_cae_en_index_html(self):
        for nombre in MODULOS:
            with self.subTest(nombre):
                self.assertNotIn("index.html", self.conf(nombre))
                self.assertIn("try_files $uri =404;", location(self.conf(nombre), "/") or "")

    def test_fe012_el_404_no_es_html(self):
        for nombre in MODULOS:
            with self.subTest(nombre):
                self.assertIn("error_page 404 @no_encontrado;", self.conf(nombre))
                cuerpo = location(self.conf(nombre), "@no_encontrado") or ""
                self.assertIn("default_type text/plain;", cuerpo)
                # Sin `types {}`, nginx deduce el tipo de la extensión pedida (.js, .json).
                self.assertIn("types {}", cuerpo)
                self.assertIn("return 404", cuerpo)

    def test_fe001_el_manifiesto_no_se_cachea(self):
        for nombre in MODULOS:
            with self.subTest(nombre):
                cuerpo = location(self.conf(nombre), "= /manifest.json") or ""
                self.assertIn('add_header Cache-Control "no-cache";', cuerpo)
                self.assertIn("try_files $uri =404;", cuerpo)

    def test_fe001_solo_los_archivos_con_hash_son_immutable(self):
        for nombre in MODULOS:
            with self.subTest(nombre):
                m = re.search(r'location ~\*? "([^"]+)"\s*\{[^}]*immutable', self.conf(nombre))
                self.assertIsNotNone(m, "falta el location immutable de archivos con hash")
                patron = re.compile(m.group(1), re.I)
                self.assertTrue(patron.search(f"/mf-{nombre}.BkL3x9aQ.js"))
                for sin_hash in (f"/mf-{nombre}.js", "/main.js", "/manifest.json"):
                    self.assertIsNone(patron.search(sin_hash), sin_hash)


if __name__ == "__main__":
    unittest.main()
