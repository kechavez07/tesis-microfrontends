"""Primer ingreso de extremo a extremo por HTTP contra PostgreSQL real (AUT, BIO)."""

import base64
import uuid
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from support import EMAIL, KID, NOW, PASSWORD, FakeBio, ec_key, internal_token, totp_code

from app.main import create_app
from app.passwords import PasswordVerifier
from app.repository import SqlRepository
from app.totp_cipher import TotpCipher

IP = "203.0.113.7"
NEW_PASSWORD = "contraseña-nueva-de-prueba"  # noqa: S105
TOKEN_BIO = "token-bio-ficticio"  # noqa: S105


@pytest.fixture
def world(engine):
    key, assertion_key, bio = ec_key(), ec_key(), FakeBio()
    repository = SqlRepository(engine, totp_cipher=TotpCipher("material-ficticio", key_id="k1"))
    client = TestClient(
        create_app(
            repository=repository,
            key_resolver={KID: key.public_key()}.get,
            assertion_key=assertion_key,
            bio_client=bio,
            clock=lambda: NOW,
        )
    )
    return client, key, assertion_key, bio


def test_primer_ingreso_completo_y_revocacion_del_consentimiento(engine, make_user, world):
    """[AUT-016] [AUT-020] [AUT-021] [AUT-023] [BIO-024] [BIO-025] Recorrido de punta a punta."""
    client, key, assertion_key, bio = world
    user_id, email = make_user(must_change=True)

    def call(method, path, token, **kwargs):
        headers = {"Authorization": f"Bearer {token}", "X-Request-Id": str(uuid.uuid4())}
        headers |= kwargs.pop("headers", {})
        return client.request(method, path, headers=headers, **kwargs)

    # 1. Primer factor: la contraseña temporal pide cambiarla.
    login = call(
        "POST",
        "/password",
        internal_token(key),
        json={"email": email, "password": PASSWORD, "ip": IP},
    )
    assert (login.status_code, login.json()["siguiente_factor"]) == (200, "CAMBIO_PASSWORD")
    session_id = login.json()["sesion_ref"]
    pre = internal_token(key, sub=str(user_id))

    # 2. Cambio de contraseña (AUT-016).
    change = call(
        "POST",
        "/password/cambio",
        pre,
        json={
            "sesion_ref": session_id,
            "password_actual": PASSWORD,
            "password_nueva": NEW_PASSWORD,
            "ip": IP,
        },
    )
    assert (change.status_code, change.json()) == (200, {"siguiente_factor": "CONFIGURAR_TOTP"})
    with engine.connect() as connection:
        credential = connection.execute(
            text("SELECT hash, debe_cambiar FROM credencial_password WHERE usuario_id = :u"),
            {"u": user_id},
        ).one()
    assert PasswordVerifier().verify(credential.hash, NEW_PASSWORD)
    assert credential.debe_cambiar is False

    # 3. Secreto provisional (AUT-020) y confirmación (AUT-021).
    config = call("POST", "/totp/configuracion", pre, json={"sesion_ref": session_id})
    assert config.status_code == 200
    encoded = parse_qs(urlparse(config.json()["otpauth_uri"]).query)["secret"][0]
    secret = base64.b32decode(encoded + "=" * (-len(encoded) % 8))
    assert len(secret) * 8 >= 160
    confirm = call(
        "POST",
        "/totp/configuracion/confirmacion",
        pre,
        json={"sesion_ref": session_id, "codigo": totp_code(secret), "ip": IP},
    )
    assert confirm.status_code == 200
    claims = jwt.decode(
        confirm.json()["asercion"], assertion_key.public_key(), ["ES256"], audience="bff"
    )
    assert (claims["sub"], claims["amr"]) == (str(user_id), ["pwd", "otp"])
    with engine.connect() as connection:
        state = connection.execute(
            text("SELECT estado::text, amr FROM sesion WHERE id = :id"), {"id": session_id}
        ).one()
    assert (state[0], state[1]) == ("PENDIENTE_ENROLAMIENTO", ["pwd", "otp"])

    # 4. Condiciones y consentimiento (BIO-024); sin rostro sigue pidiendo enrolamiento (AUT-023).
    session_token = internal_token(key, sub=str(user_id), roles=["ESTUDIANTE"], amr=["pwd", "otp"])
    conditions = call("GET", "/condiciones/vigente", session_token)
    assert conditions.status_code == 200
    accept = call(
        "POST",
        "/consentimiento",
        session_token,
        json={"sesion_ref": session_id, "version": conditions.json()["version"], "ip": IP},
    )
    assert accept.status_code == 204
    profile = call("GET", "/perfil", session_token)
    assert profile.json()["enrolamiento_requerido"] is True  # falta el rostro

    # 5. Enrolado (lo hace `POST /face/enroll`, fuera de este issue): la sesión pasa a ACTIVA.
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO estado_bloqueo (usuario_id, rostro_enrolado) VALUES (:u, true) "
                "ON CONFLICT (usuario_id) DO UPDATE SET rostro_enrolado = true"
            ),
            {"u": user_id},
        )
        connection.execute(
            text("UPDATE sesion SET estado = 'ACTIVA' WHERE id = :id"), {"id": session_id}
        )
    assert call("GET", "/perfil", session_token).json()["enrolamiento_requerido"] is False

    # 6. Revocación (BIO-025): todo se cierra, `bio-svc` recibe el borrado con el token reenviado.
    revoke = call(
        "POST",
        "/consentimiento/revocacion",
        session_token,
        json={"sesion_ref": session_id, "ip": IP},
        headers={"X-Token-Bio": TOKEN_BIO},
    )
    assert revoke.status_code == 204
    assert [(c["user_id"], c["token"]) for c in bio.calls] == [(user_id, TOKEN_BIO)]
    with engine.connect() as connection:
        consent = connection.execute(
            text(
                "SELECT revocado_en, suprimida_en FROM consentimiento_biometrico "
                "WHERE usuario_id = :u"
            ),
            {"u": user_id},
        ).one()
        sessions = connection.execute(
            text("SELECT estado::text, motivo_revocacion FROM sesion WHERE usuario_id = :u"),
            {"u": user_id},
        ).all()
        face = connection.execute(
            text("SELECT rostro_enrolado FROM estado_bloqueo WHERE usuario_id = :u"), {"u": user_id}
        ).scalar_one()
    assert consent.revocado_en is not None
    assert consent.suprimida_en is not None
    assert face is False
    assert {tuple(s) for s in sessions} == {("REVOCADA", "REVOCACION_CONSENTIMIENTO")}
    assert bio.calls[0]["before"] == consent.revocado_en
    assert call("GET", "/perfil", session_token).json()["enrolamiento_requerido"] is True


def test_el_correo_del_login_llega_a_la_uri_del_totp(engine, make_user, world):
    """[AUT-020] La etiqueta de la URI es el correo del usuario."""
    client, key, _, _ = world
    user_id, email = make_user()
    assert email != EMAIL
    with engine.begin() as connection:
        session_id = uuid.uuid4()
        connection.execute(
            text(
                "INSERT INTO sesion (id, usuario_id, estado, ip) "
                "VALUES (:id, :u, 'PENDIENTE_CONFIG_TOTP', :ip)"
            ),
            {"id": session_id, "u": user_id, "ip": IP},
        )

    response = client.post(
        "/totp/configuracion",
        json={"sesion_ref": str(session_id)},
        headers={"Authorization": f"Bearer {internal_token(key, sub=str(user_id))}"},
    )

    assert response.status_code == 200
    assert urlparse(response.json()["otpauth_uri"]).path.endswith(email.replace("@", "%40"))
