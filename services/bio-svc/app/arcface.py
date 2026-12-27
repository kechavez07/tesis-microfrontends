"""Control 6, the ArcFace embedding of DeepFace 0.0.99 (ADR-0017).

Only the ArcFace submodule is used: the face and its eyes come from MediaPipe. The model input
mirrors `DeepFace.represent`: levelled with the eyes, BGR in [0, 1], letterboxed into 112x112.
"""

import math
import os
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np

from app.templates import EmbeddingError, NoFaceError

_SIDE = 112
_DIMENSION = 512
_WEIGHTS = Path("deepface", ".deepface", "weights", "arcface_weights.h5")


def _aligned_face(frame: np.ndarray, box, right_eye, left_eye) -> np.ndarray:
    """A copy of the face box, after turning the frame until both eyes are level."""
    x, y, width, height = box
    angle = math.degrees(math.atan2(left_eye[1] - right_eye[1], left_eye[0] - right_eye[0]))
    turn = cv2.getRotationMatrix2D((x + width / 2, y + height / 2), angle, 1.0)
    turned = cv2.warpAffine(frame, turn, frame.shape[1::-1], flags=cv2.INTER_CUBIC)
    try:
        face = turned[max(y, 0) : max(y + height, 0), max(x, 0) : max(x + width, 0)].copy()
    finally:
        turned.fill(0)
    if not face.size:
        raise NoFaceError
    return face


def _letterbox(face: np.ndarray) -> np.ndarray:
    scaled = face.astype(np.float32) / 255.0
    factor = min(_SIDE / scaled.shape[0], _SIDE / scaled.shape[1])
    width, height = (max(int(side * factor), 1) for side in scaled.shape[1::-1])
    resized = cv2.resize(scaled, (width, height))
    top, left = (_SIDE - height) // 2, (_SIDE - width) // 2
    batch = np.zeros((1, _SIDE, _SIDE, 3), np.float32)
    batch[0, top : top + height, left : left + width] = resized
    scaled.fill(0)
    resized.fill(0)
    return batch


class ArcFaceEmbedder:
    version_modelo = "arcface-deepface-0.0.99"

    def __init__(self, infer: Callable[[np.ndarray], np.ndarray], locate: Callable) -> None:
        """`locate` returns `(box, right_eye, left_eye)`, or `None` without exactly one face."""
        self.infer = infer
        self._locate = locate

    def embed(self, frame: np.ndarray) -> np.ndarray:
        located = self._locate(frame)
        if located is None:
            raise NoFaceError
        face = _aligned_face(frame, *located)
        try:
            batch = _letterbox(face)
        finally:
            face.fill(0)
        try:
            output = np.asarray(self.infer(batch))
        finally:
            batch.fill(0)
        embedding = np.array(output[0], dtype=np.float32)
        if output.flags.writeable:
            output.fill(0)
        if embedding.shape != (_DIMENSION,) or not np.isfinite(embedding).all():
            embedding.fill(0)
            raise EmbeddingError
        return embedding


def load_embedder(models: Path, locate: Callable) -> ArcFaceEmbedder:
    """Loads the pinned ArcFace weights. A missing file raises before DeepFace can download it."""
    weights = models / _WEIGHTS
    if not weights.is_file():
        raise FileNotFoundError(weights)
    # Read by DeepFace and Keras when they are imported or used.
    os.environ["DEEPFACE_HOME"] = str(models / "deepface")
    os.environ["TF_USE_LEGACY_KERAS"] = "1"
    from deepface.models.facial_recognition import ArcFace

    model = ArcFace.load_model()
    return ArcFaceEmbedder(lambda batch: model(batch, training=False).numpy(), locate)
