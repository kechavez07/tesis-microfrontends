"""La ejecuta `auth-migrate`, nunca la app (R13)."""

import os

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.config import load_database_settings
from app.models import Base


def database_url():
    # DATABASE_URL solo llega en el contenedor de pruebas del CI (scaffold §3.1).
    if url := os.environ.get("DATABASE_URL"):
        return make_url(url).set(drivername="postgresql+psycopg")
    return load_database_settings(os.environ).database_url


if context.is_offline_mode():
    context.configure(url=database_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(database_url(), hide_parameters=True)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
