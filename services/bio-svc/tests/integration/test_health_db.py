"""The app starts against the CI database. Database variables come from the environment."""

import os

from support import make_env


def test_r12_health_is_ok_against_the_real_database(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import build_app

    env = make_env(tmp_path)
    for name in ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD_FILE"):
        env[name] = os.environ[name]
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    response = TestClient(build_app()).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
