"""Controls 1 to 4 with the pinned MediaPipe weights and synthetic frames without a face (R8)."""

import zipfile
from pathlib import Path

import numpy as np
import pytest

from app.pipeline import check_capture

MODELS = Path(__file__).parents[2] / "models"


def _frames():
    noise = np.random.default_rng(68).integers(0, 256, (480, 640, 3), np.uint8)
    ramp = np.linspace(0, 255, 640, dtype=np.uint8)
    return {
        "black": np.zeros((480, 640, 3), np.uint8),
        "noise": noise,
        "gradient": np.repeat(np.tile(ramp, (480, 1))[..., None], 3, axis=2),
    }


@pytest.fixture(scope="module")
def controls():
    from app.config import ControlThresholds
    from app.mediapipe_controls import load_controls

    thresholds = ControlThresholds(
        face=0.5, phone=0.5, turn_degrees=20.0, blink=0.4, blink_rise=0.2, smile=0.4
    )
    return load_controls(MODELS, thresholds)


@pytest.mark.parametrize(
    ("name", "rejected_by"),
    # BlazeFace scores about 0.6 on some random noise: control 3 is what stops it.
    [("black", "single_face"), ("gradient", "single_face"), ("noise", "no_occlusion")],
)
def test_bio_030_a_capture_without_a_face_is_rejected(controls, name, rejected_by):
    frame = _frames()[name]

    failed = check_capture([frame] * 15, gestures=("blink", "smile"), controls=controls)

    assert failed == rejected_by
    assert controls.no_occlusion(frame) is False
    assert controls.gesture([frame, frame], ("blink", "smile")) is False
    # The object detector does load and run: there is no phone in these frames.
    assert controls.no_phone(frame) is True


def test_bio_031_the_pinned_model_knows_the_cell_phone_label():
    """A synthetic frame cannot force a detection: the labels are read from the model itself."""
    from app.mediapipe_controls import _PHONE

    # TFLite packs the label file as a zip appended to the model.
    with zipfile.ZipFile(MODELS / "mediapipe" / "efficientdet_lite0.tflite") as model:
        labels = model.read("labels.txt").decode().splitlines()

    assert _PHONE in labels


def test_r15_missing_weights_stop_the_load(tmp_path):
    from app.config import ControlThresholds
    from app.mediapipe_controls import load_controls

    thresholds = ControlThresholds(
        face=0.5, phone=0.5, turn_degrees=20.0, blink=0.4, blink_rise=0.2, smile=0.4
    )

    with pytest.raises(FileNotFoundError):
        load_controls(tmp_path, thresholds)
