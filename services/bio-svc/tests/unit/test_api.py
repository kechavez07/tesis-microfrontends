"""`POST /retos` and `POST /verificaciones` (contracts/openapi/auth-bio.yaml)."""

import base64
import hmac
import json
import time
import tracemalloc
import uuid

import cv2
import numpy as np
import pytest
from api_support import (
    SIGNING_KEY,
    SUPPRESSION_KEY,
    Controls,
    FakeVault,
    MemoryChallenges,
    bearer,
    capture_form,
    jpeg_parts,
    noise_image,
    token,
)
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from support import record_file_writes


class Service:
    def __init__(self, *, controls=None, vault=None):
        from app.api import Biometrics
        from app.main import create_app

        self.challenges = MemoryChallenges()
        self.controls = controls or Controls()
        self.vault = vault or FakeVault()
        biometrics = Biometrics(
            public_keys=(SIGNING_KEY.public_key(),),
            suppression_keys=(SUPPRESSION_KEY.public_key(),),
            tau=0.5,
            issue=self.challenges.issue,
            consume=self.challenges.consume,
            controls=self.controls,
            vault=self.vault,
        )
        self.client = TestClient(create_app(ping=lambda: None, biometrics=biometrics))
        self.user, self.session = uuid.uuid4(), uuid.uuid4()

    def new_challenge(self):
        response = self.client.post("/retos", json=self.challenge_body(), headers=bearer(self.user))
        assert response.status_code == 201
        return response.json()

    def challenge_body(self):
        return {
            "usuario_ref": str(self.user),
            "sesion_ref": str(self.session),
            "proposito": "LOGIN",
        }

    def verify(self, challenge=None, *, files=None, headers=None, **form):
        challenge = challenge or self.new_challenge()
        return self.client.post(
            "/verificaciones",
            data=capture_form(challenge, self.user, self.session) | form,
            files=files or jpeg_parts(),
            headers=headers or bearer(self.user),
        )


def events(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_bio_001_a_challenge_has_exactly_the_contract_fields():
    """[BIO-001]"""
    challenge = Service().new_challenge()

    assert set(challenge) == {"challenge_id", "nonce", "instruccion", "expira_en"}
    assert challenge["instruccion"] == "Parpadear y luego sonreír"


@pytest.mark.parametrize(
    "change", [{"proposito": "OTRO"}, {"usuario_ref": "x"}, {"extra": 1}, {"sesion_ref": None}]
)
def test_bio_001_an_invalid_challenge_request_echoes_nothing(change):
    """[BIO-001] Generic 400: the input never comes back (R14)."""
    service = Service()

    response = service.client.post(
        "/retos", json=service.challenge_body() | change, headers=bearer(service.user)
    )

    assert (response.status_code, response.json()) == (400, {"error": "solicitud_invalida"})
    assert service.challenges.pending == {}


REJECTED_TOKENS = {
    "tok_003_other_audience": {"aud": "auth-svc"},
    "tok_003_two_audiences": {"aud": ["bio-svc", "auth-svc"]},
    "tok_004_alg_none": {"key": None, "algorithm": "none"},
    "tok_004_hs256": {"key": "k" * 64, "algorithm": "HS256"},
    "tok_005_expired": {"iat": int(time.time()) - 400, "exp": int(time.time()) - 100},
    "tok_002_too_long_lived": {"exp": int(time.time()) + 3600},
    "tok_003_other_issuer": {"iss": "https://evil.internal"},
    "tok_003_other_type": {"typ": "supresion+jwt"},
    "tok_006_unknown_key": {"key": ec.generate_private_key(ec.SECP256R1())},
}


@pytest.mark.parametrize("name", REJECTED_TOKENS)
def test_tok_003_to_006_an_invalid_token_is_401(name):
    """[TOK-002] [TOK-003] [TOK-004] [TOK-005] [TOK-006]"""
    service = Service()
    headers = {"Authorization": f"Bearer {token(service.user, **REJECTED_TOKENS[name])}"}

    response = service.client.post("/retos", json=service.challenge_body(), headers=headers)

    assert (response.status_code, response.json()) == (401, {"error": "no_autorizado"})
    assert service.challenges.pending == {}


def test_tok_004_hs256_signed_with_the_public_key_is_401():
    """[TOK-004] Algorithm confusion. Built by hand: PyJWT refuses a PEM as an HMAC secret."""
    service = Service()
    public_pem = SIGNING_KEY.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    header = {"alg": "HS256", "typ": "at+jwt", "kid": "k1"}
    signed = token(service.user).split(".")[1]
    unsigned = f"{_base64url(json.dumps(header).encode())}.{signed}"
    signature = _base64url(hmac.digest(public_pem, unsigned.encode(), "sha256"))

    response = service.client.post(
        "/retos",
        json=service.challenge_body(),
        headers={"Authorization": f"Bearer {unsigned}.{signature}"},
    )

    assert response.status_code == 401
    assert service.challenges.pending == {}


def _base64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@pytest.mark.parametrize("path", ["/retos", "/verificaciones"])
def test_tok_007_without_a_token_nothing_is_read(path):
    """[TOK-007] Identity headers are ignored."""
    service = Service()

    response = service.client.post(path, content=b"x", headers={"X-User-Id": str(service.user)})

    assert response.status_code == 401


@pytest.mark.parametrize("sub", ["bff", str(uuid.uuid4())])
def test_tok_009_the_subject_must_own_the_resource(sub):
    """[TOK-009] [TOK-016]"""
    service = Service()
    challenge = service.new_challenge()

    created = service.client.post("/retos", json=service.challenge_body(), headers=bearer(sub))
    verified = service.verify(challenge, headers=bearer(sub))

    assert (created.status_code, verified.status_code) == (401, 401)
    assert service.challenges.consumed == []


@pytest.mark.parametrize(("distance", "match"), [(0.25, True), (0.75, False)])
def test_bio_006_the_decision_has_only_four_fields(distance, match):
    """[BIO-006]"""
    response = Service(vault=FakeVault(distance)).verify()

    assert response.status_code == 200
    assert response.json() == {
        "pad_ok": True,
        "reto_ok": True,
        "match": match,
        "puntaje": distance,
    }


@pytest.mark.parametrize(
    ("failed", "reto_ok"),
    [
        ("single_face", False),
        ("no_phone", False),
        ("no_occlusion", False),
        ("gesture", False),
        ("liveness", True),
    ],
)
def test_bio_030_to_035_a_failed_control_is_a_200_decision(failed, reto_ok, capsys):
    """[BIO-030] [BIO-031] [BIO-032] [BIO-033] [BIO-035] [BIO-005] ArcFace does not run."""
    service = Service(controls=Controls(**{failed: False}))
    challenge = service.new_challenge()

    response = service.verify(challenge)

    assert response.status_code == 200
    assert response.json() == {
        "pad_ok": False,
        "reto_ok": reto_ok,
        "match": False,
        "puntaje": None,
    }
    assert service.vault.calls == 0
    assert len(service.challenges.consumed) == 1
    output = events(capsys)
    assert ("FALLO_PAD", failed) in [(e.get("resultado"), e.get("control")) for e in output]


@pytest.mark.parametrize("distance", [None, float("nan")])
def test_bio_004_without_a_usable_distance_there_is_no_match(distance):
    """[BIO-004] No template, or a broken comparison: fail closed."""
    response = Service(vault=FakeVault(distance)).verify()

    assert response.json() == {"pad_ok": True, "reto_ok": True, "match": False, "puntaje": None}


def test_bio_002_a_reused_nonce_is_409_and_logged(capsys):
    """[BIO-002]"""
    service = Service()
    challenge = service.new_challenge()

    first, second = service.verify(challenge), service.verify(challenge)

    assert first.status_code == 200
    assert (second.status_code, second.json()) == (409, {"error": "reto_invalido"})
    assert service.vault.calls == 1
    output = events(capsys)
    assert "NONCE_INVALIDO" in [event.get("resultado") for event in output]
    assert challenge["nonce"] not in json.dumps(output)


@pytest.mark.parametrize(
    "parts",
    [
        [("frames", ("f.jpg", noise_image(".png"), "image/jpeg"))],
        [("frames", ("f.jpg", b"\xff\xd8\xff-not-an-image", "image/jpeg"))],
        [("frames", ("f.png", noise_image(), "image/png"))],
        [("otro", ("f.jpg", noise_image(), "image/jpeg"))],
    ],
)
def test_bio_007_only_jpeg_frames_are_decoded(parts):
    """[BIO-007] Other formats may make the decoder write a temporary file."""
    service = Service()

    response = service.verify(files=parts)

    assert (response.status_code, response.json()) == (400, {"error": "solicitud_invalida"})
    assert service.challenges.consumed == []


@pytest.mark.parametrize("count", [0, 16])
def test_bio_005_the_number_of_frames_is_limited(count):
    """[BIO-005] 1 to 15 frames."""
    service = Service()
    parts = [("frames", ("f.jpg", noise_image(), "image/jpeg"))] * count

    response = service.verify(files=parts or [("nada", ("f", b"x", "text/plain"))])

    assert response.status_code == (413 if count else 400)


def test_bio_007_a_body_over_the_edge_limit_is_413():
    """[BIO-007] Same figure as `edge-proxy`."""
    service = Service()

    response = service.verify(files=jpeg_parts(b"\xff\xd8\xff" + bytes(8_000_000)))

    assert response.status_code == 413


def test_bio_007_a_large_upload_writes_no_file():
    """[BIO-007] Over 1 MB the default form parser would spool the frame to disk."""
    service = Service()
    large = noise_image(size=(1024, 1024))
    assert len(large) > 1_100_000
    challenge = service.new_challenge()

    with record_file_writes() as writes:
        response = service.verify(challenge, files=jpeg_parts(large))

    assert response.status_code == 200
    assert writes == []


def test_bio_007_a_frame_with_too_many_pixels_is_rejected():
    """[BIO-007] A tiny JPEG must not expand into gigabytes of memory."""
    huge = cv2.imencode(".jpg", np.zeros((4200, 4200, 3), dtype=np.uint8))[1].tobytes()
    assert len(huge) < 1_000_000

    response = Service().verify(files=jpeg_parts(huge))

    assert response.status_code == 400


def flat_frames(width, height, count=15):
    """Black frames: tiny as JPEG, `width * height * 3` bytes each once decoded."""
    image = cv2.imencode(".jpg", np.zeros((height, width, 3), dtype=np.uint8))[1].tobytes()
    return jpeg_parts(*[image] * count)


def test_bio_007_frames_over_two_megapixels_are_rejected():
    """[BIO-007] Just over the limit, in every one of the 15 allowed frames."""
    service = Service()

    response = service.verify(files=flat_frames(1600, 1300))

    assert response.status_code == 400
    assert service.challenges.consumed == []


def test_bio_007_the_largest_accepted_capture_has_bounded_memory():
    """[BIO-007] 15 frames of exactly 2 MP are about 90 MB decoded."""
    service = Service()
    challenge = service.new_challenge()
    parts = flat_frames(1600, 1250)

    tracemalloc.start()
    try:
        response = service.verify(challenge, files=parts)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert response.status_code == 200
    # The lower bound proves that the decoded frames are being measured.
    assert 90_000_000 <= peak < 120_000_000


def test_r8_decoded_frames_are_wiped_after_the_request():
    service = Service()

    assert service.verify().status_code == 200
    assert service.controls.seen
    assert all(not frame.any() for frame in service.controls.seen)
