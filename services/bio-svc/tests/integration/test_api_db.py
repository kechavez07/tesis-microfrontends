"""The two endpoints over the real `reto_liveness` table."""

import hashlib
import os
import uuid
from functools import partial

from api_support import (
    CUTOFF,
    SIGNING_KEY,
    SUPPRESSION_KEY,
    Controls,
    FakeVault,
    bearer,
    capture_form,
    jpeg_parts,
    suppression_token,
)
from cryptography.hazmat.primitives import serialization
from fastapi.testclient import TestClient
from sqlalchemy import text
from support import make_env
from test_challenges import engine  # noqa: F401  (fixture: migrated database)


def test_r7_without_models_production_gives_no_decision(
    engine,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    """R7, fail closed: until #88 `build_app` issues challenges but never decides."""
    from app.main import build_app

    env = make_env(tmp_path)
    for name in ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD_FILE"):
        env[name] = os.environ[name]
    (tmp_path / "jwt_public_key_file").write_bytes(
        SIGNING_KEY.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    (tmp_path / "supresion_public_key_file").write_bytes(
        SUPPRESSION_KEY.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    client = TestClient(build_app())
    user, session = uuid.uuid4(), uuid.uuid4()

    challenge = client.post(
        "/retos",
        json={"usuario_ref": str(user), "sesion_ref": str(session), "proposito": "LOGIN"},
        headers=bearer(user),
    )
    response = client.post(
        "/verificaciones",
        data=capture_form(challenge.json(), user, session),
        files=jpeg_parts(),
        headers=bearer(user),
    )

    assert challenge.status_code == 201
    assert (response.status_code, response.json()) == (500, {"error": "error_interno"})

    # Revocation does not depend on any model (LOPDP).
    deleted = client.delete(
        f"/plantillas/{user}",
        params={"creadas_antes": "2026-12-13T00:00:00+00:00"},
        headers=bearer(user),
    )
    assert deleted.status_code == 204

    # The retry of `auth-svc`, with its own key, through the real wiring (TOK-018).
    retry = {"Authorization": f"Bearer {suppression_token(user)}"}
    statuses = [
        client.delete(
            f"/plantillas/{user}", params={"creadas_antes": CUTOFF}, headers=retry
        ).status_code
        for _ in range(2)
    ]
    assert statuses == [204, 401]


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
