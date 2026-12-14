"""Controles de la captura en el servidor (R7): de lo más barato a lo más caro, al primer fallo.

Los fotogramas solo viven en memoria (R8). Los controles se inyectan: los adaptadores de
MediaPipe y Silent-Face llegan con los pesos (#88).
"""

from collections.abc import Sequence
from typing import Protocol

import numpy as np


class CaptureControls(Protocol):
    def gesture(self, frames: Sequence[np.ndarray], expected: Sequence[str]) -> bool: ...

    def liveness(self, frame: np.ndarray) -> bool: ...


def check_capture(
    frames: Sequence[np.ndarray], *, gestures: Sequence[str], controls: CaptureControls
) -> str | None:
    """Nombre del primer control fallido, o `None`. Es interno: nunca llega al cliente (R14)."""
    if not frames:
        return "gesture"
    steps = (
        ("gesture", lambda: controls.gesture(frames, gestures)),
        ("liveness", lambda: all(controls.liveness(frame) for frame in frames)),
    )
    return next((name for name, passes in steps if not passes()), None)


def is_match(distance: float, *, tau: float) -> bool:
    """Distancia coseno: menor es más parecido (ADR-0021). `NaN` nunca acepta."""
    return bool(distance <= tau)
