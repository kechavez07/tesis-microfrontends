"""Control 6, the ArcFace embedding with the weights of DeepFace 0.0.99 (ADR-0017).

Only the ArcFace submodule is used: the face points come from MediaPipe. The input is NOT what
`DeepFace.represent` builds (box crop, BGR in [0, 1]): with it too many different photos fell
under τ (#68). The face is warped by a similarity transform (turn, one scale, shift) onto the
112x112 reference points ArcFace models are trained with, in RGB, as (x - 127.5) / 128.

The reference points are `arcface_dst` of InsightFace (`python-package/insightface/utils/
face_align.py`, commit c183a873), whose README releases the code under the MIT License. BlazeFace
gives one mouth point, so the two mouth corners are averaged.
"""

import os
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np

from app.templates import EmbeddingError, NoFaceError

_SIDE = 112
_DIMENSION = 512
_WEIGHTS = Path("deepface", ".deepface", "weights", "arcface_weights.h5")
# The subject's right eye (on the image's left), left eye, nose tip and mouth centre.
_REFERENCE = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [(41.5493 + 70.7299) / 2, (92.3655 + 92.2041) / 2],
    ]
)


def _similarity(points) -> np.ndarray:
    """The 2x3 matrix `[[a, -b, x], [b, a, y]]` that best takes `points` onto the reference.

    Least squares over the four points. It cannot mirror, stretch or shear.
    """
    source = np.asarray(points, np.float64)
    if source.shape != _REFERENCE.shape or not np.isfinite(source).all():
        raise NoFaceError
    x, y = source[:, 0], source[:, 1]
    one, zero = np.ones_like(x), np.zeros_like(x)
    system = np.concatenate(
        [np.stack([x, -y, one, zero], axis=1), np.stack([y, x, zero, one], axis=1)]
    )
    try:
        solution, _, rank, _ = np.linalg.lstsq(system, _REFERENCE.T.ravel(), rcond=None)
        a, b, shift_x, shift_y = solution
        # Coincident points leave the turn and the scale undetermined.
        if rank < 4 or not np.isfinite(solution).all() or not np.hypot(a, b) > 0:
            raise NoFaceError
        return np.array([[a, -b, shift_x], [b, a, shift_y]])
    finally:
        source.fill(0)
        system.fill(0)


def _normalise(face: np.ndarray) -> np.ndarray:
    """A BGR face as the model batch: RGB, (x - 127.5) / 128."""
    batch = face[None, :, :, ::-1].astype(np.float32)
    batch -= 127.5
    batch /= 128.0
    return batch


class ArcFaceEmbedder:
    # A template is only compared with one made from the same input: changing it changes this.
    version_modelo = "arcface-deepface-0.0.99-plantilla-rgb"

    def __init__(self, infer: Callable[[np.ndarray], np.ndarray], locate: Callable) -> None:
        """`locate` returns right eye, left eye, nose and mouth in pixels, or `None`."""
        self.infer = infer
        self._locate = locate

    def _input(self, frame: np.ndarray) -> np.ndarray:
        points = self._locate(frame)
        if points is None:
            raise NoFaceError
        face = cv2.warpAffine(
            frame, _similarity(points), (_SIDE, _SIDE), flags=cv2.INTER_LINEAR, borderValue=0
        )
        try:
            return _normalise(face)
        finally:
            face.fill(0)

    def embed(self, frame: np.ndarray) -> np.ndarray:
        batch = self._input(frame)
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
