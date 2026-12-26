"""Controls 1 to 4 of ADR-0017 with MediaPipe. Frames only live in memory (R8).

Control 3 only requires face landmarks. It does NOT detect masks or sunglasses: the landmarker
usually returns a full mesh for a covered face.

A non-finite number in anything a control reads fails that control.

`mp.Image` keeps its own native, read-only copy of each frame. It is released with the object but
never overwritten; only the NumPy copy made here is wiped.

Not wired into `app.main` yet: without controls 5 and 6 the service keeps failing closed (#68).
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

_PHONE = "cell phone"
_BLENDSHAPES = ("eyeBlinkLeft", "eyeBlinkRight", "mouthSmileLeft", "mouthSmileRight")


@dataclass(frozen=True)
class _Reading:
    """What a gesture looks at in one frame."""

    yaw: float  # Degrees; positive towards the subject's left (frames arrive unmirrored).
    blink: float  # The less closed eye.
    smile: float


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

    def single_face(self, frame: np.ndarray) -> bool:
        found = self._detect(self.detector, frame).detections
        scores = [detection.categories[0].score for detection in found]
        return _finite(*scores) and sum(score >= self._thresholds.face for score in scores) == 1

    def no_phone(self, frame: np.ndarray) -> bool:
        found = self._detect(self.objects, frame).detections
        categories = [category for detection in found for category in detection.categories]
        return _finite(*(category.score for category in categories)) and not any(
            category.category_name == _PHONE and category.score >= self._thresholds.phone
            for category in categories
        )

    def no_occlusion(self, frame: np.ndarray) -> bool:
        """The face has landmarks (BIO-032). The name is the contract's: it detects no occlusion."""
        faces = self._detect(self.landmarker, frame).face_landmarks
        return bool(faces) and all(
            _finite(point.x, point.y, point.z) for face in faces for point in face
        )

    def gesture(self, frames: Sequence[np.ndarray], expected: Sequence[str]) -> bool:
        """The gestures, in the requested order, each on a later frame than the previous one."""
        if not frames or not expected or not set(expected) <= _GESTURES.keys():
            return False
        readings = [_reading(self._detect(self.landmarker, frame)) for frame in frames]
        if None in readings:
            return False
        first = readings[0]
        later = iter(readings[1:])
        # `any` consumes the iterator, so the next gesture starts after the matching frame.
        return all(
            any(_GESTURES[gesture](first, now, self._thresholds) for now in later)
            for gesture in expected
        )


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
