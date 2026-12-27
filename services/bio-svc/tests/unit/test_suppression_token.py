"""The suppression token of `auth-svc` on `DELETE /plantillas/{usuario_ref}` (ADR-0019)."""

import time
import uuid
from datetime import UTC, datetime

import pytest
from api_support import CUTOFF, SIGNING_KEY, SUPPRESSION_KEY, suppression_token, token
from cryptography.hazmat.primitives.asymmetric import ec
from test_api import Service, events


def delete(service, credential, *, user=None, params=None):
    return service.client.delete(
        f"/plantillas/{user or service.user}",
        params={"creadas_antes": CUTOFF} if params is None else params,
        headers={"Authorization": f"Bearer {credential}"},
    )


def assert_refused(service, response):
    assert (response.status_code, response.json()) == (401, {"error": "no_autorizado"})
    assert service.vault.deleted == []
    assert service.vault.used == set()


def test_tok_018_the_suppression_token_deletes_once():
    """[TOK-018] [BIO-027]"""
    service = Service()
    credential = suppression_token(service.user)

    first = delete(service, credential)
    replayed = delete(service, credential)

    assert (first.status_code, first.content) == (204, b"")
    assert (replayed.status_code, replayed.json()) == (401, {"error": "no_autorizado"})
    assert service.vault.deleted == [(service.user, datetime(2026, 12, 13, 10, tzinfo=UTC))]


def test_bio_026_each_retry_brings_a_new_token_and_stays_204():
    """[BIO-026] [BIO-027] Idempotent: a retry after a lost answer succeeds."""
    service = Service()

    statuses = [delete(service, suppression_token(service.user)).status_code for _ in range(2)]

    assert statuses == [204, 204]


def test_tok_018_the_same_instant_written_with_z_is_accepted():
    """[TOK-018] The claim and the parameter are compared as instants."""
    service = Service()
    credential = suppression_token(service.user, creadas_antes="2026-12-13T10:00:00Z")

    assert delete(service, credential).status_code == 204


REJECTED = {
    # `times` are (iat, exp) offsets from the moment the test runs, not from import: the suite
    # takes minutes, and a token "from the future" would no longer be one.
    "lives_61_seconds": {"times": (0, 61)},
    "expired": {"times": (-120, -60)},
    "issued_in_the_future": {"times": (120, 180)},
    "internal_type": {"typ": "at+jwt"},
    "assertion_type": {"typ": "auth-assertion+jwt"},
    "issuer_bff": {"iss": "bff"},
    "issuer_of_internal_tokens": {"iss": "https://bff.internal"},
    "other_audience": {"aud": "auth-svc"},
    "two_audiences": {"aud": ["bio-svc", "auth-svc"]},
    "signed_with_the_bff_key": {"key": SIGNING_KEY},
    "unknown_key": {"key": ec.generate_private_key(ec.SECP256R1())},
    "alg_none": {"key": None, "algorithm": "none"},
    "hs256": {"key": "k" * 64, "algorithm": "HS256"},
    "other_cutoff": {"creadas_antes": "2026-12-13T10:00:01+00:00"},
    "cutoff_without_offset": {"creadas_antes": "2026-12-13T10:00:00"},
    "cutoff_not_a_string": {"creadas_antes": 1797156000},
    "jti_not_a_uuid": {"jti": "1"},
    "jti_not_a_string": {"jti": 7},
    **{
        f"without_{claim}": {"drop": (claim,)}
        for claim in ("iss", "sub", "aud", "creadas_antes", "iat", "exp", "jti")
    },
}


@pytest.mark.parametrize("name", REJECTED)
def test_tok_018_an_invalid_suppression_token_is_401(name):
    """[TOK-018] Fail closed."""
    service = Service()
    changes = dict(REJECTED[name])
    if "times" in changes:
        now = int(time.time())
        issued, expires = changes.pop("times")
        changes |= {"iat": now + issued, "exp": now + expires}

    response = delete(service, suppression_token(service.user, **changes))

    assert_refused(service, response)


@pytest.mark.parametrize("user", [str(uuid.uuid4()), "x"])
def test_tok_018_the_token_only_deletes_its_subject(user):
    """[TOK-018]"""
    service = Service()

    response = delete(service, suppression_token(service.user), user=user)

    assert_refused(service, response)


def test_tok_018_an_internal_token_signed_with_the_suppression_key_is_401():
    """[TOK-018] Neither key stands in for the other."""
    service = Service()

    response = delete(service, token(service.user, key=SUPPRESSION_KEY))

    assert_refused(service, response)


@pytest.mark.parametrize("path", ["/retos", "/verificaciones", "/enrolamientos"])
def test_tok_018_the_suppression_token_opens_no_other_route(path, capsys):
    """[TOK-018]"""
    service = Service()
    headers = {"Authorization": f"Bearer {suppression_token(service.user)}"}

    response = service.client.post(path, json=service.challenge_body(), headers=headers)

    assert (response.status_code, response.json()) == (401, {"error": "no_autorizado"})
    assert service.challenges.pending == {}
    assert "token_rechazado" in [event["event"] for event in events(capsys)]


@pytest.mark.parametrize("params", [{}, {"creadas_antes": "ayer"}])
def test_bio_029_a_suppression_token_without_a_cutoff_deletes_nothing(params):
    """[BIO-029] The contract asks for 400; the `jti` is not spent."""
    service = Service()

    response = delete(service, suppression_token(service.user), params=params)

    assert response.status_code == 400
    assert service.vault.deleted == []
    assert service.vault.used == set()
