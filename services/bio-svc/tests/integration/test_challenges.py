"""Liveness challenges against the real database: single-use nonce, stored only as a hash."""

import hashlib
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.config import load_database_settings

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def engine():
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(config, "head")
    engine = create_engine(load_database_settings(os.environ).database_url, hide_parameters=True)
    yield engine
    engine.dispose()


def owner():
    return {"usuario_ref": uuid.uuid4(), "sesion_ref": uuid.uuid4(), "proposito": "LOGIN"}


def issue(engine, who):
    from app.challenges import issue_challenge

    return issue_challenge(engine, **who)


def consume(engine, challenge, who, nonce=None):
    from app.challenges import consume_challenge

    return consume_challenge(
        engine, challenge_id=challenge.challenge_id, nonce=nonce or challenge.nonce, **who
    )


def stored(engine, challenge):
    query = text("SELECT * FROM reto_liveness WHERE id = :id")
    with engine.connect() as connection:
        return connection.execute(query, {"id": challenge.challenge_id}).mappings().one()


def test_bio_001_only_the_nonce_hash_is_stored(engine):
    """[BIO-001] 60 s at most, and the clear nonce is in no column."""
    challenge = issue(engine, owner())
    row = stored(engine, challenge)

    assert 32 <= len(challenge.nonce) <= 128
    assert 0 < (row["expira_en"] - row["emitido_en"]).total_seconds() <= 60
    assert challenge.expira_en == row["expira_en"]
    assert row["nonce_hash"] == hashlib.sha256(challenge.nonce.encode()).hexdigest()
    assert challenge.nonce not in [str(value) for value in row.values()]


def test_r7_the_server_picks_two_different_gestures_at_random(engine):
    """R7. The chosen pair is the one the consumption gives back to the pipeline."""
    words = {
        "blink": "cerrar los ojos un momento",
        "smile": "sonreír",
        "turn_left": "izquierda",
        "turn_right": "derecha",
    }
    seen = set()
    for _ in range(40):
        who = owner()
        challenge = issue(engine, who)
        first, second = challenge.gestures
        seen |= {first, second}

        assert first != second
        assert words[first] in challenge.instruccion.lower()
        assert words[second] in challenge.instruccion.lower()
        assert consume(engine, challenge, who) == challenge.gestures

    assert seen == set(words)


def test_bio_002_a_nonce_is_consumed_only_once(engine):
    """[BIO-002]"""
    who = owner()
    challenge = issue(engine, who)

    assert consume(engine, challenge, who) is not None
    assert consume(engine, challenge, who) is None


def test_bio_002_concurrent_requests_consume_a_nonce_only_once(engine):
    """[BIO-002] A read followed by a write would let two requests through."""
    who = owner()
    challenge = issue(engine, who)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: consume(engine, challenge, who), range(8)))

    assert sum(result is not None for result in results) == 1


@pytest.mark.parametrize("field", ["usuario_ref", "sesion_ref"])
def test_bio_003_a_nonce_of_another_user_or_session_is_rejected(engine, field):
    """[BIO-003] The rejected attempt does not consume it."""
    who = owner()
    challenge = issue(engine, who)

    assert consume(engine, challenge, who | {field: uuid.uuid4()}) is None
    assert consume(engine, challenge, who) is not None


def test_bio_003_an_expired_nonce_is_rejected(engine):
    """[BIO-003]"""
    who = owner()
    challenge = issue(engine, who)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE reto_liveness SET expira_en = now() - interval '1 s' WHERE id = :id"),
            {"id": challenge.challenge_id},
        )

    assert consume(engine, challenge, who) is None


def test_bio_003_a_wrong_nonce_is_rejected(engine):
    """[BIO-003] Knowing the challenge id is not enough."""
    who = owner()
    challenge = issue(engine, who)

    assert consume(engine, challenge, who, nonce="x" * 43) is None
    assert consume(engine, challenge, who) is not None


@pytest.mark.parametrize(("issued", "used"), [("ENROLAMIENTO", "LOGIN"), ("LOGIN", "ENROLAMIENTO")])
def test_bio_022_a_nonce_does_not_work_for_another_purpose(engine, issued, used):
    """[BIO-022] Rejected and not consumed."""
    who = owner() | {"proposito": issued}
    challenge = issue(engine, who)

    assert consume(engine, challenge, who | {"proposito": used}) is None
    assert stored(engine, challenge)["consumido_en"] is None
