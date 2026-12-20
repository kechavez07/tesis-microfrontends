import pytest
from support import ec_key, private_pem

SECRET_VARS = (
    "DB_PASSWORD_FILE",
    "TOTP_KEY_FILE",
    "SMTP_PASSWORD_FILE",
    "AUTH_ASSERTION_SIGNING_KEY_FILE",
)
PLAIN_VARS = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "BFF_JWKS_URL")


@pytest.fixture
def env(tmp_path):
    values = {
        "DB_HOST": "localhost",
        "DB_PORT": "5432",
        "DB_NAME": "auth",
        "DB_USER": "auth",
        "BFF_JWKS_URL": "http://bff:3000/internal/jwks.json",
    }
    for name in SECRET_VARS:
        path = tmp_path / name.lower()
        content = (
            private_pem(ec_key())
            if name == "AUTH_ASSERTION_SIGNING_KEY_FILE"
            else b"valor-ficticio\n"
        )
        path.write_bytes(content)
        values[name] = str(path)
    return values


def test_r12_configuracion_completa(env):
    from app.config import load_settings

    settings = load_settings(env)

    assert settings.db_password == "valor-ficticio"
    assert settings.smtp_password == "valor-ficticio"
    assert "valor-ficticio" not in repr(settings)


@pytest.mark.parametrize("name", SECRET_VARS + PLAIN_VARS)
def test_r12_falta_una_variable_obligatoria(env, name):
    from app.config import ConfigError, load_settings

    del env[name]

    with pytest.raises(ConfigError, match=name):
        load_settings(env)


@pytest.mark.parametrize("name", SECRET_VARS)
@pytest.mark.parametrize("content", [None, b"", b"\n"], ids=["inexistente", "vacio", "en_blanco"])
def test_r12_secreto_inexistente_o_vacio(env, tmp_path, name, content):
    from app.config import ConfigError, load_settings

    path = tmp_path / "otro"
    if content is not None:
        path.write_bytes(content)
    env[name] = str(path)

    with pytest.raises(ConfigError, match=name):
        load_settings(env)


def test_r12_la_clave_de_la_asercion_debe_ser_ec_p256(env, tmp_path):
    from app.config import ConfigError, load_settings

    path = tmp_path / "mala"
    path.write_text("no-es-un-pem-pero-es-secreto")
    env["AUTH_ASSERTION_SIGNING_KEY_FILE"] = str(path)

    with pytest.raises(ConfigError, match="AUTH_ASSERTION_SIGNING_KEY_FILE") as error:
        load_settings(env)

    assert "no-es-un-pem" not in str(error.value)


@pytest.mark.parametrize(("value", "expected"), [(None, 4), ("1", 1), ("3", 3), ("16", 16)])
def test_r12_concurrencia_de_argon2_configurable(env, monkeypatch, value, expected):
    from app.config import load_settings

    monkeypatch.setattr("os.cpu_count", lambda: 6)
    if value is not None:
        env["ARGON2_CONCURRENCIA"] = value

    assert load_settings(env).argon2_concurrency == expected


@pytest.mark.parametrize("value", ["", "0", "-1", "17", "1000", "2.5", "muchas", "²"])
def test_r12_concurrencia_de_argon2_invalida_impide_arrancar(env, value):
    from app.config import ConfigError, load_settings

    env["ARGON2_CONCURRENCIA"] = value

    with pytest.raises(ConfigError, match="ARGON2_CONCURRENCIA"):
        load_settings(env)


def test_r12_el_arranque_aplica_la_concurrencia_de_argon2(env, monkeypatch):
    from app import main

    captured = {}
    monkeypatch.setattr(main.os, "environ", {**env, "ARGON2_CONCURRENCIA": "3"})
    monkeypatch.setattr(main, "create_app", lambda **kwargs: captured.update(kwargs))

    main.build_app()

    assert captured["verifier"].concurrency == 3


def test_r12_el_log_de_arranque_nombra_la_concurrencia_fuera_de_rango(env):
    import subprocess
    import sys
    from pathlib import Path

    result = subprocess.run(
        [sys.executable, "-c", "from app.main import build_app; build_app()"],
        cwd=Path(__file__).parents[2],
        env={**env, "ARGON2_CONCURRENCIA": "17", "PYTHONPATH": ":".join(sys.path)},
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "ARGON2_CONCURRENCIA debe ser un entero entre 1 y 16" in result.stderr


def test_r12_el_arranque_falla_sin_secretos():
    import subprocess
    import sys
    from pathlib import Path

    result = subprocess.run(
        [sys.executable, "-c", "from app.main import build_app; build_app()"],
        cwd=Path(__file__).parents[2],
        env={"PYTHONPATH": ":".join(sys.path)},
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "DB_HOST" in result.stderr


def test_bio_025_la_url_de_bio_svc_es_opcional_y_por_defecto_la_del_contrato(env):
    """[BIO-025] Sin `BIO_SVC_URL`, `http://bio-svc:8000` (`contracts/openapi/auth-bio.yaml`)."""
    from app.config import load_settings

    assert load_settings(env).bio_svc_url == "http://bio-svc:8000"
    assert load_settings({**env, "BIO_SVC_URL": "https://bio:9000"}).bio_svc_url == (
        "https://bio:9000"
    )


@pytest.mark.parametrize("value", ["", "bio-svc:8000", "ftp://bio-svc", "file:///tmp/x"])
def test_bio_025_una_url_de_bio_svc_que_no_es_http_no_arranca(env, value):
    """[BIO-025] Fallo cerrado, nombrando la variable."""
    from app.config import ConfigError, load_settings

    with pytest.raises(ConfigError, match="BIO_SVC_URL"):
        load_settings({**env, "BIO_SVC_URL": value})


def test_bio_025_el_arranque_entrega_la_url_de_bio_svc_al_cliente(env, monkeypatch):
    """[BIO-025] `build_app` crea el cliente HTTP con la URL configurada."""
    from app import main

    captured = {}
    monkeypatch.setattr(main.os, "environ", {**env, "BIO_SVC_URL": "http://bio:9000"})
    monkeypatch.setattr(main, "create_app", lambda **kwargs: captured.update(kwargs))

    main.build_app()

    assert captured["bio_client"]._base_url == "http://bio:9000"
