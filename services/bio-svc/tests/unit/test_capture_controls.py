"""Server-side capture controls 1 to 5: order, short-circuit and threshold.

The controls are injected, so these tests need no model and no real face. Frames are synthetic
arrays generated here (R8). Order: scenarios BIO-030 to BIO-035.
"""

import numpy as np
import pytest

ORDER = ("single_face", "no_phone", "no_occlusion", "gesture", "liveness")


def synthetic_frames(count=3):
    rng = np.random.default_rng(68)
    return [rng.integers(0, 256, (64, 64, 3), dtype=np.uint8) for _ in range(count)]


class FakeControls:
    """Passes every control except the ones named in `failing`, and records each call.

    A face box and a landmarks reading are tokens tied to their frame, to follow where they go.
    """

    def __init__(self, failing=(), bad_frame=None):
        self.failing = set(failing)
        self.bad_frame = bad_frame
        self.calls = []
        self.boxes, self.readings = [], []
        self.gesture_input = self.liveness_input = None

    def _answer(self, name, frame=None):
        self.calls.append(name)
        if name not in self.failing:
            return True
        return self.bad_frame is not None and frame is not self.bad_frame

    def single_face(self, frame):
        if not self._answer("single_face", frame):
            return None
        self.boxes.append(("box", id(frame)))
        return self.boxes[-1]

    def no_phone(self, frame):
        return self._answer("no_phone", frame)

    def landmarks(self, frame):
        if not self._answer("no_occlusion", frame):
            return None
        self.readings.append(("reading", id(frame)))
        return self.readings[-1]

    def gesture(self, readings, expected):
        self.gesture_input = list(readings)
        return self._answer("gesture")

    def liveness(self, frames, faces):
        self.liveness_input = (list(frames), list(faces))
        return self._answer("liveness")


def check(frames, controls):
    from app.pipeline import check_capture

    return check_capture(frames, gestures=("blink", "smile"), controls=controls)


def test_bio_035_a_valid_capture_runs_every_control_in_order():
    """[BIO-035] Cheapest first."""
    controls = FakeControls()

    assert check(synthetic_frames(), controls) is None
    assert tuple(dict.fromkeys(controls.calls)) == ORDER


@pytest.mark.parametrize("failed", ORDER)
def test_bio_030_to_033_the_first_failed_control_stops_the_pipeline(failed):
    """[BIO-030] [BIO-031] [BIO-032] [BIO-033] [BIO-035] Nothing after it runs."""
    controls = FakeControls(failing=[failed])

    assert check(synthetic_frames(), controls) == failed
    assert tuple(dict.fromkeys(controls.calls)) == ORDER[: ORDER.index(failed) + 1]


@pytest.mark.parametrize("failed", ["single_face", "no_phone", "no_occlusion"])
def test_bio_030_to_032_one_bad_frame_rejects_the_whole_capture(failed):
    """[BIO-030] [BIO-031] [BIO-032] Checking only the first frame is not enough."""
    frames = synthetic_frames()

    assert check(frames, FakeControls(failing=[failed], bad_frame=frames[-1])) == failed


def test_bio_035_control_4_reuses_the_readings_of_control_3():
    """[BIO-035] One reading per frame, in capture order: the frames are not processed again."""
    frames, controls = synthetic_frames(), FakeControls()

    check(frames, controls)

    assert controls.calls.count("no_occlusion") == len(frames)
    assert controls.gesture_input == [("reading", id(frame)) for frame in frames]


def test_bio_005_the_pad_judges_the_whole_capture_once_with_the_boxes_of_control_1():
    """[BIO-005] The mean over the capture (ADR-0017), not a verdict per frame."""
    frames, controls = synthetic_frames(), FakeControls()

    check(frames, controls)

    seen, faces = controls.liveness_input
    assert controls.calls.count("liveness") == 1
    assert all(a is b for a, b in zip(seen, frames, strict=True))
    assert faces == [("box", id(frame)) for frame in frames]


def test_bio_030_a_capture_without_frames_is_rejected():
    """[BIO-030] Fail closed: no frame means no face."""
    controls = FakeControls()

    assert check([], controls) == "single_face"
    assert controls.calls == []


@pytest.mark.parametrize(
    ("distance", "expected"),
    [(0.49, True), (0.5, True), (0.5000001, False), (float("nan"), False)],
)
def test_bio_004_match_accepts_only_a_distance_up_to_tau(distance, expected):
    """[BIO-004] `distance <= tau` (ADR-0021); tau comes from configuration."""
    from app.pipeline import is_match

    assert is_match(distance, tau=0.5) is expected
