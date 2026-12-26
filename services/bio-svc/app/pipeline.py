"""Controles de la captura en el servidor (R7): de lo más barato a lo más caro, al primer fallo.

Los fotogramas solo viven en memoria (R8). Los controles se inyectan: los adaptadores de
MediaPipe y Silent-Face son de #68; sus pesos ya van en la imagen.
"""

from collections.abc import Sequence
from typing import Protocol

import numpy as np


class CaptureControls(Protocol):
    def single_face(self, frame: np.ndarray) -> bool: ...

    def no_phone(self, frame: np.ndarray) -> bool: ...

    def no_occlusion(self, frame: np.ndarray) -> bool: ...

    def gesture(self, frames: Sequence[np.ndarray], expected: Sequence[str]) -> bool: ...

    def liveness(self, frame: np.ndarray) -> bool: ...


def check_capture(
    frames: Sequence[np.ndarray], *, gestures: Sequence[str], controls: CaptureControls
) -> str | None:
    """Nombre del primer control fallido, o `None`. Es interno: nunca llega al cliente (R14)."""
    if not frames:
        return "single_face"

    def every_frame(control):
        return all(control(frame) for frame in frames)

    steps = (
        ("single_face", lambda: every_frame(controls.single_face)),
        ("no_phone", lambda: every_frame(controls.no_phone)),
        ("no_occlusion", lambda: every_frame(controls.no_occlusion)),
        ("gesture", lambda: controls.gesture(frames, gestures)),
        ("liveness", lambda: every_frame(controls.liveness)),
    )
    return next((name for name, passes in steps if not passes()), None)


def is_match(distance: float, *, tau: float) -> bool:
    """Distancia coseno: menor es más parecido (ADR-0021). `NaN` nunca acepta."""
    return bool(distance <= tau)
