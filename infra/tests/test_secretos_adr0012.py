"""Secretos de la aserción auth-svc -> bff (ADR-0012, R12; issue #26, tarea 7). Estática: no genera ni lee secretos."""
import pathlib
import unittest

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

RAIZ = pathlib.Path(__file__).resolve().parents[2]
CLAVE, PUBLICA = "auth_assertion_signing_key", "auth_assertion_public_key"


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class TestSecretosAdr0012(unittest.TestCase):
    def setUp(self):
        self.c = yaml.safe_load((RAIZ / "infra/compose/docker-compose.yml").read_text())
        self.s = self.c["services"]

    def test_generar_sh_crea_el_par_de_claves(self):
        t = (RAIZ / "infra/secrets/generar.sh").read_text()
        self.assertIn('gen auth_assertion_signing_key.pem "openssl ecparam -name prime256v1 -genkey -noout | openssl pkcs8 -topk8 -nocrypt"', t)
        self.assertIn("gen auth_assertion_public_key.pem  \"openssl pkey -in '$D/auth_assertion_signing_key.pem' -pubout\"", t)

    def test_secretos_de_nivel_superior(self):
        self.assertEqual(self.c["secrets"][CLAVE], {"file": "${SECRETS_DIR}/auth_assertion_signing_key.pem"})
        self.assertEqual(self.c["secrets"][PUBLICA], {"file": "${SECRETS_DIR}/auth_assertion_public_key.pem"})

    def test_auth_svc_monta_la_clave_privada(self):
        self.assertIn(CLAVE, self.s["auth-svc"]["secrets"])
        self.assertEqual(self.s["auth-svc"]["environment"]["AUTH_ASSERTION_SIGNING_KEY_FILE"], f"/run/secrets/{CLAVE}")

    def test_bff_monta_la_clave_publica(self):
        self.assertIn(PUBLICA, self.s["bff"]["secrets"])
        self.assertEqual(self.s["bff"]["environment"]["AUTH_ASSERTION_PUBLIC_KEY_FILE"], f"/run/secrets/{PUBLICA}")

    def test_ningun_otro_servicio_los_monta(self):
        for nombre, svc in self.s.items():
            montados = {x if isinstance(x, str) else x.get("source") for x in svc.get("secrets", [])}
            if nombre != "auth-svc":
                self.assertNotIn(CLAVE, montados, nombre)
            if nombre != "bff":
                self.assertNotIn(PUBLICA, montados, nombre)

    def test_la_privada_solo_en_auth_svc_y_la_publica_solo_en_bff(self):
        self.assertNotIn(PUBLICA, self.s["auth-svc"].get("secrets", []))
        self.assertNotIn(CLAVE, self.s["bff"].get("secrets", []))

    def test_readme_documenta_el_par_y_la_rotacion_manual(self):
        r = (RAIZ / "infra/secrets/README.md").read_text()
        self.assertIn("auth_assertion_signing_key.pem", r)
        self.assertIn("auth_assertion_public_key.pem", r)
        self.assertRegex(r, r"(?s)auth_assertion.*(regenera|regenerar).*reinicia.*auth-svc.*bff")


if __name__ == "__main__":
    unittest.main()
