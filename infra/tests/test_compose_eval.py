"""Evaluation environment (issue #106): base compose plus docker-compose.eval.yml (PLT-001, ADR-0014).

No scenario of its own: PLT-001 must hold. The Makefile is exercised with a fake `docker` that only
records its arguments, so these tests run without a Docker daemon.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "infra" / "compose"
BASE_FILE = COMPOSE / "docker-compose.yml"
EVAL_FILE = COMPOSE / "docker-compose.eval.yml"
TAU = "0.5"  # test value, not the calibrated threshold


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def own_services():
    """Base services whose image is built from this repository."""
    return {n: s for n, s in load(BASE_FILE)["services"].items() if "${REGISTRY}" in s.get("image", "")}


class TestEvalOverride(unittest.TestCase):
    def setUp(self):
        self.config = load(EVAL_FILE)
        self.services = self.config["services"]

    def test_every_image_of_the_repo_is_tagged_for_evaluation(self):
        # A shared tag would let the CI image of bio-svc (with the fake comparator) be reused.
        for name in own_services():
            with self.subTest(name):
                self.assertRegex(self.services.get(name, {}).get("image", ""), r"^local/[a-z-]+:eval$")

    def test_every_build_uses_the_runtime_stage(self):
        built = {n: s["build"] for n, s in self.services.items() if "build" in s}
        self.assertEqual(
            {self.services[n]["image"] for n in built},
            {self.services[n]["image"] for n in own_services()},
            "some image of the repository has no build section",
        )
        for name, build in built.items():
            with self.subTest(name):
                dockerfile = (COMPOSE / build["context"] / build.get("dockerfile", "Dockerfile")).resolve()
                staged = re.search(r"^FROM \S+ AS runtime$", dockerfile.read_text(), re.M)
                self.assertEqual(build.get("target"), "runtime" if staged else None)

    def test_plt_001_only_edge_proxy_publishes_ports(self):
        self.assertEqual([n for n, s in self.services.items() if "ports" in s], [])
        self.assertEqual([n for n, s in load(BASE_FILE)["services"].items() if "ports" in s], ["edge-proxy"])

    def test_has_its_own_project_so_volumes_are_not_shared_with_development(self):
        self.assertEqual(self.config.get("name"), "plataforma-eval")

    def test_bio_svc_runtime_stage_does_not_copy_the_fakes(self):
        stages = re.split(r"^(?=FROM )", (ROOT / "services/bio-svc/Dockerfile").read_text(), flags=re.M)
        before_ci = "".join(s for s in stages if "AS runtime-ci" not in s and "AS test" not in s)
        self.assertNotRegex(before_ci, r"(?m)^(COPY|ADD) .*(fakes|tests)")
        self.assertNotIn("BIO_COMPARADOR", self.services["bio-svc"].get("environment", {}))


class TestCiValidatesEval(unittest.TestCase):
    def test_plt_001_ci_checks_the_evaluation_config(self):
        steps = load(ROOT / ".github/workflows/ci.yml")["jobs"]["compose-valido"]["steps"]
        script = next((s["run"] for s in steps if "docker-compose.eval.yml" in s.get("run", "")), "")
        self.assertIn("config -q", script)
        self.assertIn("ci_compose.py --verificar", script)


class TestMakeUpEval(unittest.TestCase):
    def make(self, tau=TAU, fail_on=""):
        """Runs `make up-eval` with a fake docker; returns (process, docker calls)."""
        with tempfile.TemporaryDirectory() as d:
            tmp = pathlib.Path(d)
            log = tmp / "calls"
            log.touch()
            fake = tmp / "docker"
            fake.write_text(
                '#!/usr/bin/env bash\necho "$*" >> "$FAKE_LOG"\n'
                'if [ -n "$FAKE_FAIL" ] && [[ "$*" == *"$FAKE_FAIL"* ]]; then exit 1; fi\n'
            )
            fake.chmod(0o755)
            env = {k: v for k, v in os.environ.items() if not k.startswith("MAKE") and k != "BIO_UMBRAL_TAU"}
            env.update(PATH=f"{tmp}:{env['PATH']}", FAKE_LOG=str(log), FAKE_FAIL=fail_on)
            if tau:
                env["BIO_UMBRAL_TAU"] = tau
            run = subprocess.run(
                ["make", "up-eval", f"SECRETS_DIR={tmp / 'secrets'}"],
                cwd=ROOT, env=env, capture_output=True, text=True,
            )
            return run, log.read_text().splitlines()

    def test_uses_only_the_base_and_eval_files(self):
        run, calls = self.make()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue(calls)
        for call in calls:
            with self.subTest(call):
                self.assertEqual(
                    re.findall(r"-f (\S+)", call),
                    ["infra/compose/docker-compose.yml", "infra/compose/docker-compose.eval.yml"],
                )

    def test_builds_migrates_waits_for_health_and_seeds_in_order(self):
        run, calls = self.make()
        self.assertEqual(run.returncode, 0, run.stderr)
        steps = [c.split("docker-compose.eval.yml ", 1)[1] for c in calls]
        expected = [
            "build",
            "up -d --wait auth-db bio-db admin-db academico-db biblioteca-db",
            *(f"--profile migrate run --rm {s}-migrate" for s in ("auth", "bio", "admin", "academico", "biblioteca")),
            "up -d --wait",
            "exec -T bio-svc test ! -e app/fakes",
            "exec -T auth-svc python -m app.seed_users",
            "exec -T auth-svc python -m app.crear_admin --email admin@universidad.test",
        ]
        self.assertEqual(steps, expected)

    def test_without_tau_fails_before_touching_docker(self):
        run, calls = self.make(tau="")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("BIO_UMBRAL_TAU", run.stdout + run.stderr)
        self.assertEqual(calls, [])

    def test_a_failed_migration_stops_the_start(self):
        run, calls = self.make(fail_on="bio-migrate")
        self.assertNotEqual(run.returncode, 0)
        self.assertTrue(calls[-1].endswith("bio-migrate"), calls)

    def test_fakes_in_the_bio_svc_image_fail_the_target(self):
        run, calls = self.make(fail_on="app/fakes")
        self.assertNotEqual(run.returncode, 0)
        self.assertNotIn("seed_users", "\n".join(calls))


@unittest.skipUnless(shutil.which("docker"), "docker not available")
class TestEvalWithDocker(unittest.TestCase):
    def test_plt_001_merged_config_passes_ci_compose(self):
        # R12: empty files with the referenced names, never real secrets.
        names = set(re.findall(r'\$\{SECRETS_DIR\}/([^"\s}]+)', BASE_FILE.read_text()))
        with tempfile.TemporaryDirectory() as d:
            for name in names:
                (pathlib.Path(d) / name).touch()
            env = dict(os.environ, SECRETS_DIR=d, REGISTRY="local", TAG="eval")
            run = subprocess.run(
                ["docker", "compose", "-f", str(BASE_FILE), "-f", str(EVAL_FILE), "config", "--format", "json"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(run.returncode, 0, run.stderr[-500:])
            merged = pathlib.Path(d) / "compose.json"
            merged.write_text(run.stdout)
            check = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/ci_compose.py"), "--verificar", str(merged)],
                capture_output=True, text=True,
            )
        self.assertEqual(check.returncode, 0, check.stdout)
        published = [n for n, s in json.loads(run.stdout)["services"].items() if s.get("ports")]
        self.assertEqual(published, ["edge-proxy"])

    def test_built_bio_svc_image_has_no_fakes(self):
        image = "local/bio-svc:eval"
        if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode != 0:
            self.skipTest(f"{image} not built; run make up-eval")
        run = subprocess.run(
            ["docker", "run", "--rm", "--network", "none", "--entrypoint", "test", image, "!", "-e", "app/fakes"],
            capture_output=True, text=True,
        )
        self.assertEqual(run.returncode, 0, f"{image} contains app/fakes")


if __name__ == "__main__":
    unittest.main()
