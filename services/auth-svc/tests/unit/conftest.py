import uuid

import pytest
from support import EMAIL, KID, NOW, PASSWORD, FakeBio, FakeRepository, ec_key, internal_token


@pytest.fixture
def signing_key():
    return ec_key()


@pytest.fixture
def repository():
    return FakeRepository()


@pytest.fixture
def verifier():
    from app.passwords import PasswordVerifier

    return PasswordVerifier()


@pytest.fixture
def assertion_key():
    return ec_key()


@pytest.fixture
def bio():
    return FakeBio()


@pytest.fixture
def client(repository, signing_key, verifier, assertion_key, bio):
    from fastapi.testclient import TestClient

    from app.main import create_app

    public_keys = {KID: signing_key.public_key()}
    return TestClient(
        create_app(
            repository=repository,
            key_resolver=public_keys.get,
            verifier=verifier,
            assertion_key=assertion_key,
            bio_client=bio,
            clock=lambda: NOW,
        )
    )


@pytest.fixture
def add_account(repository, verifier):
    def add(email=EMAIL, password=PASSWORD, **fields):
        from app.login import Account

        values = {
            "user_id": uuid.uuid4(),
            "password_hash": verifier.hash(password),
            "active": True,
            "face_enrolled": True,
            "biometrics_disabled": False,
            "consent_active": True,
        }
        values.update(fields)
        account = Account(**values)
        repository.accounts[email] = account
        return account

    return add


@pytest.fixture
def login(client, signing_key):
    def call(email=EMAIL, password=PASSWORD, token=None):
        token = token if token is not None else internal_token(signing_key)
        return client.post(
            "/password",
            json={"email": email, "password": password, "ip": "203.0.113.7"},
            headers={"Authorization": f"Bearer {token}", "X-Request-Id": str(uuid.uuid4())},
        )

    return call
