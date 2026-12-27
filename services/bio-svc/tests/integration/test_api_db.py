"""The two endpoints over the real `reto_liveness` table."""

import hashlib
import uuid
from functools import partial

from api_support import (
    SIGNING_KEY,
    SUPPRESSION_KEY,
    Controls,
    FakeVault,
    bearer,
    capture_form,
    jpeg_parts,
)
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_challenges import engine  # noqa: F401  (fixture: migrated database)


def client_over_real_challenges(engine):  # noqa: F811
    """The application with challenges in the database and doubles for everything else."""
    from app.api import Biometrics
    from app.challenges import consume_challenge, issue_challenge
    from app.main import create_app

    biometrics = Biometrics(
        public_keys=(SIGNING_KEY.public_key(),),
        suppression_keys=(SUPPRESSION_KEY.public_key(),),
        tau=0.5,
        issue=partial(issue_challenge, engine),
        consume=partial(consume_challenge, engine),
        controls=Controls(),
        vault=FakeVault(),
    )
    return TestClient(create_app(ping=lambda: None, biometrics=biometrics))


def test_bio_002_a_challenge_works_once_end_to_end(engine):  # noqa: F811
    """[BIO-001] [BIO-002]"""
    client = client_over_real_challenges(engine)
    user, session = uuid.uuid4(), uuid.uuid4()
    challenge = client.post(
        "/retos",
        json={"usuario_ref": str(user), "sesion_ref": str(session), "proposito": "LOGIN"},
        headers=bearer(user),
    ).json()

    def verify():
        return client.post(
            "/verificaciones",
            data=capture_form(challenge, user, session),
            files=jpeg_parts(),
            headers=bearer(user),
        )

    assert verify().json()["match"] is True
    assert verify().status_code == 409
    query = text("SELECT consumido_en FROM reto_liveness WHERE id = :id")
    with engine.connect() as connection:
        assert connection.execute(query, {"id": challenge["challenge_id"]}).scalar_one()


def test_bio_019_the_enrolment_challenge_row_is_bound_to_its_owner(engine):  # noqa: F811
    """[BIO-019] Purpose, user, session and nonce hash are stored; the clear nonce is not."""
    client = client_over_real_challenges(engine)
    user, session = uuid.uuid4(), uuid.uuid4()

    response = client.post(
        "/retos",
        json={"usuario_ref": str(user), "sesion_ref": str(session), "proposito": "ENROLAMIENTO"},
        headers=bearer(user, amr=["pwd", "otp"]),
    )

    assert response.status_code == 201
    challenge = response.json()
    query = text("SELECT * FROM reto_liveness WHERE id = :id")
    with engine.connect() as connection:
        row = connection.execute(query, {"id": challenge["challenge_id"]}).mappings().one()
    nonce = challenge["nonce"]
    assert not [column for column, value in row.items() if nonce in str(value)]
    assert row["nonce_hash"] == hashlib.sha256(nonce.encode()).hexdigest()
    assert row["proposito"] == "ENROLAMIENTO"
    assert row["usuario_ref"] == user
    assert row["sesion_ref"] == session
