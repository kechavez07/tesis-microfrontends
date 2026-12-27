"""Adapter of controls 1 to 4 (#68, ADR-0017) against simulated MediaPipe outputs.

Each synthetic frame is a flat square whose pixel value is its position in the capture, so a fake
task knows which scripted output to return.
"""

import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

from app.pipeline import FaceBox, check_capture

DEFAULTS = {
    "face": 0.5,
    "phone": 0.5,
    "turn_degrees": 20.0,
    "blink": 0.4,
    "blink_rise": 0.2,
    "smile": 0.4,
    "liveness": 0.5,
}


def _frames(count):
    return [np.full((8, 8, 3), position, np.uint8) for position in range(count)]


class FakeTask:
    """Stands for a MediaPipe task: returns the scripted result of the frame it receives."""

    def __init__(self, results):
        self.results = results
        self.seen = []

    def detect(self, image):
        pixel = image.numpy_view()[0, 0].tolist()
        self.seen.append(pixel)
        return self.results[pixel[0]]


def _detections(*categories):
    return SimpleNamespace(
        detections=[
            SimpleNamespace(categories=[SimpleNamespace(category_name=name, score=score)])
            for name, score in categories
        ]
    )


def _box(x=1, y=2, width=4, height=5):
    return SimpleNamespace(origin_x=x, origin_y=y, width=width, height=height)


_KEYPOINTS = ((0.25, 0.5), (0.75, 0.25), (0.5, 0.5), (0.5, 0.75))


def _faces(*scores, box=None, keypoints=_KEYPOINTS):
    """BlazeFace output: pixel box and normalized keypoints: right eye, left eye, nose, mouth."""
    return SimpleNamespace(
        detections=[
            SimpleNamespace(
                categories=[SimpleNamespace(category_name=None, score=score)],
                bounding_box=box or _box(),
                keypoints=[SimpleNamespace(x=x, y=y) for x, y in keypoints],
            )
            for score in scores
        ]
    )


def _head(turned_left=0.0):
    """Head rotation matrix. Positive degrees turn towards the subject's left.

    Frames reach the server unmirrored, so the subject's left is the right side of the image: the
    nose, which points to the camera (+z), moves towards +x.
    """
    angle = np.radians(turned_left)
    matrix = np.eye(4)
    matrix[0, 0] = matrix[2, 2] = np.cos(angle)
    matrix[0, 2] = np.sin(angle)
    matrix[2, 0] = -np.sin(angle)
    assert np.sign((matrix @ [0, 0, 1, 0])[0]) == np.sign(turned_left)
    return matrix


def _point(**coordinates):
    return SimpleNamespace(**{"x": 0.5, "y": 0.5, "z": 0.0, **coordinates})


def _face_mesh(*, turned_left=0.0, blink=(0.05, 0.05), smile=(0.05, 0.05)):
    scores = {
        "eyeBlinkLeft": blink[0],
        "eyeBlinkRight": blink[1],
        "mouthSmileLeft": smile[0],
        "mouthSmileRight": smile[1],
    }
    return SimpleNamespace(
        face_landmarks=[[_point()] * 478],
        face_blendshapes=[
            [SimpleNamespace(category_name=name, score=score) for name, score in scores.items()]
        ],
        facial_transformation_matrixes=[_head(turned_left)],
    )


NO_MESH = SimpleNamespace(face_landmarks=[], face_blendshapes=[], facial_transformation_matrixes=[])


def _controls(*, faces=(), objects=(), meshes=(), **overrides):
    from app.config import ControlThresholds
    from app.mediapipe_controls import MediaPipeControls

    return MediaPipeControls(
        detector=FakeTask(list(faces)),
        objects=FakeTask(list(objects)),
        landmarker=FakeTask(list(meshes)),
        thresholds=ControlThresholds(**{**DEFAULTS, **overrides}),
    )


@pytest.mark.parametrize(
    ("scores", "passes"),
    [((), False), ((0.9,), True), ((0.5,), True), ((0.49,), False), ((0.9, 0.8), False)],
    ids=["none", "one", "at_threshold", "below_threshold", "two"],
)
def test_bio_030_exactly_one_face(scores, passes):
    controls = _controls(faces=[_faces(*scores)])

    assert (controls.single_face(_frames(1)[0]) is not None) is passes


def test_bio_030_a_weak_second_detection_is_not_a_face():
    controls = _controls(faces=[_faces(0.9, 0.2)])

    assert controls.single_face(_frames(1)[0]) is not None


def test_bio_030_the_box_of_the_single_face_is_returned_for_the_pad():
    """[BIO-030] The accepted face, not the weak detection next to it."""
    result = _faces(0.2, 0.9)
    result.detections[0].bounding_box = _box(0, 0, 1, 1)
    result.detections[1].bounding_box = _box(1, 2, 4, 5)

    assert _controls(faces=[result]).single_face(_frames(1)[0]) == FaceBox(1, 2, 4, 5)


def test_r8_alignment_points_are_eyes_nose_and_mouth_in_pixels():
    controls = _controls(faces=[_faces(0.9, keypoints=(*_KEYPOINTS, (0.1, 0.1), (0.9, 0.9)))])

    located = controls.locate(np.zeros((8, 8, 3), np.uint8))

    assert located == [(2.0, 4.0), (6.0, 2.0), (4.0, 4.0), (4.0, 6.0)]


@pytest.mark.parametrize(
    "faces",
    [
        _faces(),
        _faces(0.9, 0.8),
        _faces(0.9, keypoints=_KEYPOINTS[:3]),
        *[
            _faces(0.9, keypoints=(*_KEYPOINTS[:n], (float("nan"), 0.5), *_KEYPOINTS[n + 1 :]))
            for n in range(4)
        ],
    ],
    ids=["no_face", "two_faces", "no_mouth", "right_eye", "left_eye", "nose", "mouth"],
)
def test_r7_without_one_face_and_its_four_points_nothing_is_aligned(faces):
    assert _controls(faces=[faces]).locate(np.zeros((8, 8, 3), np.uint8)) is None


@pytest.mark.parametrize(
    ("found", "passes"),
    [
        ((), True),
        ((("cell phone", 0.49),), True),
        ((("cell phone", 0.5),), False),
        ((("remote", 0.9),), True),
        ((("remote", 0.9), ("cell phone", 0.7)), False),
    ],
    ids=["nothing", "below", "at_threshold", "other_object", "among_others"],
)
def test_bio_031_a_cell_phone_is_rejected(found, passes):
    controls = _controls(objects=[_detections(*found)])

    assert controls.no_phone(_frames(1)[0]) is passes


def test_r8_frames_reach_mediapipe_as_rgb_in_memory():
    controls = _controls(faces=[None, _faces(0.9)])
    frame = np.zeros((8, 8, 3), np.uint8)
    frame[:] = (3, 2, 1)  # OpenCV order: blue, green, red.

    controls.single_face(frame)

    assert controls.detector.seen == [[1, 2, 3]]


def test_r8_the_converted_copy_of_a_frame_is_wiped(monkeypatch):
    import cv2

    controls = _controls(faces=[_faces(0.9)] * 8)
    convert, copies = cv2.cvtColor, []
    monkeypatch.setattr(cv2, "cvtColor", lambda *args: copies.append(convert(*args)) or copies[-1])

    controls.single_face(np.full((8, 8, 3), 7, np.uint8))

    assert len(copies) == 1
    assert not copies[0].any()


def test_bio_035_the_landmarker_reads_each_frame_once_for_controls_3_and_4():
    """[BIO-035] The gesture uses the readings of control 3."""
    meshes = [_face_mesh(), _face_mesh(turned_left=30), _face_mesh()]
    controls = _controls(faces=[_faces(0.9)] * 3, objects=[_detections()] * 3, meshes=meshes)
    controls.pad = SimpleNamespace(liveness=lambda frames, faces: True)

    assert check_capture(_frames(3), gestures=("turn_left",), controls=controls) is None
    assert len(controls.landmarker.seen) == 3


def test_bio_035_landmarks_without_a_gesture_reading_fail_control_4_not_control_3():
    """[BIO-035] Each control keeps its own reason."""
    unreadable = SimpleNamespace(
        face_landmarks=[[_point()] * 478], face_blendshapes=[], facial_transformation_matrixes=[]
    )
    controls = _controls(
        faces=[_faces(0.9)] * 2, objects=[_detections()] * 2, meshes=[_face_mesh(), unreadable]
    )

    assert check_capture(_frames(2), gestures=("turn_left",), controls=controls) == "gesture"


def test_bio_032_a_face_without_landmarks_is_rejected():
    """[BIO-032] Version 1 does not detect masks or sunglasses (ADR-0017)."""
    controls = _controls(
        faces=[_faces(0.9)] * 2,
        objects=[_detections()] * 2,
        meshes=[_face_mesh(), NO_MESH],
    )

    # One frame without landmarks is enough; the gesture and the PAD never run.
    failed = check_capture(_frames(2), gestures=("turn_left",), controls=controls)

    assert failed == "no_occlusion"
    assert len(controls.landmarker.seen) == 2


def _gesture(expected, *meshes, **overrides):
    controls = _controls(meshes=meshes, **overrides)
    readings = [controls.landmarks(frame) for frame in _frames(len(meshes))]
    if any(reading is None for reading in readings):
        return False
    return controls.gesture(readings, expected)


@pytest.mark.parametrize(
    ("gesture", "turned_left", "passes"),
    [
        ("turn_left", 25, True),
        ("turn_left", -25, False),
        ("turn_right", -25, True),
        ("turn_right", 25, False),
        ("turn_left", 19, False),
        ("turn_right", -19, False),
    ],
    ids=["left", "left_to_the_right", "right", "right_to_the_left", "short_left", "short_right"],
)
def test_bio_033_turn_is_judged_on_the_side_of_the_subject(gesture, turned_left, passes):
    assert _gesture((gesture,), _face_mesh(), _face_mesh(turned_left=turned_left)) is passes


def test_bio_033_turn_is_the_change_from_the_first_frame():
    start = _face_mesh(turned_left=15)

    assert _gesture(("turn_left",), start, _face_mesh(turned_left=30)) is False
    assert _gesture(("turn_right",), start, _face_mesh(turned_left=-10)) is True


@pytest.mark.parametrize(
    ("closed", "passes"),
    [((0.4, 0.4), True), ((0.9, 0.39), False), ((0.1, 0.1), False)],
    ids=["both_eyes", "one_eye", "open"],
)
def test_bio_033_blink_needs_both_eyes_closed(closed, passes):
    assert _gesture(("blink",), _face_mesh(), _face_mesh(blink=closed)) is passes


def test_bio_033_blink_needs_open_eyes_in_the_first_frame():
    closed = _face_mesh(blink=(0.8, 0.8))

    assert _gesture(("blink",), closed, closed) is False


@pytest.mark.parametrize(
    ("before", "after", "passes"),
    [(0.39, 0.40, False), (0.21, 0.40, False), (0.2, 0.4, True), (0.05, 0.8, True)],
    ids=["just_crosses_the_threshold", "rise_just_short", "rise_at_the_limit", "real_blink"],
)
def test_bio_033_blink_needs_a_rise_from_the_first_frame(before, after, passes):
    first = _face_mesh(blink=(before, before))
    last = _face_mesh(blink=(after, after))

    assert _gesture(("blink",), first, last) is passes


@pytest.mark.parametrize(
    ("before", "after", "passes"),
    [(0.05, 0.5, True), (0.3, 0.65, False), (0.05, 0.3, False)],
    ids=["rises", "was_already_smiling", "small_rise"],
)
def test_bio_033_smile_is_the_rise_from_the_first_frame(before, after, passes):
    first = _face_mesh(smile=(before, before))
    last = _face_mesh(smile=(after, after))

    assert _gesture(("smile",), first, last) is passes


def test_bio_033_gestures_must_happen_in_the_requested_order():
    neutral, blink, left = _face_mesh(), _face_mesh(blink=(0.8, 0.8)), _face_mesh(turned_left=30)

    assert _gesture(("blink", "turn_left"), neutral, blink, left) is True
    assert _gesture(("blink", "turn_left"), neutral, left, blink) is False
    assert _gesture(("blink", "turn_left"), neutral, blink, neutral) is False


def test_bio_033_one_frame_cannot_satisfy_both_gestures():
    both = _face_mesh(turned_left=30, blink=(0.8, 0.8))

    assert _gesture(("blink", "turn_left"), _face_mesh(), both) is False


@pytest.mark.parametrize("broken", [0, 1], ids=["first_frame", "later_frame"])
def test_bio_033_a_frame_without_landmarks_fails_the_gesture(broken):
    meshes = [_face_mesh(), _face_mesh(turned_left=30), _face_mesh()]
    meshes[broken] = NO_MESH

    assert _gesture(("turn_left",), *meshes) is False


@pytest.mark.parametrize("expected", [(), ("wink",)], ids=["no_gesture", "unknown_gesture"])
def test_r7_an_empty_or_unknown_challenge_is_not_passed(expected):
    assert _gesture(expected, _face_mesh(), _face_mesh(turned_left=30)) is False


NOT_FINITE = pytest.mark.parametrize(
    "value", [float("nan"), float("inf"), float("-inf")], ids=["nan", "inf", "minus_inf"]
)


@NOT_FINITE
def test_r7_a_non_finite_face_score_fails_control_1(value):
    # Next to a good face, so that ignoring the broken detection is not enough.
    controls = _controls(faces=[_faces(0.9, value)])

    assert controls.single_face(_frames(1)[0]) is None


@NOT_FINITE
@pytest.mark.parametrize("name", ["cell phone", "remote"])
def test_r7_a_non_finite_object_score_fails_control_2(name, value):
    controls = _controls(objects=[_detections((name, value))])

    assert controls.no_phone(_frames(1)[0]) is False


@NOT_FINITE
@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_r7_a_non_finite_landmark_fails_control_3(axis, value):
    mesh = _face_mesh()
    mesh.face_landmarks[0][477] = _point(**{axis: value})

    assert _controls(meshes=[mesh]).landmarks(_frames(1)[0]) is None


def _broken_blendshape(name, value):
    mesh = _face_mesh(turned_left=30)
    next(s for s in mesh.face_blendshapes[0] if s.category_name == name).score = value
    return mesh


def _broken_yaw(value):
    mesh = _face_mesh(turned_left=30)
    mesh.facial_transformation_matrixes[0][0][2] = value
    return mesh


@NOT_FINITE
@pytest.mark.parametrize(
    "broken",
    ["eyeBlinkLeft", "eyeBlinkRight", "mouthSmileLeft", "mouthSmileRight", "yaw"],
)
def test_r7_a_non_finite_reading_fails_control_4(broken, value):
    """The broken frame fails the gesture even if another frame satisfies it."""
    mesh = _broken_yaw(value) if broken == "yaw" else _broken_blendshape(broken, value)

    assert _gesture(("turn_left",), _face_mesh(), mesh, _face_mesh(turned_left=30)) is False


def test_r7_thresholds_come_from_the_configuration():
    turned = (_face_mesh(), _face_mesh(turned_left=25))
    blinked = (_face_mesh(), _face_mesh(blink=(0.8, 0.8)))

    assert _gesture(("turn_left",), *turned, turn_degrees=30.0) is False
    assert _gesture(("blink",), *blinked, blink_rise=0.9) is False
    assert _controls(faces=[_faces(0.6)], face=0.7).single_face(_frames(1)[0]) is None
    assert _controls(objects=[_detections(("cell phone", 0.6))], phone=0.7).no_phone(_frames(1)[0])


def test_r7_mediapipe_tasks_are_never_used_by_two_requests_at_once():
    controls = _controls(faces=[_faces(0.9)])
    running, overlaps = [], []
    detect = controls.detector.detect

    def slow_detect(image):
        running.append(1)
        overlaps.append(len(running))
        time.sleep(0.02)
        running.pop()
        return detect(image)

    controls.detector.detect = slow_detect
    threads = [
        threading.Thread(target=controls.single_face, args=(_frames(1)[0],)) for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert overlaps == [1, 1, 1, 1]


def test_r15_closing_the_controls_closes_the_three_mediapipe_tasks():
    controls, closed = _controls(), []
    for name in ("detector", "objects", "landmarker"):
        getattr(controls, name).close = lambda name=name: closed.append(name)

    controls.close()

    assert sorted(closed) == ["detector", "landmarker", "objects"]
