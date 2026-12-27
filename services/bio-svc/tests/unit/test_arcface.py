"""[BIO-004] Control 6, ArcFace (ADR-0017). Only synthetic frames, never a face (R8).

The model input mirrors DeepFace 0.0.99: BGR in [0, 1], the face letterboxed into 112x112.
"""

from pathlib import Path

import cv2
import numpy as np
import pytest

from app.pipeline import FaceBox

MODELS = Path(__file__).parents[2] / "models"


class FakeModel:
    def __init__(self, output=None):
        self.output = np.arange(512, dtype=np.float32) if output is None else output
        self.inputs, self.buffers = [], []

    def __call__(self, batch):
        self.buffers.append(batch)
        self.inputs.append(np.array(batch))
        return self.output[None].copy()


def _embedder(model, located):
    from app.arcface import ArcFaceEmbedder

    return ArcFaceEmbedder(model, lambda frame: located)


def test_bio_004_the_model_gets_the_face_letterboxed_in_bgr_between_0_and_1():
    frame = np.zeros((100, 100, 3), np.uint8)
    frame[30:50, 20:60] = (51, 102, 255)
    model = FakeModel()

    _embedder(model, (FaceBox(20, 30, 40, 20), (30.0, 40.0), (50.0, 40.0))).embed(frame)

    batch = model.inputs[0]
    assert batch.shape == (1, 112, 112, 3) and batch.dtype == np.float32
    assert not batch[0, :28].any() and not batch[0, 84:].any()
    assert batch[0, 56, 56] == pytest.approx([0.2, 0.4, 1.0])


def test_bio_004_the_face_is_levelled_with_the_eyes():
    frame = np.zeros((200, 200, 3), np.uint8)
    right_eye, left_eye = (80, 90), (120, 110)  # The subject's right eye is on the image's left.
    cv2.circle(frame, right_eye, 4, (0, 0, 255), -1)
    cv2.circle(frame, left_eye, 4, (255, 0, 0), -1)
    model = FakeModel()

    _embedder(model, (FaceBox(50, 50, 100, 100), right_eye, left_eye)).embed(frame)

    face = model.inputs[0][0]
    (red_row, red_column), (blue_row, blue_column) = (
        np.argwhere(face[..., channel] > 0.5).mean(axis=0) for channel in (2, 0)
    )
    assert red_row == pytest.approx(blue_row, abs=1.5)
    assert red_column < blue_column


def test_r8_the_model_input_and_the_frame_are_handled_in_memory_and_wiped():
    model = FakeModel()
    frame = np.full((100, 100, 3), 200, np.uint8)

    embedding = _embedder(model, (FaceBox(10, 10, 50, 50), (20.0, 30.0), (40.0, 30.0))).embed(frame)

    assert not model.buffers[0].any()
    assert (frame == 200).all()  # The caller owns the frame.
    assert embedding.dtype == np.float32 and np.array_equal(embedding, np.arange(512))


def test_r8_the_face_crop_is_wiped_even_if_preparing_the_input_fails(monkeypatch):
    from app import arcface

    crops = []

    def failing(face):
        crops.append(face)
        raise MemoryError

    monkeypatch.setattr(arcface, "_letterbox", failing)
    located = (FaceBox(10, 10, 50, 50), (20.0, 30.0), (40.0, 30.0))

    with pytest.raises(MemoryError):
        _embedder(FakeModel(), located).embed(np.full((100, 100, 3), 200, np.uint8))

    assert len(crops) == 1 and not crops[0].any()


def test_r7_a_frame_without_one_face_gives_no_embedding():
    from app.templates import NoFaceError

    model = FakeModel()

    with pytest.raises(NoFaceError):
        _embedder(model, None).embed(np.zeros((8, 8, 3), np.uint8))

    assert model.inputs == []


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_r7_a_non_finite_embedding_is_never_returned(value):
    """[BIO-004] Enrolment would otherwise store it."""
    from app.templates import EmbeddingError

    output = np.ones(512, dtype=np.float32)
    output[7] = value
    located = (FaceBox(1, 1, 6, 6), (2.0, 3.0), (5.0, 3.0))

    with pytest.raises(EmbeddingError):
        _embedder(FakeModel(output), located).embed(np.zeros((8, 8, 3), np.uint8))


def test_bio_004_the_pinned_arcface_gives_512_finite_values():
    from app.arcface import ArcFaceEmbedder, load_embedder

    located = (FaceBox(100, 100, 200, 200), (150.0, 170.0), (250.0, 170.0))
    real = load_embedder(MODELS, lambda frame: located)
    noise = np.random.default_rng(68).integers(0, 256, (480, 640, 3), np.uint8)

    first, second = real.embed(noise), real.embed(noise)

    assert isinstance(real, ArcFaceEmbedder)
    assert real.version_modelo == "arcface-deepface-0.0.99"
    assert first.shape == (512,) and first.dtype == np.float32 and np.isfinite(first).all()
    assert first is not second and np.allclose(first, second)


def test_r15_missing_arcface_weights_stop_the_load_without_downloading(tmp_path, monkeypatch):
    from deepface.commons import weight_utils

    from app.arcface import load_embedder

    downloads = []
    monkeypatch.setattr(
        weight_utils, "download_weights_if_necessary", lambda **kwargs: downloads.append(kwargs)
    )

    with pytest.raises(FileNotFoundError):
        load_embedder(tmp_path, lambda frame: None)

    assert downloads == []
