"""Qué unidad dispara cada contrato GraphQL (issue #26, tarea 6). python3 -B -m unittest discover infra/tests"""
import pathlib
import re
import unittest

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

RAIZ = pathlib.Path(__file__).resolve().parents[2]


def a_regex(glob):
    """Subconjunto de picomatch que usa filters.yml: `**` cruza carpetas, `*` no."""
    r = re.escape(glob).replace(r"\*\*", "\0").replace(r"\*", "[^/]*").replace("\0", ".*")
    return re.compile("^" + r + "$")


def unidades_que_dispara(filtros, ruta):
    out = set()
    for unidad, globs in filtros.items():
        if unidad.startswith("shared-"):
            continue
        plano = [g for item in globs for g in (item if isinstance(item, list) else [item])]
        if any(a_regex(g).match(ruta) for g in plano):
            out.add(unidad)
    return out


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestFilters(unittest.TestCase):
    def setUp(self):
        self.f = yaml.safe_load((RAIZ / ".github/filters.yml").read_text())

    def test_contrato_por_modulo_dispara_su_servicio_y_el_bff(self):
        for modulo in ("admin", "academico", "biblioteca"):
            self.assertEqual(
                unidades_que_dispara(self.f, f"contracts/graphql/{modulo}.graphql"),
                {f"{modulo}-svc", "bff"},
                modulo,
            )

    def test_un_contrato_no_dispara_los_servicios_de_otros_modulos(self):
        disparadas = unidades_que_dispara(self.f, "contracts/graphql/admin.graphql")
        self.assertNotIn("academico-svc", disparadas)
        self.assertNotIn("biblioteca-svc", disparadas)

    def test_cualquier_cosa_en_contracts_sigue_disparando_el_bff(self):
        for ruta in ("contracts/shell-api.md", "contracts/pact/bff-auth-svc.json", "contracts/openapi/x.yaml"):
            self.assertIn("bff", unidades_que_dispara(self.f, ruta), ruta)

    def test_fe009_las_imagenes_de_los_modulos_disparan_sus_pruebas(self):
        globs = self.f.get("shared-mf-imagen", [])
        for modulo in ("academico", "biblioteca"):
            for archivo in ("Dockerfile", "nginx.conf"):
                ruta = f"apps/mf-{modulo}/{archivo}"
                self.assertTrue(any(a_regex(g).match(ruta) for g in globs), ruta)
        borde = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text())["jobs"]["borde"]
        self.assertIn("'shared-mf-imagen'", borde["if"])

    def test_el_traductor_de_globs(self):
        self.assertTrue(a_regex("contracts/**").match("contracts/a/b.md"))
        self.assertFalse(a_regex("contracts/graphql/admin*").match("contracts/graphql/x/admin.graphql"))


if __name__ == "__main__":
    unittest.main()
