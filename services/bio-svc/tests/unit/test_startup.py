"""Models are loaded at startup and fail closed (R7). No database connection is opened."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from support import make_env

from app.pipeline import check_capture

SERVICE = Path(__file__).parents[2]
MODELS = SERVICE / "models"


class Controls:
    closed = False

    def close(self):
        self.closed = True


@pytest.fixture
def env(tmp_path, monkeypatch):
    values = make_env(tmp_path)
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    return values


@pytest.fixture
def loads(monkeypatch):
    from app import loader

    calls, controls = [], Controls()

    def load_models(models, thresholds):
        calls.append((models, thresholds.liveness))
        return controls, object()

    monkeypatch.setattr(loader, "load_models", load_models)
    return calls, controls


def _failing_load(monkeypatch):
    from app import loader

    def broken(models, thresholds):
        raise FileNotFoundError("weights")

    monkeypatch.setattr(loader, "load_models", broken)


def test_r7_the_production_factory_loads_the_models_before_serving(env, loads):
    from app.main import build_app

    calls, controls = loads

    app = build_app()

    assert calls == [(MODELS, 0.5)]
    with TestClient(app):
        assert not controls.closed
    assert controls.closed, "the MediaPipe tasks must be closed on shutdown"


@pytest.mark.parametrize("injected", [{}, {"controls": object()}, {"embedder": object()}])
def test_r7_if_the_models_do_not_load_the_service_does_not_start(env, monkeypatch, injected):
    from app.main import build_app

    _failing_load(monkeypatch)

    with pytest.raises(FileNotFoundError):
        build_app(**injected)


def test_r7_injected_parts_are_not_replaced_and_nothing_is_loaded(env, monkeypatch):
    from app.main import build_app

    _failing_load(monkeypatch)

    build_app(controls=object(), embedder=object())


def test_r7_the_ci_factory_loads_neither_tensorflow_nor_pytorch(env):
    code = (
        "import sys; from fakes.comparador_prueba import build_app; build_app();"
        "print(sorted({'tensorflow', 'torch', 'tf_keras', 'deepface'} & set(sys.modules)))"
    )

    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=SERVICE,
        env={**env, "PYTHONPATH": ":".join(sys.path), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
    )

    assert (result.returncode, result.stdout.strip()) == (0, "[]"), result.stderr


def test_r7_the_ci_comparator_passes_the_new_control_interface():
    """The acceptance tests cannot notice the change: every control passes."""
    from fakes.comparador_prueba import PassingControls

    frames = [np.zeros((8, 8, 3), np.uint8)] * 3

    assert check_capture(frames, gestures=("blink",), controls=PassingControls()) is None


def _thresholds():
    from app.config import ControlThresholds

    return ControlThresholds(
        face=0.5, phone=0.5, turn_degrees=20.0, blink=0.4, blink_rise=0.2, smile=0.4, liveness=0.5
    )


def test_bio_030_the_loaded_chain_rejects_a_capture_without_a_face():
    from app.loader import load_models

    controls, embedder = load_models(MODELS, _thresholds())
    black = np.zeros((480, 640, 3), np.uint8)

    try:
        assert check_capture([black], gestures=("blink",), controls=controls) == "single_face"
        assert embedder.version_modelo == "arcface-deepface-0.0.99-plantilla-rgb"
    finally:
        controls.close()


@pytest.mark.parametrize("absent", ["mediapipe", "silent-face", "deepface"])
def test_r15_any_missing_weight_stops_the_load(tmp_path, absent):
    from app.loader import load_models

    for folder in {"mediapipe", "silent-face", "deepface"} - {absent}:
        (tmp_path / folder).symlink_to(MODELS / folder)

    with pytest.raises(FileNotFoundError):
        load_models(tmp_path, _thresholds())


def test_r7_a_model_that_fails_its_warm_up_stops_the_load(monkeypatch):
    from app import pad
    from app.loader import load_models

    class Broken:
        def score(self, frames, faces):
            raise RuntimeError("cannot run")

        liveness = score

    monkeypatch.setattr(pad, "load_pad", lambda *args: Broken())

    with pytest.raises(RuntimeError, match="cannot run"):
        load_models(MODELS, _thresholds())


def test_bio_004_service_and_calibration_prepare_the_model_input_the_same_way(monkeypatch):
    """[BIO-004] One embedder class, aligned by the same detector: τ is valid for the service."""
    from app import arcface, loader, mediapipe_controls, pad

    located, built = object(), []

    class Stub:
        locate = located

        def close(self):
            pass

    monkeypatch.setattr(mediapipe_controls, "load_controls", lambda *args: Stub())
    monkeypatch.setattr(pad, "load_pad", lambda *args: None)
    monkeypatch.setattr(arcface, "load_embedder", lambda *args: built.append(args) or "embedder")
    monkeypatch.setattr(loader, "_warm_up", lambda *args: None)

    loader.load_models(MODELS, _thresholds())
    loader.load_calibration_embedder(MODELS)

    assert built == [(MODELS, located), (MODELS, located)]


@pytest.mark.parametrize("injected", ["controls", "embedder"])
def test_r7_the_part_that_is_not_injected_is_the_loaded_one(env, monkeypatch, injected):
    from app import loader, main

    loaded_controls, loaded_embedder, wired = Controls(), object(), {}
    monkeypatch.setattr(loader, "load_models", lambda *args: (loaded_controls, loaded_embedder))
    vault = main.TemplateVault

    def spy_vault(engine, cipher, embedder):
        wired["embedder"] = embedder
        return vault(engine, cipher, embedder)

    real_biometrics = main.Biometrics

    def spy_biometrics(**kwargs):
        wired["controls"] = kwargs["controls"]
        return real_biometrics(**kwargs)

    monkeypatch.setattr(main, "TemplateVault", spy_vault)
    monkeypatch.setattr(main, "Biometrics", spy_biometrics)
    mine = object()

    main.build_app(**{injected: mine})

    loaded = {"controls": loaded_controls, "embedder": loaded_embedder}
    assert wired == loaded | {injected: mine}
