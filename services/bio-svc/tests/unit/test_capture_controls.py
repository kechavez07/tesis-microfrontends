"""Server-side gesture and liveness controls: order, short-circuit and threshold.

The controls are injected, so these tests need no model and no real face. Frames are synthetic
arrays generated here (R8). Order: `docs/arquitectura/alcance-funcional.md`, section 1.
"""

import numpy as np
import pytest

ORDER = ("gesture", "liveness")


def synthetic_frames(count=3):
    rng = np.random.default_rng(68)
    return [rng.integers(0, 256, (64, 64, 3), dtype=np.uint8) for _ in range(count)]


class FakeControls:
    """Passes every control except the ones named in `failing`, and records each call."""

    def __init__(self, failing=(), bad_frame=None):
        self.failing = set(failing)
        self.bad_frame = bad_frame
        self.calls = []

    def _answer(self, name, frame=None):
        self.calls.append(name)
        if name not in self.failing:
            return True
        return self.bad_frame is not None and frame is not self.bad_frame

    def gesture(self, frames, expected):
        return self._answer("gesture")

    def liveness(self, frame):
        return self._answer("liveness", frame)


def check(frames, controls):
    from app.pipeline import check_capture

    return check_capture(frames, gestures=("blink", "smile"), controls=controls)


def test_bio_005_a_valid_capture_runs_the_controls_in_order():
    """[BIO-005] Gesture first, then liveness."""
    controls = FakeControls()

    assert check(synthetic_frames(), controls) is None
    assert tuple(dict.fromkeys(controls.calls)) == ORDER


@pytest.mark.parametrize("failed", ORDER)
def test_bio_005_the_first_failed_control_stops_the_pipeline(failed):
    """[BIO-005] Nothing after the failed control runs."""
    controls = FakeControls(failing=[failed])

    assert check(synthetic_frames(), controls) == failed
    assert tuple(dict.fromkeys(controls.calls)) == ORDER[: ORDER.index(failed) + 1]


def test_bio_005_one_bad_frame_fails_liveness():
    """[BIO-005] Checking only the first frame is not enough."""
    frames = synthetic_frames()
    controls = FakeControls(failing=["liveness"], bad_frame=frames[-1])

    assert check(frames, controls) == "liveness"


def test_bio_005_a_capture_without_frames_is_rejected():
    """[BIO-005] Fail closed: an empty capture never passes."""
    controls = FakeControls()

    assert check([], controls) == "gesture"
    assert controls.calls == []


@pytest.mark.parametrize(
    ("distance", "expected"),
    [(0.49, True), (0.5, True), (0.5000001, False), (float("nan"), False)],
)
def test_bio_004_match_accepts_only_a_distance_up_to_tau(distance, expected):
    """[BIO-004] `distance <= tau` (ADR-0021); tau comes from configuration."""
    from app.pipeline import is_match

    assert is_match(distance, tau=0.5) is expected
