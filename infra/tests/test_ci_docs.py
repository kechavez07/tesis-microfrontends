"""Tests for scripts/ci_docs.py (issue #51): scenario count and forbidden terms in *.md, on synthetic git repos."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "ci_docs.py"
STUB = 'print("**Total:** 12 · cubiertos 12 · pendientes 0 · sin test 0")\n'


def run(docs, excepciones=(), stub=STUB, script=SCRIPT):
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        files = dict(docs)
        files["scripts/trazabilidad.py"] = stub
        if excepciones is not None:
            files["scripts/ci_docs_excepciones.json"] = json.dumps(list(excepciones))
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        subprocess.run(["git", "init", "-q", d], check=True)
        subprocess.run(["git", "-C", d, "add", "-A"], check=True)
        r = subprocess.run([sys.executable, "-B", str(script), d], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def excepcion(archivo, termino, motivo="explains a rejected option"):
    return {"archivo": archivo, "termino": termino, "motivo": motivo}


class TestScenarioCount(unittest.TestCase):
    def test_matching_count_passes(self):
        code, out = run({"a.md": "Hay **12** escenarios y (12 escenarios con ID).\n"})
        self.assertEqual(code, 0, out)

    def test_mismatching_count_fails_with_file_and_line(self):
        code, out = run({"docs/a.md": "x\nSon 11 escenarios.\n"})
        self.assertEqual(code, 1, out)
        self.assertIn("docs/a.md:2", out)
        self.assertIn("12", out)


class TestForbiddenTerms(unittest.TestCase):
    def test_each_term_fails_with_file_and_line(self):
        for line in (
            "Cada subgrafo.", "El Supergrafo común.", "Hay un plan B.", "Los subgrafos.",
            "El VPS de producción.", "Producción corre en el VPS.", "El entorno de producción.",
            "El servidor de producción.", "Se despliega en producción.", "Antes de desplegar a producción.",
        ):
            with self.subTest(line=line):
                code, out = run({"a.md": f"ok\n{line}\n"})
                self.assertEqual(code, 1, out)
                self.assertIn("a.md:2", out)

    def test_runtime_and_code_uses_of_production_pass(self):
        text = (
            "Sin Swagger ni introspección en producción.\nEl código de producción.\n"
            "Usa docker-compose.prod.yml y la imagen de producción.\nLa etiqueta `produccion` del VPS.\n"
        )
        code, out = run({"a.md": text})
        self.assertEqual(code, 0, out)

    def test_exception_is_per_file_and_term(self):
        docs = {"docs/adr/x.md": "Sin supergrafo.\n", "b.md": "ok\n"}
        allowed = [excepcion("docs/adr/x.md", "supergrafo")]
        code, out = run(docs, allowed)
        self.assertEqual(code, 0, out)
        code, out = run({**docs, "b.md": "Sin supergrafo.\n"}, allowed)
        self.assertEqual(code, 1, out)
        self.assertIn("b.md:1", out)
        self.assertNotIn("docs/adr/x.md", out)
        code, out = run({"docs/adr/x.md": "Sin supergrafo ni plan B.\n"}, allowed)
        self.assertEqual(code, 1, out)
        self.assertIn("plan B", out)

    def test_exception_accepts_a_glob(self):
        code, out = run({"openspec/changes/a/b.md": "plan B\n"}, [excepcion("openspec/changes/*", "plan B")])
        self.assertEqual(code, 0, out)

    def test_evidence_and_claude_folders_are_ignored(self):
        docs = {"a.md": "ok\n", "docs/evidencias/t.md": "subgrafo, 3 escenarios\n", ".claude/r.md": "subgrafo, 3 escenarios\n"}
        code, out = run(docs)
        self.assertEqual(code, 0, out)


class TestFailsClosed(unittest.TestCase):
    def test_without_markdown_files(self):
        code, out = run({})
        self.assertEqual(code, 1, out)

    def test_without_traceability_total(self):
        code, out = run({"a.md": "ok\n"}, stub="print('nothing')\n")
        self.assertEqual(code, 1, out)
        self.assertIn("Total", out)

    def test_without_exceptions_file_or_without_a_reason(self):
        for allowed in (None, [excepcion("a.md", "plan B", "")], [excepcion("a.md", "unknown term")]):
            with self.subTest(allowed=allowed):
                code, out = run({"a.md": "ok\n"}, allowed)
                self.assertEqual(code, 1, out)


class TestThisRepository(unittest.TestCase):
    def test_current_documentation_passes(self):
        r = subprocess.run([sys.executable, "-B", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
