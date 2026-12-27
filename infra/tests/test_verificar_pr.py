"""Tests for scripts/verificar_pr.sh (issue #77), including drift detection against pr-convenciones.yml."""
import pathlib
import re
import subprocess
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "verificar_pr.sh"
WORKFLOW = RAIZ / ".github" / "workflows" / "pr-convenciones.yml"

BRANCH = "ci/infra/77-verificar-pr"
TITLE = "ci(77): verifica el pr antes de abrirlo"
# Built by concatenation so that scripts/trazabilidad.py does not read it as a scenario reference.
SCENARIO = "[" + "ABC-123]"
BODY = f"Closes #77\n\n{SCENARIO}\n"


def run(branch=BRANCH, title=TITLE, body=BODY):
    with tempfile.TemporaryDirectory() as d:
        path = pathlib.Path(d) / "body.md"
        path.write_text(body, encoding="utf-8")
        r = subprocess.run(["bash", str(SCRIPT), branch, title, str(path)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class TestChecks(unittest.TestCase):
    def assert_fails(self, check, **kw):
        code, out = run(**kw)
        self.assertEqual(code, 1, out)
        self.assertIn(f"✗ {check}", out)

    def test_valid_inputs_pass(self):
        for kw in (
            {},
            {"branch": "hotfix/bff/9-arregla"},
            {"title": "feat(bff): 2fa obligatorio"},
            {"body": "refs #3\nSin escenario: herramienta\n"},
        ):
            with self.subTest(**kw):
                code, out = run(**kw)
                self.assertEqual(code, 0, out)

    def test_invalid_branches(self):
        for branch in ("feature/infra/1-x", "ci/1-x", "ci/infra/sin-issue", "ci/Infra/1-x", "ci/infra/1-X", "develop"):
            with self.subTest(branch=branch):
                self.assert_fails("rama", branch=branch)

    def test_invalid_titles(self):
        for title in ("ci: sin alcance", "ci(): vacio", "build(x): tipo", "ci(x): Mayuscula", "ci(x): con punto.", "ci(x):pegado"):
            with self.subTest(title=title):
                self.assert_fails("título", title=title)

    def test_invalid_bodies(self):
        for body in (SCENARIO, "Closes #1\n", "Closes #1\n" + "ABC-123\n", "Closes #1\nsin escenario: x\n", ""):
            with self.subTest(body=body):
                self.assert_fails("cuerpo", body=body)

    def test_reports_every_failed_check(self):
        code, out = run(branch="x", title="y", body="z")
        self.assertEqual(code, 1, out)
        for check in ("rama", "título", "cuerpo"):
            self.assertIn(f"✗ {check}", out)

    def test_fails_closed_on_missing_arguments_or_file(self):
        for args in ([], [BRANCH, TITLE], [BRANCH, TITLE, "/nonexistent/body.md"]):
            with self.subTest(args=args):
                r = subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


def rules_of_workflow(text):
    types = re.search(r"types: \|\n((?: {12}\S+\n)+)", text)
    subject = re.search(r"subjectPattern: (.+)", text)
    return {
        "jobs": re.findall(r"^  ([\w-]+):\n    runs-on", text, re.M),
        "branches": sorted(set(re.findall(r'=~ (\^[^\s]+)', text)) - {"^dependabot/"}),
        "body": re.findall(r"grep (-E\w*) '([^']+)'", text),
        "types": types.group(1).split() if types else [],
        "scope": "requireScope: true" in text,
        "subject": subject.group(1).strip() if subject else None,
    }


def rules_of_script():
    text = SCRIPT.read_text(encoding="utf-8")
    var = dict(re.findall(r"^([A-Z_]+)='([^']*)'$", text, re.M))
    return {
        "jobs": ["titulo", "origen", "issue"],
        "branches": sorted([var["RAMA_RE"], var["HOTFIX_RE"]]),
        "body": [(flags, var[name]) for flags, name in re.findall(r'grep (-E\w*) "\$([A-Z_]+)"', text)],
        "types": var["TIPOS"].split("|"),
        "scope": True,
        "subject": var["ASUNTO_RE"],
    }


class TestSameRulesAsWorkflow(unittest.TestCase):
    def test_script_matches_workflow(self):
        self.assertEqual(rules_of_script(), rules_of_workflow(WORKFLOW.read_text(encoding="utf-8")))

    def test_a_change_in_the_workflow_is_detected(self):
        original = WORKFLOW.read_text(encoding="utf-8")
        for old, new in (
            ("chore|spec|ci|perf)/", "chore|spec|ci|perf|build)/"),
            ("            perf\n", "            perf\n            build\n"),
            ("grep -Eiq", "grep -Eq"),
            ("Sin escenario:'", "Sin escenarios:'"),
            ("requireScope: true", "requireScope: false"),
            ("^[a-z0-9].*[^.]$", "^.*$"),
            ("  issue:\n", "  extra:\n    runs-on: x\n  issue:\n"),
        ):
            with self.subTest(change=new):
                self.assertIn(old, original)
                self.assertNotEqual(rules_of_script(), rules_of_workflow(original.replace(old, new)))


if __name__ == "__main__":
    unittest.main()
