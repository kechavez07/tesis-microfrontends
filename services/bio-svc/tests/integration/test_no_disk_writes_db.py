"""BIO-007 over the real challenge and template tables, with the real `TemplateVault`.

Only the capture controls and ArcFace are doubles (#88). Frames are synthetic noise (R8).
"""

import os
import uuid
from functools import partial

from api_support import (
    SIGNING_KEY,
    SUPPRESSION_KEY,
    Controls,
    PixelEmbedder,
    bearer,
    capture_form,
    jpeg_parts,
    noise_image,
)
from fastapi.testclient import TestClient
from support import record_file_writes
from test_challenges import engine  # noqa: F401  (fixture: migrated database)


def test_bio_007_enrolment_and_verification_write_no_file_end_to_end(engine):  # noqa: F811
    """[BIO-007] [BIO-004] Encrypting, storing and comparing a template stays in memory."""
    from app.api import Biometrics
    from app.challenges import consume_challenge, issue_challenge
    from app.crypto import TemplateCipher
    from app.main import create_app
    from app.templates import TemplateVault

    biometrics = Biometrics(
        public_keys=(SIGNING_KEY.public_key(),),
        suppression_keys=(SUPPRESSION_KEY.public_key(),),
        tau=0.5,
        issue=partial(issue_challenge, engine),
        consume=partial(consume_challenge, engine),
        controls=Controls(),
        vault=TemplateVault(engine, TemplateCipher(os.urandom(32), key_id="k1"), PixelEmbedder()),
    )
    client = TestClient(create_app(ping=lambda: None, biometrics=biometrics))
    user, session = uuid.uuid4(), uuid.uuid4()
    headers = bearer(user, amr=["pwd", "otp"])
    # Over 1 MB, the size from which the default form parser spools to disk.
    frame = noise_image(size=(1024, 1024))
    assert len(frame) > 1_100_000

    def send(path, purpose):
        challenge = client.post(
            "/retos",
            json={"usuario_ref": str(user), "sesion_ref": str(session), "proposito": purpose},
            headers=headers,
        ).json()
        return client.post(
            path,
            data=capture_form(challenge, user, session),
            files=jpeg_parts(frame),
            headers=headers,
        )

    with record_file_writes() as writes:
        enrolled = send("/enrolamientos", "ENROLAMIENTO")
        verified = send("/verificaciones", "LOGIN")

    assert enrolled.status_code == 201
    assert verified.json()["match"] is True
    assert writes == []
