"""Controls 1 to 4 of ADR-0017 with MediaPipe. Frames only live in memory (R8).

Control 3 only requires face landmarks. It does NOT detect masks or sunglasses: the landmarker
usually returns a full mesh for a covered face.

Each frame is processed once: control 1 returns the face box that the PAD (control 5) reuses, and
control 3 returns the reading that the gesture (control 4) reuses.

A non-finite number in anything a control reads fails that control.

`mp.Image` keeps its own native, read-only copy of each frame. It is released with the object but
never overwritten; only the NumPy copy made here is wiped.
"""

import math
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from app.config import ControlThresholds
from app.pipeline import FaceBox

_PHONE = "cell phone"
_BLENDSHAPES = ("eyeBlinkLeft", "eyeBlinkRight", "mouthSmileLeft", "mouthSmileRight")


@dataclass(frozen=True)
class _Reading:
    """What a gesture looks at in one frame."""

    yaw: float  # Degrees; positive towards the subject's left (frames arrive unmirrored).
    blink: float  # The less closed eye.
    smile: float


@dataclass(frozen=True)
class Landmarks:
    """A frame with face landmarks. `reading` is `None` if no gesture can be read from them."""

    reading: _Reading | None


def _finite(*values: float) -> bool:
    return all(map(math.isfinite, values))


def _reading(result) -> _Reading | None:
    if not (result.face_blendshapes and result.facial_transformation_matrixes):
        return None
    scores = {shape.category_name: shape.score for shape in result.face_blendshapes[0]}
    if not all(name in scores for name in _BLENDSHAPES):
        return None
    sine = float(result.facial_transformation_matrixes[0][0][2])
    # Before `min` and `max`: they can drop a NaN or clamp an infinity into a valid angle.
    if not _finite(sine, *(scores[name] for name in _BLENDSHAPES)):
        return None
    return _Reading(
        yaw=math.degrees(math.asin(min(max(sine, -1.0), 1.0))),
        blink=min(scores["eyeBlinkLeft"], scores["eyeBlinkRight"]),
        smile=(scores["mouthSmileLeft"] + scores["mouthSmileRight"]) / 2,
    )


# Each gesture is judged on a frame against the first one, which the capture takes before it.
_GESTURES = {
    "turn_left": lambda first, now, limits: now.yaw - first.yaw >= limits.turn_degrees,
    "turn_right": lambda first, now, limits: first.yaw - now.yaw >= limits.turn_degrees,
    "blink": lambda first, now, limits: (
        first.blink < limits.blink <= now.blink and now.blink - first.blink >= limits.blink_rise
    ),
    "smile": lambda first, now, limits: now.smile - first.smile >= limits.smile,
}


class MediaPipeControls:
    def __init__(self, *, detector, objects, landmarker, thresholds: ControlThresholds) -> None:
        self.detector = detector
        self.objects = objects
        self.landmarker = landmarker
        self.pad = None  # Control 5, set by `app.loader`.
        self._thresholds = thresholds
        # The tasks are not documented as thread safe and requests run in a thread pool.
        self._lock = threading.Lock()

    def _detect(self, task, frame: np.ndarray):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        try:
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            with self._lock:
                return task.detect(image)
        finally:
            rgb.fill(0)

    def _faces(self, frame: np.ndarray) -> list:
        """The detections over the threshold; none if any score is not finite."""
        found = self._detect(self.detector, frame).detections
        if not _finite(*(detection.categories[0].score for detection in found)):
            return []
        return [d for d in found if d.categories[0].score >= self._thresholds.face]

    def single_face(self, frame: np.ndarray) -> FaceBox | None:
        faces = self._faces(frame)
        return _box(faces[0]) if len(faces) == 1 else None

    def locate(self, frame: np.ndarray):
        """Right eye, left eye, nose and mouth of the single face, in pixels, to align it."""
        faces = self._faces(frame)
        if len(faces) != 1:
            return None
        height, width = frame.shape[:2]
        # BlazeFace keypoints, in this order; the eyes are the subject's. The ears come after.
        points = [(point.x * width, point.y * height) for point in faces[0].keypoints[:4]]
        if len(points) != 4 or not all(_finite(*point) for point in points):
            return None
        return points

    def no_phone(self, frame: np.ndarray) -> bool:
        found = self._detect(self.objects, frame).detections
        categories = [category for detection in found for category in detection.categories]
        return _finite(*(category.score for category in categories)) and not any(
            category.category_name == _PHONE and category.score >= self._thresholds.phone
            for category in categories
        )

    def landmarks(self, frame: np.ndarray) -> Landmarks | None:
        """Control 3 (BIO-032). `None` without finite landmarks: it detects no occlusion."""
        result = self._detect(self.landmarker, frame)
        faces = result.face_landmarks
        if not faces or not all(_finite(p.x, p.y, p.z) for face in faces for p in face):
            return None
        return Landmarks(_reading(result))

    def gesture(self, readings: Sequence[Landmarks], expected: Sequence[str]) -> bool:
        """The gestures, in the requested order, each on a later frame than the previous one."""
        if not readings or not expected or not set(expected) <= _GESTURES.keys():
            return False
        read = [landmarks.reading for landmarks in readings]
        if None in read:
            return False
        first = read[0]
        later = iter(read[1:])
        # `any` consumes the iterator, so the next gesture starts after the matching frame.
        return all(
            any(_GESTURES[gesture](first, now, self._thresholds) for now in later)
            for gesture in expected
        )

    def liveness(self, frames: Sequence[np.ndarray], faces: Sequence[FaceBox]) -> bool:
        """Control 5. Without a PAD it fails closed."""
        return self.pad is not None and self.pad.liveness(frames, faces)

    def close(self) -> None:
        for task in (self.detector, self.objects, self.landmarker):
            task.close()


def _box(detection) -> FaceBox:
    box = detection.bounding_box
    return FaceBox(box.origin_x, box.origin_y, box.width, box.height)


def _options(path: Path) -> BaseOptions:
    # From memory: MediaPipe never receives a path.
    return BaseOptions(model_asset_buffer=path.read_bytes())


def load_controls(models: Path, thresholds: ControlThresholds) -> MediaPipeControls:
    """Loads the pinned weights of `models/manifest.sha256`. A missing file raises."""
    weights = models / "mediapipe"
    detector = vision.FaceDetector.create_from_options(
        vision.FaceDetectorOptions(
            base_options=_options(weights / "blaze_face_short_range.tflite"),
            min_detection_confidence=thresholds.face,
        )
    )
    objects = vision.ObjectDetector.create_from_options(
        vision.ObjectDetectorOptions(
            base_options=_options(weights / "efficientdet_lite0.tflite"),
            category_allowlist=[_PHONE],
            score_threshold=thresholds.phone,
        )
    )
    landmarker = vision.FaceLandmarker.create_from_options(
        vision.FaceLandmarkerOptions(
            base_options=_options(weights / "face_landmarker.task"),
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
            num_faces=1,
        )
    )
    return MediaPipeControls(
        detector=detector, objects=objects, landmarker=landmarker, thresholds=thresholds
    )
