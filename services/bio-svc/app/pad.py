"""Control 5, passive presentation attack detection with Silent-Face (ADR-0017).

The score of a capture is the mean probability of the "real" class over both models and every
frame. It is stricter than upstream, which only asks "real" to be the highest of three classes.
Anything that cannot be judged scores NaN, which never passes.
"""

import io
import math
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
import torch

from app.pipeline import FaceBox
from app.silent_face import minifasnet
from app.silent_face.crop import crop

_REAL = 1
_SIZE = (80, 80)
# (weights file, architecture, scale of the face box): the file name encodes the last two.
_MODELS = (
    ("2.7_80x80_MiniFASNetV2.pth", minifasnet.MiniFASNetV2, 2.7),
    ("4_0_0_80x80_MiniFASNetV1SE.pth", minifasnet.MiniFASNetV1SE, 4.0),
)


class SilentFacePad:
    def __init__(self, models: Sequence[tuple[Callable, float]], threshold: float) -> None:
        self._models = models
        self._threshold = threshold

    def _real(self, model, scale: float, frame: np.ndarray, face: FaceBox) -> float:
        # Upstream feeds BGR from 0 to 255, without normalising.
        pixels = crop(frame, face, scale, _SIZE)
        batch = torch.from_numpy(pixels.transpose(2, 0, 1)[None].astype(np.float32))
        try:
            with torch.inference_mode():
                logits = model(batch)
            if not torch.isfinite(logits).all():
                return math.nan
            return float(torch.softmax(logits, dim=1)[0, _REAL])
        finally:
            batch.zero_()
            pixels.fill(0)

    def score(self, frames: Sequence[np.ndarray], faces: Sequence[FaceBox | None]) -> float:
        if not frames or len(frames) != len(faces):
            return math.nan
        if any(face is None or face.width <= 0 or face.height <= 0 for face in faces):
            return math.nan
        values = [
            self._real(model, scale, frame, face)
            for model, scale in self._models
            for frame, face in zip(frames, faces, strict=True)
        ]
        return sum(values) / len(values)

    def liveness(self, frames: Sequence[np.ndarray], faces: Sequence[FaceBox | None]) -> bool:
        return self.score(frames, faces) >= self._threshold


def _load(path: Path, architecture) -> torch.nn.Module:
    # These are pickle files: the safe unpickler is never turned off. torch is pinned to a version
    # that still reads their legacy format this way (see CLAUDE.md).
    state = torch.load(io.BytesIO(path.read_bytes()), map_location="cpu", weights_only=True)
    model = architecture(conv6_kernel=(5, 5))  # For 80x80 inputs.
    model.load_state_dict({name.removeprefix("module."): value for name, value in state.items()})
    return model.eval()


def load_pad(models: Path, threshold: float) -> SilentFacePad:
    """Loads the pinned weights of `models/manifest.sha256`. A missing file raises."""
    weights = models / "silent-face"
    loaded = [(_load(weights / name, architecture), scale) for name, architecture, scale in _MODELS]
    return SilentFacePad(loaded, threshold)
