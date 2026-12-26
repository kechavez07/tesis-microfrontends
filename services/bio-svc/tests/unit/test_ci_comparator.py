"""The test comparator of the `runtime-ci` stage (#344). Only flat synthetic frames (R8)."""

import hashlib
import re
from pathlib import Path

import cv2
import numpy as np
import pytest

SERVICE = Path(__file__).parents[2]
# The accounts that `tests/acceptance/support/session.ts` paints: one flat colour each.
ACCOUNTS = [
    f"{name}@universidad.test"
    for name in ("admin", "docente.primero", "estudiante.primero.a", "estudiante.primero.b")
]


def flat_frame(account: str) -> np.ndarray:
    """What the service decodes from the JPEG that `session.ts` sends for `account`."""
    digest = hashlib.sha256(account.encode()).digest()
    pixels = np.full((480, 640, 3), list(digest[2::-1]), dtype=np.uint8)
    encoded, jpeg = cv2.imencode(".jpg", pixels)
    assert encoded
    return cv2.imdecode(jpeg, cv2.IMREAD_COLOR)


def test_bio_004_identical_frames_match_and_different_ones_do_not():
    """[BIO-004] τ = 0.5, the value the CI stack sets."""
    from fakes.comparador_prueba import SyntheticEmbedder

    from app.templates import cosine_distance

    embedder = SyntheticEmbedder()
    first = [embedder.embed(flat_frame(account)) for account in ACCOUNTS]
    again = [embedder.embed(flat_frame(account)) for account in ACCOUNTS]

    for i, embedding in enumerate(first):
        assert embedding.size == 512
        for j, other in enumerate(again):
            distance = cosine_distance(embedding, other)
            assert distance == pytest.approx(0, abs=1e-6) if i == j else distance > 0.5


def test_bio_004_every_embedding_is_a_fresh_array():
    """[BIO-004] The vault overwrites what it receives: the next call must not see zeros."""
    from fakes.comparador_prueba import SyntheticEmbedder

    embedder = SyntheticEmbedder()
    frame = flat_frame(ACCOUNTS[0])
    first = embedder.embed(frame)
    first.fill(0)

    assert np.any(embedder.embed(frame))


def test_r8_runtime_ci_starts_its_own_factory_and_production_has_no_test_mode():
    dockerfile = (SERVICE / "Dockerfile").read_text(encoding="utf-8")
    stage = dockerfile.split("FROM runtime AS runtime-ci", 1)[1]
    command = re.search(r"^CMD (.+)$", stage, re.M)

    assert command, "runtime-ci must override the runtime command"
    assert "app.fakes.comparador_prueba:build_app" in command[1]
    for flag in ("--factory", "--no-access-log", "--no-server-header"):
        assert flag in command[1]
    assert "BIO_COMPARADOR" not in dockerfile
    for source in (SERVICE / "app").rglob("*.py"):
        text = source.read_text(encoding="utf-8")
        assert "BIO_COMPARADOR" not in text and "fakes" not in text, source.name
