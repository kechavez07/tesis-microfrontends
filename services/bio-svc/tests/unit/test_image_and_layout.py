"""Static checks of the image and layout (scaffold-backends.md §3.4, §3.5 and §5.3)."""

import re
from importlib.metadata import distributions, version
from importlib.util import find_spec
from pathlib import Path

import pytest

SERVICE = Path(__file__).parents[2]


def _installed() -> set[str]:
    return {d.metadata["Name"].lower().replace("_", "-") for d in distributions()}


def test_r15_mediapipe_is_installed_at_the_pinned_version():
    assert version("mediapipe") == "1.3.0"


def test_r15_only_one_opencv_and_no_package_that_ships_its_own_models():
    installed = _installed()

    assert {name for name in installed if name.startswith("opencv")} == {"opencv-python-headless"}
    assert not installed & {"mtcnn", "retina-face", "sounddevice"}


@pytest.mark.parametrize(
    ("package", "pinned"),
    [
        # 2.16 does not load the Silent-Face files with `weights_only=True`.
        ("torch", "2.15.0+cpu"),
        ("tensorflow-cpu", "2.22.1"),
        ("tf-keras", "2.22.0"),
        ("deepface", "0.0.99"),
    ],
)
def test_r15_the_models_runtime_is_installed_at_the_pinned_version(package, pinned):
    assert version(package) == pinned


@pytest.mark.parametrize(
    "unused",
    ["tensorflow/include", "torch/include", "torch/test", "torch/bin/protoc", "torch/bin/test_jit"],
)
def test_r15_the_image_leaves_out_what_only_builds_or_tests_the_libraries(unused):
    package, path = unused.split("/", 1)
    installed = Path(find_spec(package).origin).parent

    assert not (installed / path).exists()


def test_r15_deepface_finds_the_verified_weights_and_never_downloads_them():
    deps = _stages()["deps"]

    assert "DEEPFACE_HOME=/app/models/deepface" in deps
    assert "TF_USE_LEGACY_KERAS=1" in deps
    assert not _installed() & {"lightphe", "flask"}


def test_r15_each_library_computes_with_one_thread():
    """They see every CPU of the host, not the two of the container, and contend for them."""
    deps = _stages()["deps"]

    for setting in ("OMP_NUM_THREADS=1", "TF_NUM_INTRAOP_THREADS=1", "TF_NUM_INTEROP_THREADS=1"):
        assert setting in deps


def test_r15_the_downloads_are_cached_outside_every_layer():
    """An interrupted build keeps what it already downloaded, and no image carries it."""
    deps = _stages()["deps"]

    assert "--mount=type=cache,target=/root/.cache/pip" in deps
    assert "unset PIP_NO_CACHE_DIR" in deps


def test_r15_the_healthcheck_waits_for_the_models_to_load():
    runtime = _stages()["runtime"]

    assert "HEALTHCHECK --start-period=90s --start-interval=5s" in runtime


def test_bio_007_the_tracer_is_installed_only_in_the_test_stage():
    """`strace` can read the memory of a process: never in the production image (R8)."""
    stages = _stages()

    assert "strace" in stages["test"]
    assert not any("strace" in stages[name] for name in ("deps", "models", "runtime"))


def test_r15_the_runtime_image_proves_the_three_engines_offline_as_the_service_user():
    """The trimmed image loads and runs MediaPipe, PyTorch and TensorFlow while it is built."""
    runtime = _stages()["runtime"]
    check = "RUN --network=none --mount=type=tmpfs,target=/tmp python -m app.loader"

    assert check in runtime
    assert runtime.index("USER 10001") < runtime.index(check)


def test_r15_every_requirement_is_pinned_to_an_exact_version():
    for path in SERVICE.glob("requirements*.txt"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith(("#", "-r ")):
                assert re.fullmatch(r"[\w.\[\]-]+==[\w.+]+", line.strip()), f"{path.name}: {line}"


def test_r15_the_test_stage_checks_the_controls_against_the_pinned_weights():
    assert "COPY --from=models /models ./models" in _stages()["test"]


def test_bio_007_matplotlib_keeps_its_cache_in_the_tmpfs():
    """[BIO-007] `mediapipe` imports matplotlib and the container file system is read-only."""
    assert "MPLCONFIGDIR=/tmp/" in _stages()["deps"]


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
