"""Segundo factor facial contra PostgreSQL real: contadores exactos y transacciones (D11)."""

import threading
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from support import KID, NOW, FakeBio, ec_key, internal_token

from app.bio_client import Decision, InvalidChallenge
from app.main import create_app

IP = "203.0.113.7"
FRAME = b"fotograma-sintetico"
MATCH = Decision(True, True, True, 0.31)
MISMATCH = Decision(True, True, False, 0.9)


@pytest.fixture
def world(engine, repository):
    key, bio = ec_key(), FakeBio()
    client = TestClient(
        create_app(
            repository=repository,
            key_resolver={KID: key.public_key()}.get,
            assertion_key=ec_key(),
            bio_client=bio,
            clock=lambda: NOW,
        )
    )
    return client, key, bio


def _execute(engine, sql, **params):
    with engine.begin() as connection:
        return connection.execute(text(sql), params)


def _one(engine, sql, **params):
    with engine.connect() as connection:
        return connection.execute(text(sql), params).one()


def _enrolled(engine, repository, make_user, *, state="PENDIENTE_ROSTRO", enrolled=True):
    user_id, _ = make_user()
    _execute(
        engine,
        "INSERT INTO estado_bloqueo (usuario_id, rostro_enrolado) VALUES (:u, :e)",
        u=user_id,
        e=enrolled,
    )
    repository.grant_consent(
        user_id, version="1.0", ip=IP, evidence_hash="a" * 64, granted_at=datetime.now(UTC)
    )
    return user_id, repository.create_session(user_id, state, IP)


def _verify(world, user_id, session_id):
    client, key, _ = world
    return client.post(
        "/face/verify",
        headers={
            "Authorization": f"Bearer {internal_token(key, sub=str(user_id))}",
            "X-Token-Bio": "token-bio",
        },
        data={
            "sesion_ref": str(session_id),
            "challenge_id": str(uuid.uuid4()),
            "nonce": "n" * 32,
            "ip": IP,
        },
        files=[("frames", ("frame.jpg", FRAME, "image/jpeg"))],
    )


def _counters(engine, user_id):
    return _one(
        engine,
        "SELECT fallos_rostro_consecutivos AS consecutive, fallos_rostro_acumulados AS total, "
        "extract(epoch FROM bloqueado_hasta - now()) AS locked_s, "
        "biometria_deshabilitada AS disabled FROM estado_bloqueo WHERE usuario_id = :u",
        u=user_id,
    )


def test_bio_009_bio_011_cinco_fallos_bloquean_30_s_y_un_acierto_reinicia(
    engine, repository, make_user, world
):
    """[BIO-009] [BIO-011] [AUT-006] Contadores, bloqueo, intentos y sesión."""
    user_id, session_id = _enrolled(engine, repository, make_user)
    bio = world[2]
    bio.decision = MISMATCH

    for _ in range(4):
        assert _verify(world, user_id, session_id).status_code == 401
    assert tuple(_counters(engine, user_id))[:3] == (4, 4, None)

    assert _verify(world, user_id, session_id).status_code == 401
    locked = _counters(engine, user_id)
    assert (locked.consecutive, locked.total) == (0, 5)
    assert 25 < locked.locked_s <= 30
    blocked = _verify(world, user_id, session_id)
    assert blocked.status_code == 429
    assert 25 < blocked.json()["reintentar_en_s"] <= 30
    assert len(bio.verifications) == 5

    _execute(
        engine,
        "UPDATE estado_bloqueo SET bloqueado_hasta = now(), fallos_rostro_consecutivos = 3 "
        "WHERE usuario_id = :u",
        u=user_id,
    )
    bio.decision = MATCH
    assert _verify(world, user_id, session_id).status_code == 200
    assert tuple(_counters(engine, user_id))[:2] == (0, 5)
    session = _one(engine, "SELECT estado, amr FROM sesion WHERE id = :s", s=session_id)
    assert (session.estado, session.amr) == ("ACTIVA", ["pwd", "face"])
    attempt = _one(
        engine,
        "SELECT factor, resultado, puntaje_match FROM intento_autenticacion "
        "WHERE usuario_id = :u ORDER BY id DESC LIMIT 1",
        u=user_id,
    )
    assert (attempt.factor, attempt.resultado, float(attempt.puntaje_match)) == ("FACE", "OK", 0.31)


def test_bio_010_el_fallo_cincuenta_deshabilita_y_audita_una_sola_vez(
    engine, repository, make_user, world
):
    """[BIO-010] [BIO-002] También cuenta un nonce inválido."""
    user_id, session_id = _enrolled(engine, repository, make_user)
    _execute(
        engine,
        "UPDATE estado_bloqueo SET fallos_rostro_acumulados = 49 WHERE usuario_id = :u",
        u=user_id,
    )
    world[2].error = InvalidChallenge()

    assert _verify(world, user_id, session_id).status_code == 409

    state = _counters(engine, user_id)
    assert (state.total, state.disabled) == (50, True)
    audits = _one(
        engine,
        "SELECT count(*) AS n FROM auditoria WHERE accion = 'BIOMETRIA_DESHABILITADA' "
        "AND actor_id = :u",
        u=user_id,
    )
    assert audits.n == 1
    assert _verify(world, user_id, session_id).status_code == 401


def test_bio_028_una_revocacion_durante_la_comparacion_no_activa_la_sesion(
    engine, repository, make_user, world
):
    """[BIO-028] La condición se comprueba en la propia sentencia que activa."""
    user_id, session_id = _enrolled(engine, repository, make_user)

    assert (
        repository.complete_face_success(
            session_id,
            user_id=uuid.uuid4(),
            amr=["pwd", "face"],
            score=0.1,
            ip=IP,
            correlation_id=uuid.uuid4(),
        )
        is False
    )
    repository.revoke_consent(user_id, correlation_id=uuid.uuid4())

    assert (
        repository.complete_face_success(
            session_id,
            user_id=user_id,
            amr=["pwd", "face"],
            score=0.1,
            ip=IP,
            correlation_id=uuid.uuid4(),
        )
        is False
    )
    assert repository.pending_deletion_before(user_id) is not None


def test_bio_012_enrolar_marca_el_rostro_y_activa_la_sesion(engine, repository, make_user, world):
    """[BIO-012] [BIO-023] `rostro_enrolado`, sesión `ACTIVA` y auditoría."""
    user_id, session_id = _enrolled(
        engine, repository, make_user, state="PENDIENTE_ENROLAMIENTO", enrolled=False
    )
    client, key, _ = world

    response = client.post(
        "/face/enroll",
        headers={
            "Authorization": "Bearer "
            + internal_token(key, sub=str(user_id), roles=["ESTUDIANTE"], amr=["pwd", "otp"]),
            "X-Token-Bio": "token-bio",
        },
        data={
            "sesion_ref": str(session_id),
            "challenge_id": str(uuid.uuid4()),
            "nonce": "n" * 32,
            "ip": IP,
        },
        files=[("frames", ("frame.jpg", FRAME, "image/jpeg"))],
    )

    assert response.status_code == 201
    row = _one(
        engine,
        "SELECT s.estado, b.rostro_enrolado FROM sesion s "
        "JOIN estado_bloqueo b ON b.usuario_id = s.usuario_id WHERE s.id = :s",
        s=session_id,
    )
    assert (row.estado, row.rostro_enrolado) == ("ACTIVA", True)
    assert repository.pending_deletion_before(user_id) is None


def test_bio_026_una_revocacion_durante_el_enrolamiento_espera_y_borra_la_plantilla_nueva(
    engine, repository, make_user, world
):
    """[BIO-026] R8: `revocado_en` es posterior a la plantilla y la supresión la alcanza."""
    user_id, session_id = _enrolled(
        engine, repository, make_user, state="PENDIENTE_ENROLAMIENTO", enrolled=False
    )
    client, key, bio = world
    seen = {}
    revocation = threading.Thread(
        target=lambda: seen.update(
            result=repository.revoke_consent(user_id, correlation_id=uuid.uuid4())
        )
    )

    def revoke_meanwhile():
        revocation.start()
        revocation.join(timeout=1)
        seen["blocked"] = revocation.is_alive()
        seen["template_created"] = _one(engine, "SELECT clock_timestamp() AS moment").moment

    bio.on_enroll = revoke_meanwhile

    response = client.post(
        "/face/enroll",
        headers={
            "Authorization": "Bearer "
            + internal_token(key, sub=str(user_id), roles=["ESTUDIANTE"], amr=["pwd", "otp"]),
            "X-Token-Bio": "token-bio",
        },
        data={
            "sesion_ref": str(session_id),
            "challenge_id": str(uuid.uuid4()),
            "nonce": "n" * 32,
            "ip": IP,
        },
        files=[("frames", ("frame.jpg", FRAME, "image/jpeg"))],
    )
    revocation.join(timeout=10)

    assert response.status_code == 201
    assert seen["blocked"]
    assert seen["result"].revoked_at > seen["template_created"]
    row = _one(
        engine,
        "SELECT s.estado, b.rostro_enrolado FROM sesion s "
        "JOIN estado_bloqueo b ON b.usuario_id = s.usuario_id WHERE s.id = :s",
        s=session_id,
    )
    assert (row.estado, row.rostro_enrolado) == ("REVOCADA", False)
