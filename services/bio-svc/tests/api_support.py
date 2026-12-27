"""HTTP test helpers. Keys, tokens and frames are generated here; no real face exists (R8)."""

import time
import uuid
from datetime import UTC, datetime, timedelta

import cv2
import jwt
import numpy as np
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

SIGNING_KEY = ec.generate_private_key(ec.SECP256R1())
SUPPRESSION_KEY = ec.generate_private_key(ec.SECP256R1())
CUTOFF = "2026-12-13T10:00:00+00:00"


def token(sub, *, key=SIGNING_KEY, algorithm="ES256", typ="at+jwt", **changes):
    now = int(time.time())
    claims = {
        "iss": "https://bff.internal",
        "sub": str(sub),
        "aud": "bio-svc",
        "roles": [],
        "iat": now,
        "exp": now + 300,
        "jti": str(uuid.uuid4()),
    } | changes
    return jwt.encode(claims, key, algorithm=algorithm, headers={"typ": typ, "kid": "k1"})


def bearer(sub, **changes):
    return {"Authorization": f"Bearer {token(sub, **changes)}"}


def suppression_token(
    sub, *, key=SUPPRESSION_KEY, algorithm="ES256", typ="supresion+jwt", drop=(), **changes
):
    """The token `auth-svc` signs to retry a pending deletion (ADR-0019)."""
    now = int(time.time())
    claims = {
        "iss": "auth-svc",
        "sub": str(sub),
        "aud": "bio-svc",
        "creadas_antes": CUTOFF,
        "iat": now,
        "exp": now + 60,
        "jti": str(uuid.uuid4()),
    } | changes
    for name in drop:
        del claims[name]
    return jwt.encode(claims, key, algorithm=algorithm, headers={"typ": typ})


def noise_image(extension=".jpg", size=(64, 64), seed=68):
    pixels = np.random.default_rng(seed).integers(0, 256, (*size, 3), dtype=np.uint8)
    encoded, buffer = cv2.imencode(extension, pixels)
    assert encoded
    return buffer.tobytes()


class Controls:
    def __init__(self, **results):
        self.results = results
        self.seen = []

    def single_face(self, frame):
        return "box" if self.results.get("single_face", True) else None

    def no_phone(self, frame):
        return self.results.get("no_phone", True)

    def landmarks(self, frame):
        self.seen.append(frame)
        return "reading" if self.results.get("no_occlusion", True) else None

    def gesture(self, readings, expected):
        return self.results.get("gesture", True)

    def liveness(self, frames, faces):
        return self.results.get("liveness", True)


class FakeVault:
    """Stands in for `app.templates.TemplateVault`, which is tested against the database."""

    def __init__(self, distance=0.25):
        self.result = distance
        self.calls = 0
        self.enrolled = []
        self.deleted = []
        self.used = set()

    def distance(self, usuario_ref, frames, *, correlation_id):
        self.calls += 1
        return self.result

    def enroll(self, usuario_ref, frames):
        self.enrolled.append(usuario_ref)

    def delete(self, usuario_ref, *, created_before, single_use=None):
        if single_use is not None:
            if single_use.jti in self.used:
                return False
            self.used.add(single_use.jti)
        self.deleted.append((usuario_ref, created_before))
        return True


class PixelEmbedder:
    """A deterministic stand-in for ArcFace: the same synthetic image gives the same vector."""

    def __init__(self, version_modelo="test-1"):
        self.version_modelo = version_modelo

    def embed(self, frame):
        return frame[:8, :8, 0].astype(np.float32).ravel() - 127.5


class MemoryChallenges:
    """Stands in for `app.challenges`; the real one is tested against the database."""

    def __init__(self):
        self.pending = {}
        self.consumed = []

    def issue(self, *, usuario_ref, sesion_ref, proposito):
        from app.challenges import Challenge

        challenge = Challenge(
            uuid.uuid4(),
            "n" * 43,
            ("blink", "smile"),
            datetime.now(UTC) + timedelta(seconds=60),
        )
        self.pending[challenge.challenge_id] = (challenge, usuario_ref, sesion_ref, proposito)
        return challenge

    def consume(self, *, challenge_id, nonce, usuario_ref, sesion_ref, proposito):
        stored = self.pending.get(challenge_id)
        if stored is None or (stored[0].nonce, *stored[1:]) != (
            nonce,
            usuario_ref,
            sesion_ref,
            proposito,
        ):
            return None
        del self.pending[challenge_id]
        self.consumed.append(challenge_id)
        return stored[0].gestures


class Service:
    """The real application over in-memory doubles."""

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
        self.app = create_app(ping=lambda: None, biometrics=biometrics)
        self.client = TestClient(self.app)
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


def capture_form(challenge, usuario_ref, sesion_ref):
    return {
        "usuario_ref": str(usuario_ref),
        "sesion_ref": str(sesion_ref),
        "challenge_id": str(challenge["challenge_id"]),
        "nonce": challenge["nonce"],
    }


def jpeg_parts(*images):
    return [("frames", ("f.jpg", image, "image/jpeg")) for image in images or (noise_image(),)]
