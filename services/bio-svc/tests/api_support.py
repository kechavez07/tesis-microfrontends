"""HTTP test helpers. Keys, tokens and frames are generated here; no real face exists (R8)."""

import time
import uuid
from datetime import UTC, datetime, timedelta

import cv2
import jwt
import numpy as np
from cryptography.hazmat.primitives.asymmetric import ec

SIGNING_KEY = ec.generate_private_key(ec.SECP256R1())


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


def noise_image(extension=".jpg", size=(64, 64)):
    pixels = np.random.default_rng(68).integers(0, 256, (*size, 3), dtype=np.uint8)
    encoded, buffer = cv2.imencode(extension, pixels)
    assert encoded
    return buffer.tobytes()


class Controls:
    def __init__(self, gesture=True, liveness=True):
        self.results = {"gesture": gesture, "liveness": liveness}
        self.seen = []

    def gesture(self, frames, expected):
        self.seen.extend(frames)
        return self.results["gesture"]

    def liveness(self, frame):
        return self.results["liveness"]


class Matcher:
    def __init__(self, distance=0.25):
        self.distance = distance
        self.calls = 0

    def __call__(self, usuario_ref, frames):
        self.calls += 1
        return self.distance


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


def capture_form(challenge, usuario_ref, sesion_ref):
    return {
        "usuario_ref": str(usuario_ref),
        "sesion_ref": str(sesion_ref),
        "challenge_id": str(challenge["challenge_id"]),
        "nonce": challenge["nonce"],
    }


def jpeg_parts(*images):
    return [("frames", ("f.jpg", image, "image/jpeg")) for image in images or (noise_image(),)]
