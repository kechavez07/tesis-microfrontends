"""The `runtime-ci` factory over the real challenges, cipher and `bio-db` (#344)."""

import os
import uuid

import cv2
import numpy as np
import pytest
from api_support import SIGNING_KEY, SUPPRESSION_KEY, bearer, capture_form, jpeg_parts
from cryptography.hazmat.primitives import serialization
from fastapi.testclient import TestClient
from support import make_env
from test_challenges import engine  # noqa: F401  (fixture: migrated database)

ENROLMENT = {"amr": ["pwd", "otp"]}


def flat_jpeg(blue, green, red) -> bytes:
    encoded, jpeg = cv2.imencode(".jpg", np.full((480, 640, 3), (blue, green, red), np.uint8))
    assert encoded
    return jpeg.tobytes()


@pytest.fixture
def environment(engine, tmp_path, monkeypatch):  # noqa: F811
    env = make_env(tmp_path)
    for name in ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD_FILE"):
        env[name] = os.environ[name]
    for name, key in (("jwt", SIGNING_KEY), ("supresion", SUPPRESSION_KEY)):
        (tmp_path / f"{name}_public_key_file").write_bytes(
            key.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            )
        )
    for name, value in env.items():
        monkeypatch.setenv(name, value)


class Person:
    def __init__(self, client):
        self.client = client
        self.user, self.session = uuid.uuid4(), uuid.uuid4()

    def challenge(self, proposito, **claims):
        return self.client.post(
            "/retos",
            json={
                "usuario_ref": str(self.user),
                "sesion_ref": str(self.session),
                "proposito": proposito,
            },
            headers=bearer(self.user, **claims),
        )

    def capture(self, path, challenge, jpeg, **claims):
        return self.client.post(
            path,
            data=capture_form(challenge, self.user, self.session),
            files=jpeg_parts(jpeg, jpeg, jpeg),
            headers=bearer(self.user, **claims),
        )


def test_bio_004_the_ci_factory_enrols_and_verifies_synthetic_frames(environment):
    """[BIO-004] [BIO-012] [BIO-019]"""
    from fakes.comparador_prueba import build_app

    person = Person(TestClient(build_app()))
    own, other = flat_jpeg(30, 120, 200), flat_jpeg(200, 40, 90)

    # The real checks stay: enrolment needs `pwd` and `otp`.
    assert person.challenge("ENROLAMIENTO").status_code == 403
    challenge = person.challenge("ENROLAMIENTO", **ENROLMENT)
    assert challenge.status_code == 201
    enrolled = person.capture("/enrolamientos", challenge.json(), own, **ENROLMENT)
    assert (enrolled.status_code, enrolled.json()) == (201, {"resultado": "ACTIVADA"})

    login = person.challenge("LOGIN").json()
    verified = person.capture("/verificaciones", login, own).json()
    assert verified["match"] is True and verified["puntaje"] == pytest.approx(0, abs=1e-6)
    # A nonce works once.
    assert person.capture("/verificaciones", login, own).status_code == 409

    rejected = person.capture("/verificaciones", person.challenge("LOGIN").json(), other).json()
    assert rejected["match"] is False and rejected["puntaje"] > 0.5


def test_r8_the_production_factory_ignores_bio_comparador(environment, monkeypatch):
    """The real models judge, whatever the environment says: a flat image has no face."""
    from app.main import build_app

    monkeypatch.setenv("BIO_COMPARADOR", "app.fakes.comparador_prueba")
    with TestClient(build_app()) as client:
        person = Person(client)
        challenge = person.challenge("ENROLAMIENTO", **ENROLMENT).json()
        response = person.capture("/enrolamientos", challenge, flat_jpeg(30, 120, 200), **ENROLMENT)

    assert (response.status_code, response.json()) == (
        422,
        {"resultado": "NO_SUPERADO", "motivo": "FALLO_CALIDAD"},
    )


@pytest.mark.parametrize(
    ("injected", "status", "body"),
    [
        # Passing controls and the real ArcFace: a flat image has no face to align.
        ("controls", 500, {"error": "error_interno"}),
        # The real controls and the fake embedder: control 1 rejects the flat image.
        ("embedder", 422, {"resultado": "NO_SUPERADO", "motivo": "FALLO_CALIDAD"}),
    ],
)
def test_r7_injecting_only_one_part_uses_the_real_model_for_the_other(
    environment, injected, status, body
):
    """[BIO-004] [BIO-030] Never accepted: the part that is not injected really judges."""
    from fakes.comparador_prueba import PassingControls, SyntheticEmbedder

    from app.main import build_app

    part = {"controls": PassingControls, "embedder": SyntheticEmbedder}[injected]()
    with TestClient(build_app(**{injected: part})) as client:
        person = Person(client)
        challenge = person.challenge("ENROLAMIENTO", **ENROLMENT).json()
        response = person.capture("/enrolamientos", challenge, flat_jpeg(30, 120, 200), **ENROLMENT)

    assert (response.status_code, response.json()) == (status, body)
