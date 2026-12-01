"""Verificaciones estáticas del Caddyfile (R2, R6, PLT-005). Ejecutar: python3 -B -m unittest discover infra/tests"""
import pathlib
import re
import unittest

CADDYFILE = pathlib.Path(__file__).resolve().parents[1] / "edge" / "Caddyfile"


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


if __name__ == "__main__":
    unittest.main()
