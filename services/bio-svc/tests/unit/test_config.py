import base64
import os
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from support import PLAIN_VARS, SECRET_VARS, make_env, public_pem

SERVICE = Path(__file__).parents[2]


@pytest.fixture
def env(tmp_path):
    return make_env(tmp_path)


def _rejects(env, name):
    from app.config import ConfigError, load_settings

    with pytest.raises(ConfigError, match=name) as error:
        load_settings(env)
    return str(error.value)


def test_r12_complete_configuration_keeps_secrets_out_of_repr(env):
    from app.config import load_settings

    settings = load_settings(env)

    assert settings.db_password == "fictitious-password"
    assert len(settings.template_key) == 32
    assert len(settings.jwt_public_keys) == 1
    assert len(settings.suppression_public_keys) == 1
    assert settings.tau == 0.5
    assert "fictitious-password" not in repr(settings)
    assert repr(settings.template_key) not in repr(settings)
    assert "tau" not in repr(settings)


@pytest.mark.parametrize("name", SECRET_VARS + PLAIN_VARS)
def test_r12_missing_mandatory_variable(env, name):
    del env[name]

    _rejects(env, name)


@pytest.mark.parametrize("name", SECRET_VARS)
@pytest.mark.parametrize("content", [None, b"", b"\n"], ids=["absent", "empty", "blank"])
def test_r12_absent_or_empty_secret(env, tmp_path, name, content):
    path = tmp_path / "other"
    if content is not None:
        path.write_bytes(content)
    env[name] = str(path)

    _rejects(env, name)


@pytest.mark.parametrize("value", ["", "abc", "0", "1", "-0.1", "1.5", "nan", "inf", "0,5"])
def test_r12_tau_outside_open_unit_interval(env, value):
    env["BIO_UMBRAL_TAU"] = value

    _rejects(env, "BIO_UMBRAL_TAU")


def test_r12_tau_comes_from_the_environment(env):
    from app.config import load_settings

    env["BIO_UMBRAL_TAU"] = "0.31"

    assert load_settings(env).tau == 0.31


THRESHOLDS = {
    "BIO_UMBRAL_CARA": "face",
    "BIO_UMBRAL_CELULAR": "phone",
    "BIO_UMBRAL_GIRO_GRADOS": "turn_degrees",
    "BIO_UMBRAL_PARPADEO": "blink",
    "BIO_UMBRAL_PARPADEO_SUBIDA": "blink_rise",
    "BIO_UMBRAL_SONRISA": "smile",
    "BIO_UMBRAL_PAD": "liveness",
}


def test_r12_control_thresholds_default_to_the_approved_values(env):
    from app.config import ControlThresholds, load_settings

    assert load_settings(env).thresholds == ControlThresholds(
        face=0.5, phone=0.5, turn_degrees=20.0, blink=0.4, blink_rise=0.2, smile=0.4, liveness=0.5
    )


@pytest.mark.parametrize(("name", "field"), THRESHOLDS.items())
def test_r12_each_control_threshold_can_be_set(env, name, field):
    from app.config import load_settings

    env[name] = "0.7"

    assert getattr(load_settings(env).thresholds, field) == 0.7


@pytest.mark.parametrize("name", THRESHOLDS)
@pytest.mark.parametrize("value", ["", "abc", "0", "-0.1", "nan", "inf", "0,5"])
def test_r12_an_invalid_control_threshold_stops_the_start(env, name, value):
    env[name] = value

    _rejects(env, name)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("BIO_UMBRAL_CARA", "1"),
        ("BIO_UMBRAL_CELULAR", "1"),
        ("BIO_UMBRAL_PARPADEO", "1"),
        ("BIO_UMBRAL_PARPADEO_SUBIDA", "1"),
        ("BIO_UMBRAL_SONRISA", "1"),
        ("BIO_UMBRAL_GIRO_GRADOS", "90"),
    ],
)
def test_r12_a_control_threshold_out_of_range_stops_the_start(env, name, value):
    env[name] = value

    _rejects(env, name)


@pytest.mark.parametrize(
    "content",
    [
        b"this-is-not-base64-but-it-is-secret!",
        base64.b64encode(os.urandom(16)),
        base64.b64encode(os.urandom(33)),
    ],
    ids=["not_base64", "128_bits", "264_bits"],
)
def test_r8_template_key_must_be_256_bits_in_base64(env, tmp_path, content):
    path = tmp_path / "bad_key"
    path.write_bytes(content)
    env["TEMPLATE_KEY_FILE"] = str(path)

    assert content.decode() not in _rejects(env, "TEMPLATE_KEY_FILE")


def _private_pem():
    return ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def _foreign_block():
    return b"-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"


def _rsa_public_pem():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )


@pytest.mark.parametrize(
    "make",
    [
        lambda: b"not-a-pem",
        _private_pem,
        _rsa_public_pem,
        lambda: public_pem(ec.SECP384R1()),
        lambda: public_pem() + _rsa_public_pem(),
        lambda: _private_pem() + public_pem(),
        lambda: public_pem() + _private_pem(),
        lambda: public_pem() + _foreign_block(),
    ],
    ids=[
        "garbage",
        "private_key",
        "rsa",
        "p384",
        "one_of_two_invalid",
        "private_then_public",
        "public_then_private",
        "public_and_certificate",
    ],
)
def test_r12_jwt_public_key_must_be_ec_p256(env, tmp_path, make):
    path = tmp_path / "bad_pem"
    path.write_bytes(make())
    env["JWT_PUBLIC_KEY_FILE"] = str(path)

    _rejects(env, "JWT_PUBLIC_KEY_FILE")


def test_r12_jwt_public_key_file_may_hold_two_keys_during_rotation(env, tmp_path):
    from app.config import load_settings

    path = tmp_path / "rotation"
    path.write_bytes(public_pem() + public_pem())
    env["JWT_PUBLIC_KEY_FILE"] = str(path)

    assert len(load_settings(env).jwt_public_keys) == 2


def test_r12_migration_needs_only_database_variables(env):
    from app.config import load_database_settings

    database = {k: v for k, v in env.items() if k.startswith("DB_")}

    assert load_database_settings(database).db_name == "bio"


def test_r12_startup_refuses_a_private_key_in_the_public_key_file_and_names_the_variable(
    env, tmp_path
):
    path = tmp_path / "mixed"
    path.write_bytes(public_pem() + _private_pem())
    env["JWT_PUBLIC_KEY_FILE"] = str(path)

    result = subprocess.run(
        [sys.executable, "-c", "from app.main import build_app; build_app()"],
        cwd=SERVICE,
        env={**env, "PYTHONPATH": ":".join(sys.path), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "JWT_PUBLIC_KEY_FILE" in result.stderr
    assert "PRIVATE KEY" not in result.stderr


@pytest.mark.parametrize("name", ["DB_HOST", "BIO_UMBRAL_TAU"])
def test_r12_startup_exits_non_zero_and_names_the_variable(env, name):
    del env[name]

    result = subprocess.run(
        [sys.executable, "-c", "from app.main import build_app; build_app()"],
        cwd=SERVICE,
        env={**env, "PYTHONPATH": ":".join(sys.path), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert name in result.stderr
    assert "fictitious-password" not in result.stderr


def test_tok_018_the_suppression_key_must_be_a_public_key(tmp_path):
    """[TOK-018] R12: the signing key of `auth-svc` never belongs in `bio-svc`."""
    env = make_env(tmp_path)
    path = tmp_path / "signing.pem"
    path.write_bytes(
        ec.generate_private_key(ec.SECP256R1()).private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    env["SUPRESION_PUBLIC_KEY_FILE"] = str(path)

    _rejects(env, "SUPRESION_PUBLIC_KEY_FILE")
