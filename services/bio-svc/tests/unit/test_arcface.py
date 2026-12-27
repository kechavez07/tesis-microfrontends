"""[BIO-004] Control 6, ArcFace (ADR-0017). Only synthetic frames, never a face (R8).

The model input is the face warped by a similarity transform (turn, scale, shift) that takes the
eyes, nose and mouth to their reference positions in 112x112, in RGB, as (x - 127.5) / 128.
"""

from pathlib import Path

import cv2
import numpy as np
import pytest

MODELS = Path(__file__).parents[2] / "models"
# Subject's right eye (on the image's left), left eye, nose tip, mouth centre.
REFERENCE = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [56.14, 92.285]])


class FakeModel:
    def __init__(self, output=None, error=None):
        self.output = np.arange(512, dtype=np.float32) if output is None else output
        self.error = error
        self.inputs, self.buffers = [], []

    def __call__(self, batch):
        self.buffers.append(batch)
        self.inputs.append(np.array(batch))
        if self.error:
            raise self.error
        return self.output[None].copy()


def _embedder(model, points):
    from app.arcface import ArcFaceEmbedder

    return ArcFaceEmbedder(model, lambda frame: points)


def _placed(degrees=0.0, scale=1.0, shift=(0.0, 0.0), points=REFERENCE):
    """The reference points turned, scaled and shifted, as a face would appear in a frame."""
    angle = np.radians(degrees)
    turn = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    return points @ turn.T * scale + shift


def _model_input(frame, points):
    model = FakeModel()
    _embedder(model, [tuple(point) for point in points]).embed(frame)
    return model.inputs[0]


@pytest.mark.parametrize(("degrees", "scale"), [(0, 1), (25, 2.5), (-40, 0.8), (90, 1.7)])
def test_bio_004_the_points_land_on_their_reference_positions(degrees, scale):
    frame = np.zeros((480, 640, 3), np.uint8)
    points = _placed(degrees, scale, (320, 240) - _placed(degrees, scale).mean(axis=0))
    colours = [(0, 0, 255), (0, 255, 0), (255, 0, 0), (255, 255, 255)]
    for point, colour in zip(points, colours, strict=True):
        cv2.circle(frame, np.rint(point).astype(int), max(int(3 * scale), 3), colour, -1)

    batch = _model_input(frame, points)[0]

    lit = batch > 0
    masks = [
        lit[..., 0] & ~lit[..., 1] & ~lit[..., 2],  # The red dot, first channel of RGB.
        lit[..., 1] & ~lit[..., 0] & ~lit[..., 2],
        lit[..., 2] & ~lit[..., 0] & ~lit[..., 1],
        lit.all(axis=2),
    ]
    for mask, expected in zip(masks, REFERENCE, strict=True):
        assert np.argwhere(mask).mean(axis=0)[::-1] == pytest.approx(expected, abs=1.0)


def test_bio_004_the_input_is_rgb_scaled_around_zero():
    frame = np.zeros((200, 200, 3), np.uint8)
    frame[:] = (0, 127, 255)  # OpenCV order: blue, green, red.

    batch = _model_input(frame, _placed(shift=(40, 40)))

    assert batch.shape == (1, 112, 112, 3) and batch.dtype == np.float32
    assert batch[0, 56, 56] == pytest.approx([127.5 / 128, -0.5 / 128, -127.5 / 128])


def test_bio_004_what_falls_outside_the_frame_is_black():
    batch = _model_input(np.full((20, 20, 3), 255, np.uint8), _placed(shift=(-46, -56)))

    assert batch[0, 0, 0] == pytest.approx([-127.5 / 128] * 3)


def _pattern(size=600):
    """A smooth synthetic texture: interpolating it twice changes little."""
    coarse = np.random.default_rng(68).integers(0, 256, (12, 12, 3), np.uint8)
    return cv2.resize(coarse, (size, size), interpolation=cv2.INTER_CUBIC)


@pytest.mark.parametrize(("degrees", "scale"), [(20, 1.0), (0, 1.6), (-35, 1.3)])
def test_bio_004_turning_or_scaling_the_face_does_not_change_the_input(degrees, scale):
    frame, points = _pattern(), _placed(scale=2, shift=(188, 156))
    matrix = cv2.getRotationMatrix2D((300, 300), degrees, scale)
    moved = cv2.warpAffine(frame, matrix, (600, 600), flags=cv2.INTER_CUBIC)
    moved_points = points @ matrix[:, :2].T + matrix[:, 2]

    difference = np.abs(_model_input(moved, moved_points) - _model_input(frame, points))

    assert difference.mean() < 2 / 128


def test_bio_004_the_face_is_never_stretched_or_sheared():
    """Points of another shape move the transform, but it stays a turn and a single scale."""
    from app.arcface import _similarity

    points = REFERENCE * (2.0, 1.0) + (30, 40)

    (a, b, _), (c, d, _) = _similarity([tuple(point) for point in points])

    assert (a, b) == pytest.approx((d, -c))


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_bio_004_the_transform_is_the_least_squares_one_that_was_measured(seed):
    from app.arcface import _similarity

    jitter = np.random.default_rng(seed).normal(0, 4, (4, 2))
    points = _placed(12, 3, (150, 90)) + jitter
    measured, _ = cv2.estimateAffinePartial2D(
        np.float32(points), np.float32(REFERENCE), method=cv2.RANSAC, ransacReprojThreshold=1000
    )

    assert _similarity([tuple(point) for point in points]) == pytest.approx(measured, abs=1e-3)


@pytest.mark.parametrize(
    "points",
    [
        None,
        [],
        [tuple(point) for point in REFERENCE[:3]],
        [(float("nan"), 1.0), *map(tuple, REFERENCE[1:])],
        [*map(tuple, REFERENCE[:3]), (float("inf"), 1.0)],
        [(50.0, 50.0)] * 4,
    ],
    ids=["no_face", "empty", "missing_point", "nan", "inf", "coincident"],
)
def test_r7_without_four_usable_points_nothing_reaches_the_model(points):
    from app.templates import NoFaceError

    model = FakeModel()

    with pytest.raises(NoFaceError):
        _embedder(model, points).embed(np.zeros((112, 112, 3), np.uint8))

    assert model.inputs == []


def test_r8_the_model_input_and_output_are_wiped_and_the_frame_is_left_alone():
    model = FakeModel()
    frame = np.full((200, 200, 3), 200, np.uint8)

    embedding = _embedder(model, list(map(tuple, _placed(shift=(40, 40))))).embed(frame)

    assert not model.buffers[0].any()
    assert (frame == 200).all()  # The caller owns the frame.
    assert embedding.dtype == np.float32 and np.array_equal(embedding, np.arange(512))


def test_r8_the_model_input_is_wiped_even_if_the_model_fails():
    model = FakeModel(error=RuntimeError("model"))

    with pytest.raises(RuntimeError):
        _model_call = _embedder(model, list(map(tuple, _placed(shift=(40, 40)))))
        _model_call.embed(np.full((200, 200, 3), 200, np.uint8))

    assert not model.buffers[0].any()


def test_r8_the_warped_face_is_wiped_even_if_preparing_the_input_fails(monkeypatch):
    from app import arcface

    warped = []

    def failing(face):
        warped.append(face)
        raise MemoryError

    monkeypatch.setattr(arcface, "_normalise", failing)

    with pytest.raises(MemoryError):
        _model_input(np.full((200, 200, 3), 200, np.uint8), _placed(shift=(40, 40)))

    assert len(warped) == 1 and not warped[0].any()


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_r7_a_non_finite_embedding_is_never_returned(value):
    """[BIO-004] Enrolment would otherwise store it."""
    from app.templates import EmbeddingError

    output = np.ones(512, dtype=np.float32)
    output[7] = value
    points = list(map(tuple, _placed(shift=(40, 40))))

    with pytest.raises(EmbeddingError):
        _embedder(FakeModel(output), points).embed(np.zeros((200, 200, 3), np.uint8))


def test_bio_004_the_pinned_arcface_gives_512_finite_values():
    from app.arcface import ArcFaceEmbedder, load_embedder

    points = list(map(tuple, _placed(scale=2, shift=(200, 100))))
    real = load_embedder(MODELS, lambda frame: points)
    noise = np.random.default_rng(68).integers(0, 256, (480, 640, 3), np.uint8)

    first, second = real.embed(noise), real.embed(noise)

    assert isinstance(real, ArcFaceEmbedder)
    assert real.version_modelo == "arcface-deepface-0.0.99-plantilla-rgb"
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
