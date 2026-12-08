"""La ejecuta `auth-migrate`, nunca la app (R13). La contraseña solo de `DB_PASSWORD_FILE` (R12)."""

import os

from alembic import context
from sqlalchemy import create_engine

from app.config import load_database_settings
from app.models import Base

url = load_database_settings(os.environ).database_url

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
