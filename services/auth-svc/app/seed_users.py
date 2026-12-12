"""`python -m app.seed_users`: usuarios de prueba de `modulos-de-negocio` (ADM-009).

Sus UUID se comparten con `academico-db` (R10). No la ejecutan ni la app ni las migraciones.
"""

import os
import sys
import uuid
from collections.abc import Mapping

from sqlalchemy.orm import Session as OrmSession

from app.config import ConfigError, load_database_settings, load_secret
from app.models import User
from app.passwords import PasswordVerifier
from app.repository import build_repository
from app.user_repository import insert_user

PASSWORD_FILE_VAR = "SEMILLAS_PASSWORD_INICIAL_FILE"  # noqa: S105 - nombre, no el secreto
PASSWORD_LENGTH = range(12, 257)  # AUT-017

SEED_USERS = (
    (101, "docente.primero", "Docente Primero", "DOCENTE"),
    (102, "estudiante.primero.a", "Estudiante Primero A", "ESTUDIANTE"),
    (103, "estudiante.primero.b", "Estudiante Primero B", "ESTUDIANTE"),
    (201, "docente.segundo", "Docente Segundo", "DOCENTE"),
    (202, "estudiante.segundo.a", "Estudiante Segundo A", "ESTUDIANTE"),
    (203, "estudiante.segundo.b", "Estudiante Segundo B", "ESTUDIANTE"),
)


def seed(env: Mapping[str, str]) -> None:
    """Crea en una transacción los que falten; los existentes no se tocan."""
    password = load_secret(env, PASSWORD_FILE_VAR)
    if len(password) not in PASSWORD_LENGTH:
        raise ConfigError(f"la contraseña de {PASSWORD_FILE_VAR} no cumple la longitud exigida")
    repository = build_repository(load_database_settings(env).database_url)
    verifier = PasswordVerifier()
    with OrmSession(repository.engine) as db, db.begin():
        for suffix, local_part, full_name, role in SEED_USERS:
            user_id = uuid.UUID(f"00000000-0000-4000-8000-000000000{suffix}")
            if db.get(User, user_id) is None:
                insert_user(
                    db,
                    user_id=user_id,
                    email=f"{local_part}@universidad.test",
                    full_name=full_name,
                    role=role,
                    password_hash=verifier.hash(password),
                )


def main() -> int:
    try:
        seed(os.environ)
    except ConfigError as error:
        print(error, file=sys.stderr)  # nombra la variable, nunca el valor
        return 1
    except Exception as error:
        # Solo el tipo: el mensaje puede llevar datos (R11).
        print(f"falló la carga de semillas: {type(error).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
