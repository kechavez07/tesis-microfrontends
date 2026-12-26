"""La ejecuta `bio-migrate`, nunca la app (R13). La contraseña solo de `DB_PASSWORD_FILE` (R12)."""

import os

from alembic import context
from sqlalchemy import create_engine

from app.config import load_database_settings

url = load_database_settings(os.environ).database_url

# Sin tablas de negocio en el andamio: no hay metadatos que comparar.
if context.is_offline_mode():
    context.configure(url=url, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
