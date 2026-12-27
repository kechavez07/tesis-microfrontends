"""The template vault over the real `plantilla_biometrica` table. No real face exists (R8)."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import cv2
import numpy as np
import pytest
from api_support import PixelEmbedder, noise_image
from sqlalchemy import text
from test_challenges import engine  # noqa: F401  (fixture: migrated database)

from app.crypto import TemplateCipher, TemplateDecryptionError

KEY = os.urandom(32)


def frames(seed=68):
    pixels = np.frombuffer(noise_image(seed=seed), np.uint8)
    return [cv2.imdecode(pixels, cv2.IMREAD_COLOR)]


def make_vault(database, version="test-1"):
    from app.templates import TemplateVault

    return TemplateVault(database, TemplateCipher(KEY, key_id="k1"), PixelEmbedder(version))


def distance(vault, user, seed=68):
    return vault.distance(user, frames(seed), correlation_id=uuid.uuid4())


def rows(database, user):
    query = text("SELECT * FROM plantilla_biometrica WHERE usuario_ref = :u ORDER BY creada_en")
    with database.connect() as connection:
        return connection.execute(query, {"u": user}).mappings().all()


def test_bio_004_the_enrolled_face_is_near_and_another_is_far(engine):  # noqa: F811
    """[BIO-004] Cosine distance (ADR-0021)."""
    vault, user = make_vault(engine), uuid.uuid4()
    vault.enroll(user, frames())

    assert distance(vault, user) == pytest.approx(0, abs=1e-6)
    assert distance(vault, user, seed=7) > 0.5


def test_bio_004_without_a_template_there_is_no_distance(engine):  # noqa: F811
    """[BIO-004]"""
    assert distance(make_vault(engine), uuid.uuid4()) is None


def test_bio_006_only_the_encrypted_embedding_is_stored(engine):  # noqa: F811
    """[BIO-006] R8."""
    user = uuid.uuid4()
    make_vault(engine).enroll(user, frames())
    (row,) = rows(engine, user)
    clear = PixelEmbedder().embed(frames()[0]).tobytes()

    assert clear not in bytes(row["embedding_cifrado"])
    assert len(row["iv"]) == 12
    assert (row["estado"], row["dimension"], row["version_modelo"]) == ("ACTIVA", 64, "test-1")


def test_bio_004_a_template_of_the_previous_input_is_never_compared(engine):  # noqa: F811
    """[BIO-004] [BIO-017] The box-and-eyes crop of the same weights: enrol again, never a match."""
    from app.arcface import ArcFaceEmbedder

    seen = []

    def infer(batch):
        seen.append(1)
        return np.ones((1, 512), np.float32)

    points = [(20.0, 25.0), (44.0, 25.0), (32.0, 40.0), (32.0, 50.0)]
    current = ArcFaceEmbedder(infer, lambda frame: points)
    previous = ArcFaceEmbedder(infer, lambda frame: points)
    previous.version_modelo = "arcface-deepface-0.0.99"
    from app.templates import TemplateVault

    cipher, user = TemplateCipher(KEY, key_id="k1"), uuid.uuid4()
    TemplateVault(engine, cipher, previous).enroll(user, frames())
    vault = TemplateVault(engine, cipher, current)
    seen.clear()

    assert distance(vault, user) is None
    assert seen == []

    vault.enroll(user, frames())
    assert distance(vault, user) == pytest.approx(0, abs=1e-6)


def test_r8_the_arrays_of_the_model_are_wiped(engine):  # noqa: F811
    """R8: no clear embedding survives the request, not even the one the model returned."""
    from app.templates import TemplateVault

    returned = []

    class KeepingEmbedder(PixelEmbedder):
        def embed(self, frame):
            returned.append(super().embed(frame))
            return returned[-1]

    vault = TemplateVault(engine, TemplateCipher(KEY, key_id="k1"), KeepingEmbedder())
    user = uuid.uuid4()
    vault.enroll(user, frames())
    distance(vault, user)

    assert len(returned) == 2
    assert not any(embedding.any() for embedding in returned)


def test_bio_015_enrolling_again_revokes_the_previous_template(engine):  # noqa: F811
    """[BIO-015]"""
    vault, user = make_vault(engine), uuid.uuid4()
    vault.enroll(user, frames())
    vault.enroll(user, frames(seed=7))
    old, new = rows(engine, user)

    assert (old["estado"], new["estado"]) == ("REVOCADA", "ACTIVA")
    assert old["revocada_en"] is not None
    assert distance(vault, user, seed=7) == pytest.approx(0, abs=1e-6)


def test_bio_015_concurrent_enrolments_leave_one_active_template(engine):  # noqa: F811
    """[BIO-015] No request fails and only one template stays ACTIVE."""
    vault, user = make_vault(engine), uuid.uuid4()

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: vault.enroll(user, frames()), range(8)))

    assert [row["estado"] for row in rows(engine, user)].count("ACTIVA") == 1
    assert len(rows(engine, user)) == 8


def test_bio_016_a_template_moved_to_another_user_does_not_decrypt(engine):  # noqa: F811
    """[BIO-016]"""
    vault, owner, other = make_vault(engine), uuid.uuid4(), uuid.uuid4()
    vault.enroll(owner, frames())
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE plantilla_biometrica SET usuario_ref = :b WHERE usuario_ref = :a"),
            {"a": owner, "b": other},
        )

    with pytest.raises(TemplateDecryptionError):
        distance(vault, other)


def test_bio_017_another_model_version_is_not_compared(engine, capsys):  # noqa: F811
    """[BIO-017]"""
    user = uuid.uuid4()
    make_vault(engine).enroll(user, frames())

    assert distance(make_vault(engine, "test-2"), user) is None
    assert "VERSION_MODELO_DISTINTA" in capsys.readouterr().out


def test_bio_029_a_late_delete_keeps_the_newer_template(engine):  # noqa: F811
    """[BIO-025] [BIO-029] Older templates go, in any state; newer ones stay."""
    vault, user, neighbour = make_vault(engine), uuid.uuid4(), uuid.uuid4()
    vault.enroll(neighbour, frames())
    vault.enroll(user, frames())
    vault.enroll(user, frames())
    cutoff = rows(engine, user)[-1]["creada_en"] + timedelta(microseconds=1)
    vault.enroll(user, frames(seed=7))

    vault.delete(user, created_before=cutoff)
    vault.delete(user, created_before=cutoff)

    assert [row["estado"] for row in rows(engine, user)] == ["ACTIVA"]
    assert len(rows(engine, neighbour)) == 1
