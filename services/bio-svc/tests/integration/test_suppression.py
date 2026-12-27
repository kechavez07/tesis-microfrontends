"""Single-use `jti` of the suppression token over the real `jti_supresion` table (ADR-0019)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import exc, text
from test_challenges import engine  # noqa: F401  (fixture: migrated database)
from test_templates import frames, make_vault, rows

LATER = datetime(2100, 1, 1, tzinfo=UTC)


def single_use(lifetime=timedelta(seconds=60)):
    from app.templates import SingleUse

    return SingleUse(uuid.uuid4(), datetime.now(UTC) + lifetime)


def stored(database, jti):
    query = text("SELECT count(*) FROM jti_supresion WHERE jti = :jti")
    with database.connect() as connection:
        return connection.execute(query, {"jti": jti}).scalar_one()


def enrolled(database):
    vault, user = make_vault(database), uuid.uuid4()
    vault.enroll(user, frames())
    return vault, user


def test_tok_018_the_jti_is_stored_and_cannot_be_used_again(engine):  # noqa: F811
    """[TOK-018] [BIO-027] A replay changes nothing."""
    vault, user = enrolled(engine)
    once = single_use()

    assert vault.delete(user, created_before=LATER, single_use=once) is True
    vault.enroll(user, frames())
    assert vault.delete(user, created_before=LATER, single_use=once) is False

    assert len(rows(engine, user)) == 1
    assert stored(engine, once.jti) == 1


def test_tok_018_concurrent_uses_of_one_jti_delete_once(engine):  # noqa: F811
    """[TOK-018]"""
    vault, user = enrolled(engine)
    once = single_use()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(lambda _: vault.delete(user, created_before=LATER, single_use=once), range(8))
        )

    assert results.count(True) == 1


def test_bio_026_a_failed_deletion_does_not_spend_the_jti(engine):  # noqa: F811
    """[BIO-026] [TOK-018] Same transaction: the retry is still possible."""
    vault, user = enrolled(engine)
    once = single_use()

    with pytest.raises(exc.DBAPIError):
        vault.delete(user, created_before="not-a-date", single_use=once)

    assert stored(engine, once.jti) == 0
    assert len(rows(engine, user)) == 1


def test_tok_018_only_long_expired_jtis_are_purged(engine):  # noqa: F811
    """[TOK-018] A token within the clock leeway can still arrive: its `jti` stays."""
    vault, user = make_vault(engine), uuid.uuid4()
    old, recent = single_use(timedelta(hours=-1)), single_use(timedelta(seconds=-30))
    for once in (old, recent):
        vault.delete(user, created_before=LATER, single_use=once)

    vault.delete(user, created_before=LATER, single_use=single_use())

    assert (stored(engine, old.jti), stored(engine, recent.jti)) == (0, 1)
