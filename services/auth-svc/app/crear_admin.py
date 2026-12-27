"""`python -m app.crear_admin --email C`: primer administrador desde un Docker secret (R12).

Queda ACTIVO, con rol `ADMIN` y contraseña temporal (`debe_cambiar = true`), de modo que su primer
ingreso sigue el mismo flujo que el de cualquier usuario (AUT-024). Es idempotente: si el correo ya
existe no escribe nada, ni siquiera para ascender a un usuario que ya existe. No imprime la
contraseña. Sin secreto usable falla sin crear nada (AUT-025).
"""

import argparse
import os
import re
import sys
import uuid
from collections.abc import Mapping

from psycopg.errors import UniqueViolation
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from app.config import ConfigError, load_database_settings, load_secret
from app.models import User
from app.passwords import PasswordVerifier
from app.repository import build_repository
from app.user_repository import insert_user

PASSWORD_FILE_VAR = "ADMIN_PASSWORD_INICIAL_FILE"  # noqa: S105 - nombre, no el secreto
DEFAULT_PASSWORD_FILE = "/run/secrets/admin_password_inicial"  # noqa: S105 - ruta, no el secreto
PASSWORD_LENGTH = range(12, 257)  # AUT-017
FULL_NAME = "Administrador"
EMAIL = re.compile(r"^[^@\s\x00]+@[^@\s\x00]+$")


def read_password(values: Mapping[str, str]) -> str:
    path = values.get(PASSWORD_FILE_VAR) or DEFAULT_PASSWORD_FILE
    password = load_secret({PASSWORD_FILE_VAR: path}, PASSWORD_FILE_VAR)
    if len(password) not in PASSWORD_LENGTH:
        raise ConfigError(f"la contraseña de {PASSWORD_FILE_VAR} no cumple la longitud exigida")
    return password


def create_admin(values: Mapping[str, str], email: str) -> bool:
    """`True` si lo creó; `False` si el correo ya existía (sin tocarlo)."""
    password = read_password(values)  # antes de abrir la base: sin secreto no se hace nada
    repository = build_repository(load_database_settings(values).database_url)
    with OrmSession(repository.engine) as db:
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            return False
    try:
        with OrmSession(repository.engine) as db, db.begin():
            insert_user(
                db,
                user_id=uuid.uuid4(),
                email=email,
                full_name=FULL_NAME,
                role="ADMIN",
                password_hash=PasswordVerifier().hash(password),
            )
    except IntegrityError as error:
        # Otra ejecución lo creó entre la comprobación y la inserción: sigue siendo idempotente.
        if isinstance(error.orig, UniqueViolation):
            return False
        raise
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="crear_admin", description=__doc__.splitlines()[0])
    parser.add_argument("--email", required=True)
    email = parser.parse_args(argv).email
    if len(email) > 254 or not EMAIL.fullmatch(email):
        print("el correo indicado en --email no es válido", file=sys.stderr)
        return 2
    try:
        created = create_admin(os.environ, email)
    except ConfigError as error:
        print(error, file=sys.stderr)  # nombra la variable, nunca el valor
        return 1
    except Exception as error:
        # Solo el tipo: el mensaje puede llevar datos (R11).
        print(f"falló la creación del administrador: {type(error).__name__}", file=sys.stderr)
        return 1
    print("administrador creado" if created else "el administrador ya existe; sin cambios")
    return 0


if __name__ == "__main__":
    sys.exit(main())
