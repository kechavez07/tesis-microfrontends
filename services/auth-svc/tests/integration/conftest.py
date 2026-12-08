import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import URL


@pytest.fixture(scope="session")
def engine():
    url = URL.create(
        "postgresql+psycopg",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        database=os.environ["DB_NAME"],
    )
    engine = create_engine(url)
    yield engine
    engine.dispose()
