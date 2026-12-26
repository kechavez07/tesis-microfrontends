"""Aserción hacia el `bff` (ADR-0012). La emiten las rutas del segundo factor (#65, #70)."""

import uuid

import jwt
import pytest
from support import ec_key


@pytest.mark.parametrize("factor", ["otp", "face"])
def test_adr_0012_formato_de_la_asercion(factor):
    from app.assertion import sign_assertion

    key = ec_key()
    user_id = uuid.uuid4()

    token = sign_assertion(
        key, sub=user_id, roles=["ESTUDIANTE"], amr=["pwd", factor], auth_time=1_700_000_000
    )

    header = jwt.get_unverified_header(token)
    claims = jwt.decode(token, key.public_key(), algorithms=["ES256"], audience="bff")
    assert header == {"alg": "ES256", "typ": "auth-assertion+jwt"}
    assert set(claims) == {"iss", "aud", "sub", "roles", "amr", "auth_time", "iat", "exp", "jti"}
    assert claims["iss"] == "auth-svc"
    assert claims["sub"] == str(user_id)
    assert claims["amr"] == ["pwd", factor]
    assert claims["auth_time"] == 1_700_000_000
    assert 0 < claims["exp"] - claims["iat"] <= 60


def test_adr_0012_cada_asercion_tiene_su_jti():
    from app.assertion import sign_assertion

    key = ec_key()
    tokens = [
        sign_assertion(key, sub=uuid.uuid4(), roles=[], amr=["pwd", "otp"], auth_time=1)
        for _ in range(2)
    ]

    jtis = {jwt.decode(t, options={"verify_signature": False})["jti"] for t in tokens}
    assert len(jtis) == 2


@pytest.mark.parametrize("amr", [[], ["pwd"], ["otp"], ["pwd", "sms"], ["pwd", "otp", "face"]])
def test_aut_002_no_se_firma_una_asercion_sin_dos_factores(amr):
    """[AUT-002] La contraseña sola nunca produce una credencial."""
    from app.assertion import sign_assertion

    with pytest.raises(ValueError):
        sign_assertion(ec_key(), sub=uuid.uuid4(), roles=[], amr=amr, auth_time=1)
