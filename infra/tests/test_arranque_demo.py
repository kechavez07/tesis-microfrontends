"""Demo start-up guide (issue #66, ADR-0014): infra/arranque-demo.md matches what the repo does.

No scenario of its own. The commands of the guide are checked against the Makefile, the compose
files and the auth-svc commands, so the guide fails here when any of them changes.
"""
import pathlib
import re
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
GUIDE = ROOT / "infra" / "arranque-demo.md"
COMPOSE = ROOT / "infra" / "compose"
EVAL_FILES = ["infra/compose/docker-compose.yml", "infra/compose/docker-compose.eval.yml"]


def commands():
    """Lines of the ```bash blocks of the guide, without comments, in order."""
    blocks = re.findall(r"^```bash\n(.*?)^```", GUIDE.read_text(encoding="utf-8"), re.M | re.S)
    lines = (re.sub(r"\s+#.*$", "", line).strip() for b in blocks for line in b.splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def makefile():
    return (ROOT / "Makefile").read_text(encoding="utf-8")


class TestDemoGuide(unittest.TestCase):
    def test_start_order_is_secrets_threshold_stack_and_shutdown(self):
        lines = commands()
        steps = ["make secretos", "export BIO_UMBRAL_TAU=", "make up-eval", "make down-eval"]
        positions = [next((i for i, c in enumerate(lines) if c.startswith(s)), None) for s in steps]
        self.assertNotIn(None, positions, dict(zip(steps, positions)))
        self.assertEqual(positions, sorted(positions))
        self.assertIn("https://localhost", GUIDE.read_text(encoding="utf-8"))

    def test_never_uses_the_development_or_ci_files(self):
        # ADR-0014: neither directly nor through `make up` / `make down` / `make e2e`.
        for line in commands():
            with self.subTest(line):
                self.assertNotRegex(line, r"docker-compose\.(dev|ci)\.yml|\bmake (up|down|e2e)(\s|$)")

    def test_every_make_target_exists(self):
        targets = {t for line in commands() for t in re.findall(r"^make ([a-z0-9-]+)", line)}
        self.assertTrue(targets)
        for target in targets:
            with self.subTest(target):
                self.assertRegex(makefile(), rf"(?m)^{target}:")

    def test_manual_compose_commands_target_the_evaluation_project(self):
        compose = [c for c in commands() if c.startswith("COMPOSE_EVAL=")]
        self.assertEqual(len(compose), 1)
        self.assertEqual(re.findall(r"-f (\S+?)(?=\s|\"|$)", compose[0]), EVAL_FILES)
        # Without these, compose interpolates empty secret paths.
        exported = " ".join(c for c in commands() if c.startswith("export "))
        self.assertIn("SECRETS_DIR=", exported)

    def test_user_commands_exist_in_auth_svc_and_use_a_real_service(self):
        services = yaml.safe_load((COMPOSE / "docker-compose.yml").read_text())["services"]
        execs = [c for c in commands() if " exec " in c]
        modules = set()
        for line in execs:
            with self.subTest(line):
                match = re.search(r"exec -T (\S+) python -m app\.(\w+)", line)
                self.assertIsNotNone(match)
                self.assertIn(match[1], services)
                self.assertTrue((ROOT / "services" / match[1] / "app" / f"{match[2]}.py").is_file())
                modules.add(match[2])
        self.assertEqual(modules, {"crear_admin", "seed_users"})

    def test_names_the_administrator_that_up_eval_creates(self):
        email = re.search(r"app\.crear_admin --email (\S+)", makefile())[1]
        self.assertIn(email, GUIDE.read_text(encoding="utf-8"))

    def test_r12_points_to_the_secret_files_without_values(self):
        text = GUIDE.read_text(encoding="utf-8")
        declared = (COMPOSE / "docker-compose.yml").read_text()
        for name in ("admin_password_inicial", "semillas_password_inicial"):
            with self.subTest(name):
                self.assertIn(name, text)
                self.assertIn("${SECRETS_DIR}/" + name, declared)
        self.assertNotRegex(text, r"(?i)(password|clave|contraseña)\s*=\s*\S")
        self.assertNotRegex(text, r"\b[0-9a-f]{32,}\b")


if __name__ == "__main__":
    unittest.main()
