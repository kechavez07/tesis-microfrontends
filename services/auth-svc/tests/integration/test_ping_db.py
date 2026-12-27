"""El plazo de sentencia es solo de la conexión del ping."""

import os

from sqlalchemy import text


def test_r14_solo_el_ping_tiene_statement_timeout():
    from app.config import load_database_settings
    from app.repository import build_repository

    repository = build_repository(load_database_settings(os.environ).database_url)

    repository.ping()
    timeouts = []
    for engine in (repository._ping_engine, repository._engine):
        with engine.connect() as connection:
            timeouts.append(connection.execute(text("SHOW statement_timeout")).scalar_one())
        engine.dispose()

    assert timeouts == ["2s", "0"]
