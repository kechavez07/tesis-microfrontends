"""Controles de la captura en el servidor (R7): de lo más barato a lo más caro, al primer fallo.

Los fotogramas solo viven en memoria (R8). Los controles se inyectan. Cada fotograma se procesa una
vez: la caja del control 1 la reutiliza el 5, y la lectura del control 3 la reutiliza el 4.
"""

from collections.abc import Sequence
from typing import NamedTuple, Protocol

import numpy as np


class FaceBox(NamedTuple):
    """The face found by control 1, in pixels of its frame."""

    x: int
    y: int
    width: int
    height: int


class CaptureControls(Protocol):
    def single_face(self, frame: np.ndarray) -> FaceBox | None: ...

    def no_phone(self, frame: np.ndarray) -> bool: ...

    def landmarks(self, frame: np.ndarray) -> object | None: ...

    def gesture(self, readings: Sequence, expected: Sequence[str]) -> bool: ...

    def liveness(self, frames: Sequence[np.ndarray], faces: Sequence[FaceBox]) -> bool: ...


def check_capture(
    frames: Sequence[np.ndarray], *, gestures: Sequence[str], controls: CaptureControls
) -> str | None:
    """Nombre del primer control fallido, o `None`. Es interno: nunca llega al cliente (R14)."""
    if not frames:
        return "single_face"
    faces, readings = [], []

    def collect(control, found: list) -> bool:
        for frame in frames:
            result = control(frame)
            if result is None:
                return False
            found.append(result)
        return True

    steps = (
        ("single_face", lambda: collect(controls.single_face, faces)),
        ("no_phone", lambda: all(controls.no_phone(frame) for frame in frames)),
        ("no_occlusion", lambda: collect(controls.landmarks, readings)),
        ("gesture", lambda: controls.gesture(readings, gestures)),
        ("liveness", lambda: controls.liveness(frames, faces)),
    )
    return next((name for name, passes in steps if not passes()), None)


def is_match(distance: float, *, tau: float) -> bool:
    """Distancia coseno: menor es más parecido (ADR-0021). `NaN` nunca acepta."""
    return bool(distance <= tau)
