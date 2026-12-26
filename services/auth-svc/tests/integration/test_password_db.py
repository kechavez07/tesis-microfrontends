"""Contra PostgreSQL desechable, ya migrado por `make migrate`."""

import uuid

from sqlalchemy import text
from support import KID, PASSWORD, ec_key, internal_token


def test_aut_001_password_valida_inserta_la_sesion_pendiente(engine):
    """[AUT-001] [AUT-003] Fila `sesion` real, correo sin distinguir mayúsculas y sin amr."""
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.passwords import PasswordVerifier
    from app.repository import SqlRepository

    verifier = PasswordVerifier()
    user_id = uuid.uuid4()
    email = f"{user_id}@universidad.test"
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO usuario (id, email, nombre_completo, estado) "
                "VALUES (:id, :email, 'Persona de prueba', 'ACTIVO')"
            ),
            {"id": user_id, "email": email},
        )
        connection.execute(
            text("INSERT INTO credencial_password (usuario_id, hash) VALUES (:id, :hash)"),
            {"id": user_id, "hash": verifier.hash(PASSWORD)},
        )
        # [AUT-003]: TOTP ya configurado; sin él el siguiente factor sería CONFIGURAR_TOTP.
        connection.execute(
            text(
                "INSERT INTO factor_totp (id, usuario_id, secreto_cifrado, key_id, activado_en) "
                "VALUES (:fid, :id, :secret, 'k1', now())"
            ),
            {"fid": uuid.uuid4(), "id": user_id, "secret": b"cifrado-ficticio"},
        )
    key = ec_key()
    client = TestClient(
        create_app(
            repository=SqlRepository(engine),
            key_resolver={KID: key.public_key()}.get,
            verifier=verifier,
        )
    )

    response = client.post(
        "/password",
        json={"email": email.upper(), "password": PASSWORD, "ip": "203.0.113.7"},
        headers={"Authorization": f"Bearer {internal_token(key)}"},
    )

    assert response.status_code == 200
    assert response.json()["siguiente_factor"] == "TOTP"
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT usuario_id, estado::text, amr, sid_hash FROM sesion WHERE id = :id"),
            {"id": response.json()["sesion_ref"]},
        ).one()
    assert row.usuario_id == user_id
    assert row.estado == "PENDIENTE_TOTP"
    assert row.amr == []
    assert row.sid_hash is None
    assert client.get("/health").status_code == 200


def test_aut_006_los_intentos_quedan_en_intento_autenticacion(engine):
    """[AUT-006] Filas reales, también para una cuenta inexistente (`usuario_id` nulo)."""
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.repository import SqlRepository

    key = ec_key()
    client = TestClient(
        create_app(repository=SqlRepository(engine), key_resolver={KID: key.public_key()}.get)
    )
    request_id = uuid.uuid4()

    response = client.post(
        "/password",
        json={"email": f"{request_id}@nadie.test", "password": PASSWORD, "ip": "203.0.113.7"},
        headers={
            "Authorization": f"Bearer {internal_token(key)}",
            "X-Request-Id": str(request_id),
        },
    )

    assert response.status_code == 401
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT usuario_id, factor::text, resultado::text, host(ip) AS ip "
                "FROM intento_autenticacion WHERE correlation_id = :id"
            ),
            {"id": request_id},
        ).one()
    assert tuple(row) == (None, "PASSWORD", "FALLO_CREDENCIAL", "203.0.113.7")
