"""Logout contra PostgreSQL desechable, ya migrado por `make migrate` (SES-012)."""

import uuid

from sqlalchemy import text
from support import KID, ec_key, internal_token


def test_ses_012_la_fila_sesion_queda_revocada_una_sola_vez(engine, repository, make_user):
    """[SES-012] `REVOCADA`, `revocada_en` y `LOGOUT`; idempotente; ajena → 404 sin cambios."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    key = ec_key()
    client = TestClient(create_app(repository=repository, key_resolver={KID: key.public_key()}.get))
    owner, _ = make_user()
    stranger, _ = make_user()
    session_id = repository.create_session(owner, "ACTIVA", "203.0.113.7")

    def revoke(user_id):
        token = internal_token(key, sub=str(user_id), roles=["ESTUDIANTE"], amr=["pwd", "otp"])
        return client.post(
            f"/sesiones/{session_id}/revocacion",
            json={"motivo": "LOGOUT"},
            headers={"Authorization": f"Bearer {token}", "X-Request-Id": str(uuid.uuid4())},
        )

    def row():
        with engine.connect() as connection:
            return connection.execute(
                text(
                    "SELECT estado::text, revocada_en, motivo_revocacion FROM sesion WHERE id = :id"
                ),
                {"id": session_id},
            ).one()

    assert revoke(stranger).status_code == 404
    assert tuple(row()) == ("ACTIVA", None, None)

    assert revoke(owner).status_code == 204
    first = row()
    assert (first.estado, first.motivo_revocacion) == ("REVOCADA", "LOGOUT")
    assert first.revocada_en is not None

    assert revoke(owner).status_code == 204
    assert row() == first
