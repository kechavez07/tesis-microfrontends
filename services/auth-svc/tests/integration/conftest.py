import os

import pytest
from sqlalchemy import create_engine

from app.config import load_database_settings


@pytest.fixture(scope="session")
def engine():
    engine = create_engine(load_database_settings(os.environ).database_url)
    yield engine
    engine.dispose()
