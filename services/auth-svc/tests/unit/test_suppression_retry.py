"""Reintento de supresiones pendientes con token de supresión (BIO-027, ADR-0019)."""

import json
import threading
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from support import ec_key

REVOKED_AT = datetime(2026, 2, 2, 10, 30, 0, 123456, tzinfo=UTC)


@pytest.fixture
def key():
    return ec_key()


@pytest.fixture
def pending(add_account, repository):
    """Añade un usuario revocado con la supresión sin confirmar."""

    def add(email="ana@universidad.test", revoked_at=REVOKED_AT):
        account = add_account(email=email, face_enrolled=False, consent_active=False)
        repository.consents.append(
            {"user_id": account.user_id, "revoked_at": revoked_at, "deleted_at": None}
        )
        return account.user_id

    return add


def run(repository, bio, key):
    from app.suppression_retry import retry_pending_deletions

    retry_pending_deletions(repository, bio, key)


def decode(token, key):
    return jwt.decode(
        token, key.public_key(), algorithms=["ES256"], audience="bio-svc", issuer="auth-svc"
    )


def events(capfd):
    return [json.loads(line) for line in capfd.readouterr().out.splitlines()]


def test_tok_018_el_token_de_supresion_solo_vale_para_un_usuario_y_un_corte(
    repository, bio, key, pending
):
    """[TOK-018] [BIO-027] [BIO-029] `typ`, `iss`, `aud`, `sub`, corte, ≤ 60 s y `jti`."""
    user_id = pending()

    run(repository, bio, key)

    [call] = bio.calls
    assert (call["user_id"], call["before"]) == (user_id, REVOKED_AT)
    header = jwt.get_unverified_header(call["token"])
    assert (header["alg"], header["typ"]) == ("ES256", "supresion+jwt")
    claims = decode(call["token"], key)
    assert set(claims) == {"iss", "aud", "sub", "creadas_antes", "iat", "exp", "jti"}
    assert claims["sub"] == str(user_id)
    assert datetime.fromisoformat(claims["creadas_antes"]) == REVOKED_AT
    assert 0 < claims["exp"] - claims["iat"] <= 60
    uuid.UUID(claims["jti"])


def test_bio_027_confirmada_la_supresion_queda_marcada_y_no_se_repite(
    repository, bio, key, pending
):
    """[BIO-027] `suprimida_en` y auditoría; otra ejecución no llama ni cambia nada."""
    pending()

    run(repository, bio, key)
    [row] = repository.consents
    deleted_at = row["deleted_at"]
    run(repository, bio, key)

    assert deleted_at is not None
    assert (row["revoked_at"], row["deleted_at"]) == (REVOKED_AT, deleted_at)
    assert len(bio.calls) == 1
    assert [action for _, action, _, _ in repository.audit] == ["SUPRESION_PLANTILLA"]


@pytest.mark.parametrize("failure", ["rechaza", "excepcion"])
def test_bio_027_mientras_bio_svc_falle_cada_intento_queda_en_el_log(
    repository, bio, key, pending, capfd, failure
):
    """[BIO-027] [R11] Sigue pendiente; token nuevo y `correlation_id` propio en cada intento."""
    pending()
    bio.ok = failure != "rechaza"
    bio.error = ConnectionError("bio-svc:8000 sin respuesta") if failure == "excepcion" else None

    run(repository, bio, key)
    run(repository, bio, key)

    assert repository.consents[0]["deleted_at"] is None
    assert repository.audit == []
    first, second = bio.calls
    assert decode(first["token"], key)["jti"] != decode(second["token"], key)["jti"]
    assert first["correlation_id"] != second["correlation_id"]
    logged = events(capfd)
    assert [(e["event"], e["correlation_id"]) for e in logged] == [
        ("supresion_pendiente", str(first["correlation_id"])),
        ("supresion_pendiente", str(second["correlation_id"])),
    ]
    text = json.dumps(logged)
    assert first["token"] not in text
    assert "sin respuesta" not in text


def test_bio_027_el_fallo_de_un_usuario_no_detiene_a_los_demas(repository, bio, key, pending):
    """[BIO-027] Cada usuario pendiente es un intento independiente."""
    broken = pending()
    healthy = pending(email="luis@universidad.test", revoked_at=REVOKED_AT + timedelta(days=1))
    answer = bio.delete_templates

    def delete_templates(user_id, **kwargs):
        answer(user_id, **kwargs)
        if user_id == broken:
            raise TimeoutError
        return True

    bio.delete_templates = delete_templates

    run(repository, bio, key)

    deleted = {row["user_id"]: row["deleted_at"] is not None for row in repository.consents}
    assert deleted == {broken: False, healthy: True}


def test_bio_027_la_app_reintenta_sola_sin_ninguna_peticion(
    repository, signing_key, bio, key, pending, assertion_key
):
    """[BIO-027] Al arrancar la app la tarea corre periódicamente, sin peticiones del usuario."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    pending()
    bio.ok = False
    second_attempt = threading.Event()
    answer = bio.delete_templates

    def delete_templates(user_id, **kwargs):
        answer(user_id, **kwargs)
        if len(bio.calls) >= 2:
            second_attempt.set()
        return False

    bio.delete_templates = delete_templates
    app = create_app(
        repository=repository,
        key_resolver={}.get,
        assertion_key=assertion_key,
        bio_client=bio,
        suppression_key=key,
        suppression_retry_s=0.01,
    )

    with TestClient(app):
        assert second_attempt.wait(timeout=5)
    calls = len(bio.calls)

    assert not any(t.name == "supresion-reintento" for t in threading.enumerate())
    assert len(bio.calls) == calls


def test_bio_027_un_fallo_de_la_base_no_mata_la_tarea(capfd):
    """[BIO-027] Si una vuelta lanza, la siguiente se ejecuta; el log solo dice el tipo."""
    from app.suppression_retry import periodic

    second_run = threading.Event()
    runs = []

    def task():
        runs.append(None)
        if len(runs) == 1:
            raise ConnectionError("auth-db.interna sin respuesta")
        second_run.set()

    with periodic(task, interval_s=0.01):
        assert second_run.wait(timeout=5)

    out = capfd.readouterr().out
    assert "ConnectionError" in out
    assert "auth-db.interna" not in out
