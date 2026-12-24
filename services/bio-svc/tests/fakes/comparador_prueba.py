"""Test comparator of the `runtime-ci` stage, for the synthetic frames of Playwright.

It replaces only the capture controls and the embedding. Challenges, tokens, encryption and
storage are the production ones. It never reaches `runtime`, the only published image (R8).
"""

import hashlib

import numpy as np
from fastapi import FastAPI

from app import main

DIMENSION = 512  # The same as ArcFace.


class PassingControls:
    def single_face(self, frame):
        return True

    def no_phone(self, frame):
        return True

    def no_occlusion(self, frame):
        return True

    def gesture(self, frames, expected):
        return True

    def liveness(self, frame):
        return True


class SyntheticEmbedder:
    """Identical pixels give the same vector; any other frame gives a nearly orthogonal one."""

    version_modelo = "comparador-prueba-1"

    def embed(self, frame: np.ndarray) -> np.ndarray:
        seed = int.from_bytes(hashlib.sha256(frame.tobytes()).digest())
        return np.random.default_rng(seed).standard_normal(DIMENSION, dtype=np.float32)


def build_app() -> FastAPI:
    return main.build_app(controls=PassingControls(), embedder=SyntheticEmbedder())
