"""Dependabot must not propose new Node majors (issue #29; R15)."""
import pathlib
import unittest

import yaml

CONFIG = pathlib.Path(__file__).resolve().parents[2] / ".github" / "dependabot.yml"


def ignored(ecosystem):
    updates = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["updates"]
    entry = next(u for u in updates if u["package-ecosystem"] == ecosystem)
    return {i["dependency-name"]: i.get("update-types") for i in entry.get("ignore", [])}


class TestDependabot(unittest.TestCase):
    def test_r15_docker_ignores_node_majors_only(self):
        self.assertEqual(ignored("docker").get("node"), ["version-update:semver-major"])

    def test_r15_npm_ignores_node_types_majors_only(self):
        self.assertEqual(ignored("npm").get("@types/node"), ["version-update:semver-major"])


if __name__ == "__main__":
    unittest.main()
