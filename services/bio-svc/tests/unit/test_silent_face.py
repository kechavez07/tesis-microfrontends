"""[BIO-005] Control 5, Silent-Face (ADR-0017). Only synthetic frames, never a face (R8).

The preprocessing mirrors upstream at commit b6d5f04: BGR, 0 to 255 without scaling, one crop per
model around the face box, and class 1 meaning a real face.
"""

from pathlib import Path

import numpy as np
import pytest
import torch

from app.pipeline import FaceBox

SERVICE = Path(__file__).parents[2]
MODELS = SERVICE / "models"
CENTRE = FaceBox(270, 190, 100, 100)


def _frame(value, size=(480, 640)):
    return np.full((*size, 3), value, np.uint8)


class FakeModel:
    """Returns the logits whose softmax gives the scripted real probability of each frame."""

    def __init__(self, *real):
        self.real = real
        self.inputs = []

    def __call__(self, batch):
        real = self.real[len(self.inputs) % len(self.real)]
        self.inputs.append(batch.clone())
        rest = (1 - real) / 2
        return torch.log(torch.tensor([[rest, real, rest]], dtype=torch.float64))


def _pad(*models, threshold=0.5, scales=(2.7, 4.0)):
    from app.pad import SilentFacePad

    return SilentFacePad(list(zip(models, scales, strict=False)), threshold)


def _capture(count=3):
    return [_frame(position) for position in range(count)], [CENTRE] * count


def test_bio_005_the_score_is_the_mean_real_probability_over_models_and_frames():
    pad = _pad(FakeModel(0.9, 0.2, 0.7), FakeModel(0.7, 0.2, 0.3))

    assert pad.score(*_capture()) == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("real", "passes"),
    [((0.9, 0.2, 0.7), True), ((0.9, 0.2, 0.2), False)],
    ids=["mean_above_with_one_low_frame", "mean_below_with_one_high_frame"],
)
def test_bio_005_the_capture_is_judged_by_its_mean(real, passes):
    """[BIO-005] One frame does not decide, neither way (ADR-0017)."""
    assert _pad(FakeModel(*real), FakeModel(*real)).liveness(*_capture()) is passes


def test_bio_005_a_score_equal_to_the_threshold_passes():
    score = _pad(FakeModel(0.6), FakeModel(0.6)).score(*_capture(1))

    at = _pad(FakeModel(0.6), FakeModel(0.6), threshold=score)
    above = _pad(FakeModel(0.6), FakeModel(0.6), threshold=float(np.nextafter(score, 1)))

    assert at.liveness(*_capture(1)) is True
    assert above.liveness(*_capture(1)) is False


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_r7_a_non_finite_output_in_any_frame_fails_closed(value):
    class Broken(FakeModel):
        def __call__(self, batch):
            logits = super().__call__(batch)
            if len(self.inputs) == 2:
                logits[0, 0] = value
            return logits

    assert _pad(FakeModel(0.99), Broken(0.99)).liveness(*_capture()) is False


@pytest.mark.parametrize(
    ("frames", "faces"),
    [([], []), ([_frame(0)], []), ([_frame(0)], [None])],
    ids=["no_frames", "no_boxes", "missing_box"],
)
def test_r7_without_a_box_per_frame_the_pad_fails_closed(frames, faces):
    assert _pad(FakeModel(0.99), FakeModel(0.99)).liveness(frames, faces) is False


def test_bio_005_each_model_gets_a_bgr_80x80_crop_with_values_up_to_255():
    model = FakeModel(0.9)
    frame = _frame(0)
    frame[:] = (10, 120, 250)

    _pad(model, FakeModel(0.9)).score([frame], [CENTRE])

    batch = model.inputs[0]
    assert batch.shape == (1, 3, 80, 80) and batch.dtype == torch.float32
    assert [batch[0, channel].unique().tolist() for channel in range(3)] == [[10], [120], [250]]


@pytest.mark.parametrize(
    ("scale", "box", "region"),
    [
        (2.7, CENTRE, (185, 105, 455, 375)),
        (4.0, CENTRE, (120, 40, 520, 440)),
        (2.7, FaceBox(0, 0, 100, 100), (0, 0, 270, 270)),
    ],
    ids=["2.7", "4.0", "shifted_inside_the_frame"],
)
def test_bio_005_the_crop_is_the_face_box_scaled_like_upstream(scale, box, region):
    left, top, right, bottom = region
    frame = _frame(0)
    frame[top : bottom + 1, left : right + 1] = 50
    frame[top + 20 : bottom - 19, left + 20 : right - 19] = 200
    model = FakeModel(0.9)

    _pad(model, scales=(scale,)).score([frame], [box])

    crop = model.inputs[0][0, 0]
    # The 20 px ring stays at the edges and nothing outside the region gets in.
    assert {crop[0, 0].item(), crop[79, 79].item()} == {50.0}
    assert crop[40, 40].item() == 200.0
    assert crop.min().item() == 50.0


@pytest.fixture(scope="module")
def loaded():
    from app.pad import load_pad

    calls, original = [], torch.load

    def spy(*args, **kwargs):
        calls.append(kwargs.get("weights_only"))
        return original(*args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(torch, "load", spy)
        return load_pad(MODELS, 0.5), calls


def test_r15_the_pinned_weights_load_with_weights_only(loaded):
    """[BIO-005] Both pickle files, never with `weights_only=False`."""
    _, calls = loaded

    assert calls == [True, True]


def test_bio_005_the_pinned_models_score_a_synthetic_frame(loaded):
    pad, _ = loaded
    noise = np.random.default_rng(68).integers(0, 256, (480, 640, 3), np.uint8)

    score = pad.score([noise], [CENTRE])

    assert 0.0 <= score <= 1.0
    assert pad.score([noise], [CENTRE]) == score  # Evaluation mode: no dropout.


def test_r15_the_service_never_disables_weights_only():
    sources = list((SERVICE / "app").rglob("*.py"))

    assert sources
    assert not [p.name for p in sources if "weights_only=False" in p.read_text(encoding="utf-8")]


def test_r15_the_copied_silent_face_code_keeps_its_licence_and_notice():
    folder = SERVICE / "app" / "silent_face"

    assert "Apache License" in (folder / "LICENSE").read_text(encoding="utf-8")
    notice = (folder / "NOTICE").read_text(encoding="utf-8")
    assert "Minivision" in notice and "b6d5f04ad78778917853b25c778acef6d5626d15" in notice
