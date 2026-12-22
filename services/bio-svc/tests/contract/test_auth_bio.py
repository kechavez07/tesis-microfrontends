"""The provider side of `contracts/openapi/auth-bio.yaml`, read from the contract itself.

Every response must use a status the contract declares and match its schema. The application runs
over in-memory doubles, so no model, database or real face is involved (R8).
"""

from datetime import datetime
from pathlib import Path

import pytest
import yaml
from api_support import (
    CUTOFF,
    Controls,
    FakeVault,
    Service,
    bearer,
    capture_form,
    jpeg_parts,
)
from jsonschema import Draft202012Validator, FormatChecker

CONTRACT_PATH = "contracts/openapi/auth-bio.yaml"
TWO_FACTORS = {"amr": ["pwd", "otp"]}
CONTROLS = ("single_face", "no_phone", "no_occlusion", "gesture", "liveness")


def _contract() -> dict:
    """In the image CI mounts `/contracts`; in a checkout it is at the repository root.

    A missing contract is an error, never a skip.
    """
    for base in Path(__file__).resolve().parents:
        if (path := base / CONTRACT_PATH).is_file():
            return yaml.safe_load(path.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"{CONTRACT_PATH}: mount the repository contracts at /contracts")


CONTRACT = _contract()

formats = FormatChecker()


@formats.checks("date-time", raises=ValueError)
def _is_date_time(value):
    return datetime.fromisoformat(value).tzinfo is not None


def _resolve(node: dict) -> dict:
    if "$ref" not in node:
        return node
    target = CONTRACT
    for part in node["$ref"].removeprefix("#/").split("/"):
        target = target[part]
    return target


def _validate(instance, schema: dict) -> None:
    rooted = schema | {"components": CONTRACT["components"]}
    Draft202012Validator(rooted, format_checker=formats).validate(instance)


def assert_declared(response, path: str, method: str) -> None:
    declared = CONTRACT["paths"][path][method]["responses"]
    status = str(response.status_code)
    assert status in declared, f"{method.upper()} {path} answered an undeclared {status}"
    content = _resolve(declared[status]).get("content")
    if content is None:
        assert response.content == b""
    else:
        _validate(response.json(), content["application/json"]["schema"])


def challenge(service, purpose="LOGIN"):
    response = service.client.post(
        "/retos",
        json=service.challenge_body() | {"proposito": purpose},
        headers=bearer(service.user, **TWO_FACTORS),
    )
    assert_declared(response, "/retos", "post")
    assert response.status_code == 201
    return response.json()


def capture(service, path, issued, *, files=None, headers=None):
    return service.client.post(
        path,
        data=capture_form(issued, service.user, service.session),
        files=files or jpeg_parts(),
        headers=headers or bearer(service.user, **TWO_FACTORS),
    )


def test_bio_001_the_application_serves_exactly_the_operations_of_the_contract():
    """[BIO-001] No operation is missing and none is undocumented."""
    # `openapi()` still builds the schema in memory; it is only the public URL that is off (R15).
    served = Service().app.openapi()["paths"]
    operations = {(path, method) for path, item in served.items() for method in item}
    declared = {(path, method) for path, item in CONTRACT["paths"].items() for method in item}

    assert operations - {("/health", "get")} == declared


@pytest.mark.parametrize("purpose", CONTRACT["components"]["schemas"]["Proposito"]["enum"])
def test_bio_019_a_challenge_of_each_purpose_matches_the_contract(purpose):
    """[BIO-001] [BIO-019] The request sent is valid too."""
    service = Service()
    request = CONTRACT["paths"]["/retos"]["post"]["requestBody"]["content"]["application/json"]
    _validate(service.challenge_body() | {"proposito": purpose}, request["schema"])

    challenge(service, purpose)


@pytest.mark.parametrize(("distance", "match"), [(0.25, True), (0.9, False), (None, False)])
def test_bio_006_a_decision_matches_the_contract(distance, match):
    """[BIO-004] [BIO-006] Also without a comparable template."""
    service = Service(vault=FakeVault(distance=distance))

    response = capture(service, "/verificaciones", challenge(service))

    assert_declared(response, "/verificaciones", "post")
    assert (response.status_code, response.json()["match"]) == (200, match)


@pytest.mark.parametrize("failed", CONTROLS)
def test_bio_035_a_failed_control_is_a_decision_of_the_contract(failed):
    """[BIO-005] [BIO-030] [BIO-031] [BIO-032] [BIO-033] [BIO-035] Never a 403 (ADR-0024)."""
    service = Service(controls=Controls(**{failed: False}))

    response = capture(service, "/verificaciones", challenge(service))

    assert_declared(response, "/verificaciones", "post")
    assert response.status_code == 200


def test_bio_015_an_activated_template_matches_the_contract():
    """[BIO-015]"""
    service = Service()

    response = capture(service, "/enrolamientos", challenge(service, "ENROLAMIENTO"))

    assert_declared(response, "/enrolamientos", "post")
    assert response.status_code == 201


@pytest.mark.parametrize("failed", CONTROLS)
def test_bio_036_a_rejected_enrolment_matches_the_contract(failed):
    """[BIO-036]"""
    service = Service(controls=Controls(**{failed: False}))

    response = capture(service, "/enrolamientos", challenge(service, "ENROLAMIENTO"))

    assert_declared(response, "/enrolamientos", "post")
    assert response.status_code == 422


@pytest.mark.parametrize("path", ["/verificaciones", "/enrolamientos"])
def test_bio_002_a_spent_nonce_matches_the_contract(path):
    """[BIO-002] [BIO-022]"""
    service = Service()
    issued = challenge(service, "LOGIN" if path == "/verificaciones" else "ENROLAMIENTO")
    capture(service, path, issued)

    response = capture(service, path, issued)

    assert_declared(response, path, "post")
    assert response.status_code == 409


@pytest.mark.parametrize("path", ["/verificaciones", "/enrolamientos"])
def test_bio_007_too_many_frames_match_the_contract(path):
    """[BIO-007] The accepted maximum is the one the contract declares."""
    service = Service()
    limit = CONTRACT["components"]["schemas"]["CapturaFacial"]["properties"]["frames"]["maxItems"]

    at_limit = capture(service, path, challenge_for(service, path), files=jpeg_parts() * limit)
    over = capture(service, path, challenge_for(service, path), files=jpeg_parts() * (limit + 1))

    assert at_limit.status_code != 413
    assert_declared(over, path, "post")
    assert over.status_code == 413


def challenge_for(service, path):
    return challenge(service, "LOGIN" if path == "/verificaciones" else "ENROLAMIENTO")


@pytest.mark.parametrize(
    ("path", "url", "method"),
    [
        ("/retos", "/retos", "post"),
        ("/verificaciones", "/verificaciones", "post"),
        ("/enrolamientos", "/enrolamientos", "post"),
        ("/plantillas/{usuario_ref}", "/plantillas/00000000-0000-0000-0000-000000000000", "delete"),
    ],
)
def test_bio_006_a_missing_token_matches_the_contract(path, url, method):
    """[BIO-006] The 401 body carries the generic error and nothing else."""
    response = getattr(Service().client, method)(url)

    assert_declared(response, path, method)
    assert response.status_code == 401


@pytest.mark.parametrize(
    ("query", "status"),
    [({"creadas_antes": CUTOFF}, 204), ({"creadas_antes": "x"}, 400), ({}, 400)],
)
def test_bio_029_a_suppression_matches_the_contract(query, status):
    """[BIO-025] [BIO-029]"""
    service = Service()

    response = service.client.delete(
        f"/plantillas/{service.user}", params=query, headers=bearer(service.user)
    )

    assert_declared(response, "/plantillas/{usuario_ref}", "delete")
    assert response.status_code == status
