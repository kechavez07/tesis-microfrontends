"""`POST /enrolamientos` and `DELETE /plantillas/{usuario_ref}` (contract `auth-bio.yaml`)."""

import uuid
from datetime import UTC, datetime

import pytest
from api_support import Controls, bearer, capture_form, jpeg_parts, noise_image
from support import record_file_writes
from test_api import Service, events

TWO_FACTORS = {"amr": ["pwd", "otp"]}


def new_challenge(service, purpose="ENROLAMIENTO", amr=TWO_FACTORS):
    return service.client.post(
        "/retos",
        json=service.challenge_body() | {"proposito": purpose},
        headers=bearer(service.user, **amr),
    )


def enroll(service, challenge=None, *, files=None, amr=TWO_FACTORS, path="/enrolamientos"):
    challenge = challenge or new_challenge(service).json()
    return service.client.post(
        path,
        data=capture_form(challenge, service.user, service.session),
        files=files or jpeg_parts(),
        headers=bearer(service.user, **amr),
    )


def test_bio_015_a_valid_capture_activates_a_template():
    """[BIO-015] One capture (version 1 of the scope document)."""
    service = Service()

    response = enroll(service)

    assert (response.status_code, response.json()) == (201, {"resultado": "ACTIVADA"})
    assert service.vault.enrolled == [service.user]


@pytest.mark.parametrize(
    ("failed", "reason"),
    [
        ("single_face", "FALLO_CALIDAD"),
        ("no_phone", "FALLO_PAD"),
        ("no_occlusion", "FALLO_CALIDAD"),
        ("gesture", "FALLO_GESTO"),
        ("liveness", "FALLO_PAD"),
    ],
)
def test_bio_036_a_failed_control_creates_no_template(failed, reason, capsys):
    """[BIO-036]"""
    service = Service(controls=Controls(**{failed: False}))

    response = enroll(service)

    assert response.status_code == 422
    assert response.json() == {"resultado": "NO_SUPERADO", "motivo": reason}
    assert service.vault.enrolled == []
    assert "NO_SUPERADO" in [event.get("resultado") for event in events(capsys)]


@pytest.mark.parametrize("amr", [{}, {"amr": ["pwd"]}, {"amr": ["pwd", "face"]}, {"amr": "pwd"}])
def test_bio_012_enrolment_needs_password_and_totp(amr):
    """[BIO-012] [BIO-020] Neither a challenge nor a template."""
    service = Service()
    challenge = new_challenge(service).json()

    refused_challenge = new_challenge(service, amr=amr)
    refused = enroll(service, challenge, amr=amr)

    assert (refused_challenge.status_code, refused.status_code) == (403, 403)
    assert refused.json() == {"error": "prohibido"}
    assert len(service.challenges.pending) == 1
    assert service.vault.enrolled == []


def test_bio_022_a_nonce_does_not_cross_between_enrolment_and_login():
    """[BIO-022] Rejected and not consumed."""
    service = Service()
    enrolment = new_challenge(service).json()
    login = new_challenge(service, "LOGIN", amr={}).json()

    crossed = [
        enroll(service, enrolment, path="/verificaciones"),
        enroll(service, login),
    ]

    assert [response.status_code for response in crossed] == [409, 409]
    assert service.challenges.consumed == []
    assert service.vault.enrolled == []


def test_bio_007_enrolment_writes_no_file():
    """[BIO-007]"""
    service = Service()
    challenge = new_challenge(service).json()
    large = jpeg_parts(noise_image(size=(1024, 1024)))

    with record_file_writes() as writes:
        response = enroll(service, challenge, files=large)

    assert response.status_code == 201
    assert writes == []


def delete(service, *, sub=None, params=None, user=None):
    return service.client.delete(
        f"/plantillas/{user or service.user}",
        params={"creadas_antes": "2026-12-13T10:00:00+00:00"} if params is None else params,
        headers=bearer(sub or service.user),
    )


def test_bio_025_the_owner_deletes_its_templates():
    """[BIO-025]"""
    service = Service()

    response = delete(service)

    assert (response.status_code, response.content) == (204, b"")
    assert service.vault.deleted == [(service.user, datetime(2026, 12, 13, 10, tzinfo=UTC))]


@pytest.mark.parametrize(
    "params",
    [{}, {"creadas_antes": "ayer"}, {"creadas_antes": "2026-12-13T10:00:00"}],
)
def test_bio_029_without_a_valid_cutoff_nothing_is_deleted(params):
    """[BIO-029] A date without offset is ambiguous."""
    service = Service()

    response = delete(service, params=params)

    assert (response.status_code, response.json()) == (400, {"error": "solicitud_invalida"})
    assert service.vault.deleted == []


@pytest.mark.parametrize("user", [None, "x"])
def test_tok_009_nobody_deletes_another_users_template(user):
    """[TOK-009]"""
    service = Service()

    response = delete(service, sub=uuid.uuid4(), user=user)

    assert response.status_code == 401
    assert service.vault.deleted == []
