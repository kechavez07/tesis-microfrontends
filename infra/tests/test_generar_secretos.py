"""generar.sh leaves no partial file when openssl fails (issue #29; R12).

openssl is replaced by a fake on PATH: these tests never create real secrets.
"""
import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "secrets" / "generar.sh"
FIRST = "jwt_signing_key.pem"


class TestGenerarSecretos(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin = pathlib.Path(tmp.name) / "bin"
        self.out = pathlib.Path(tmp.name) / "out"
        self.bin.mkdir()

    def run_script(self, openssl):
        fake = self.bin / "openssl"
        # Drain stdin like real openssl does: otherwise the writer side of
        # `openssl ... | openssl pkcs8` can get SIGPIPE and fail under pipefail.
        fake.write_text(f"#!/usr/bin/env bash\ncat >/dev/null\n{openssl}\n")
        fake.chmod(0o755)
        env = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}")
        return subprocess.run(["bash", str(SCRIPT), str(self.out)], env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True)

    def test_r12_failed_openssl_leaves_no_file(self):
        run = self.run_script("echo partial; exit 1")
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_r12_empty_output_is_a_failure(self):
        run = self.run_script("exit 0")
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_r12_empty_file_from_a_previous_run_is_regenerated(self):
        self.out.mkdir()
        (self.out / FIRST).touch()
        run = self.run_script("echo fake")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((self.out / FIRST).read_text(), "fake\n")
        self.assertEqual((self.out / FIRST).stat().st_mode & 0o777, 0o644)

    def test_r12_existing_file_is_not_overwritten(self):
        self.out.mkdir()
        (self.out / FIRST).write_text("keep\n")
        run = self.run_script("echo fake")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((self.out / FIRST).read_text(), "keep\n")


if __name__ == "__main__":
    unittest.main()
