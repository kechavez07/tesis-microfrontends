"""Static checks of the image and layout (scaffold-backends.md §3.4, §3.5 and §5.3)."""

import re
from pathlib import Path

SERVICE = Path(__file__).parents[2]


def _stages() -> dict[str, str]:
    stages: dict[str, str] = {}
    name = None
    for line in (SERVICE / "Dockerfile").read_text(encoding="utf-8").splitlines():
        if match := re.match(r"FROM\s+\S+\s+AS\s+(\S+)", line):
            name = match.group(1)
            stages[name] = ""
        elif name and not line.startswith("#"):
            stages[name] += line + "\n"
    return stages


def test_r15_runtime_takes_the_weights_from_the_verified_models_stage():
    stages = _stages()

    assert "models_fetch.py models/manifest.sha256 /models" in stages["models"]
    # BuildKit skips unused stages: without this COPY a bad hash would not fail the build.
    assert "COPY --from=models /models ./models" in stages["runtime"]


def test_r13_runtime_copies_the_app_and_its_migrations():
    runtime = _stages()["runtime"]

    for line in ("COPY app ./app", "COPY migrations ./migrations", "COPY alembic.ini ."):
        assert line in runtime
    assert not (SERVICE / "src").exists()


def test_r11_runtime_starts_through_the_factory_without_access_log():
    runtime = _stages()["runtime"]

    assert "app.main:build_app" in runtime
    assert "--factory" in runtime
    assert "--no-access-log" in runtime
    assert "alembic upgrade" not in runtime


def test_r8_runtime_runs_as_non_root():
    assert re.search(r"^USER 10001$", _stages()["runtime"], re.M)


def test_r8_runtime_image_has_no_app_fakes():
    runtime = _stages()["runtime"]

    assert "fakes" not in "".join(re.findall(r"^COPY .*$", runtime, re.M))
    assert not re.search(r"^COPY\s+\.\s", runtime, re.M)
    assert not (SERVICE / "app" / "fakes").exists()
    # The image build itself fails if the folder ever gets in.
    assert "RUN test ! -e app/fakes" in runtime


def test_r8_fakes_live_only_in_the_ci_stage_and_are_documented():
    assert "COPY tests/fakes ./app/fakes" in _stages()["runtime-ci"]
    assert (SERVICE / "tests" / "fakes" / "README.md").is_file()


def test_r8_test_image_receives_the_dockerfile_these_checks_read():
    lines = (SERVICE / ".dockerignore").read_text(encoding="utf-8").splitlines()

    assert "!Dockerfile" in lines
    assert lines.index("!Dockerfile") > lines.index("Dockerfile*")
    # This very file is read from inside the image, and it excludes itself unless re-included.
    assert lines.index("!.dockerignore") > lines.index(".dockerignore")


def test_bio_006_ci_runs_the_contract_tests():
    """[BIO-006] The response shape is only guarded if `make ci` checks it against the contract."""
    makefile = (SERVICE / "Makefile").read_text(encoding="utf-8")

    assert re.search(r"^test-contract:\s*;\s*pytest tests/contract$", makefile, re.M)
    assert re.search(r"^ci:.*\btest-contract\b", makefile, re.M)
    assert list((SERVICE / "tests" / "contract").glob("test_*.py"))


def test_r13_alembic_migrations_only_go_forward():
    assert (SERVICE / "alembic.ini").is_file()
    env = (SERVICE / "migrations" / "env.py").read_text(encoding="utf-8")
    versions = list((SERVICE / "migrations" / "versions").glob("*.py"))

    assert "load_database_settings" in env
    assert versions
    assert not any("def downgrade" in path.read_text(encoding="utf-8") for path in versions)
