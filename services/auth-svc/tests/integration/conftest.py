import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from support import PASSWORD

from app.config import load_database_settings


@pytest.fixture(scope="session")
def engine():
    engine = create_engine(load_database_settings(os.environ).database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def repository(engine):
    from app.repository import SqlRepository

    return SqlRepository(engine)


@pytest.fixture
def make_user(engine):
    """Inserta un usuario ACTIVO con contraseña `PASSWORD`; devuelve `(id, correo)`."""
    from app.passwords import PasswordVerifier

    verifier = PasswordVerifier()

    def make(*, password_hash=None, must_change=False, totp=False, failures=None):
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
                text(
                    "INSERT INTO credencial_password (usuario_id, hash, debe_cambiar) "
                    "VALUES (:id, :hash, :must_change)"
                ),
                {
                    "id": user_id,
                    "hash": password_hash or verifier.hash(PASSWORD),
                    "must_change": must_change,
                },
            )
            if failures is not None:
                connection.execute(
                    text(
                        "INSERT INTO estado_bloqueo (usuario_id, fallos_password) VALUES (:id, :n)"
                    ),
                    {"id": user_id, "n": failures},
                )
            if totp:
                connection.execute(
                    text(
                        "INSERT INTO factor_totp (id, usuario_id, secreto_cifrado, key_id, "
                        "activado_en) VALUES (:fid, :id, :secret, 'k1', now())"
                    ),
                    {"fid": uuid.uuid4(), "id": user_id, "secret": b"cifrado-ficticio"},
                )
        return user_id, email

    return make
