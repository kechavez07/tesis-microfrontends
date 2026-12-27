"""`auditoria` es solo inserción, también frente al dueño de la tabla."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


@pytest.mark.parametrize(
    "statement",
    ["UPDATE auditoria SET resultado = 'OK'", "DELETE FROM auditoria", "TRUNCATE auditoria"],
)
def test_auditoria_solo_insercion(engine, statement):
    from app.repository import SqlRepository

    SqlRepository(engine).record_audit(
        correlation_id=uuid.uuid4(), action="PRUEBA", resource="POST /password", result="OK"
    )

    with pytest.raises(DBAPIError), engine.begin() as connection:
        connection.execute(text(statement))
