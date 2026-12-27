"""Loads the three engines at startup: MediaPipe, PyTorch (PAD) and TensorFlow (ArcFace).

The heavy libraries are imported inside the functions: the `runtime-ci` factory injects its own
parts and never loads them. Any failure raises, so the service does not start (R7).

`python -m app.loader` loads everything and exits: the image build runs it in `runtime`.
"""

import os
from pathlib import Path

import numpy as np

from app.config import ControlThresholds, control_thresholds
from app.pipeline import FaceBox

MODELS_DIR = Path(__file__).parents[1] / "models"


def _warm_up(controls, embedder) -> None:
    """One inference per model, on a black frame: a model that cannot run stops the start."""
    frame = np.zeros((480, 640, 3), np.uint8)
    controls.single_face(frame)
    controls.no_phone(frame)
    controls.landmarks(frame)
    controls.pad.score([frame], [FaceBox(200, 120, 200, 200)])
    embedder.infer(np.zeros((1, 112, 112, 3), np.float32))


def load_models(models: Path, thresholds: ControlThresholds):
    """The capture controls (1 to 5) and the embedder (6)."""
    from app import arcface, pad
    from app.mediapipe_controls import load_controls

    controls = load_controls(models, thresholds)
    try:
        controls.pad = pad.load_pad(models, thresholds.liveness)
        embedder = arcface.load_embedder(models, controls.locate)
        _warm_up(controls, embedder)
    except BaseException:
        controls.close()
        raise
    return controls, embedder


def load_calibration_embedder(models: Path):
    """The embedder alone, aligned with the same detector and threshold as the service."""
    from app import arcface
    from app.mediapipe_controls import load_controls

    controls = load_controls(models, control_thresholds(os.environ))
    return arcface.load_embedder(models, controls.locate)


if __name__ == "__main__":
    load_models(MODELS_DIR, control_thresholds(os.environ))[0].close()
