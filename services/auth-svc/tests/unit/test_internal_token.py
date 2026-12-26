import base64
import hashlib
import hmac
import json
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from support import KID, ec_key, internal_token


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _assert_rejected(response, repository):
    assert response.status_code == 401
    assert response.json() == {"error": "no_autorizado"}
    assert repository.sessions == []


def test_tok_016_sub_bff_se_acepta_en_password(login, add_account):
    """El token de la llamada de contraseña.

    TOK-016 va sin corchetes hasta que se archive `huecos-spec-tabla-pr2`: la trazabilidad
    solo lee `openspec/specs/`.
    """
    add_account()

    assert login().status_code == 200


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "bio-svc"},
        {"aud": ["auth-svc", "bio-svc"]},
        {"iss": "https://otro.internal"},
        {"sub": str(uuid.uuid4())},
        {"roles": ["ADMIN"]},
        {"amr": ["pwd", "otp"]},
        {"typ": "auth-assertion+jwt"},
        {"lifetime": 301},
        {"kid": "desconocido"},
        {"jti": None},
    ],
    ids=str,
)
def test_tok_003_token_con_un_dato_incorrecto_se_rechaza(
    login, add_account, signing_key, repository, overrides
):
    """[TOK-003] Todo el contrato del token interno, con fallo cerrado."""
    add_account()

    _assert_rejected(login(token=internal_token(signing_key, **overrides)), repository)


def test_tok_005_token_expirado_se_rechaza(login, add_account, signing_key, repository):
    """[TOK-005] Más allá de la tolerancia de 30 s."""
    add_account()
    token = internal_token(signing_key, iat=1_000_000, exp=1_000_060)

    _assert_rejected(login(token=token), repository)


def test_tok_004_alg_none_y_hs256_se_rechazan(login, add_account, signing_key, repository):
    """[TOK-004] Incluye HS256 firmado con la clave pública como secreto."""
    add_account()
    claims = jwt.decode(internal_token(signing_key), options={"verify_signature": False})
    headers = {"typ": "at+jwt", "kid": KID}
    unsigned = jwt.encode(claims, None, algorithm="none", headers=headers)
    der = signing_key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    # PyJWT se niega a fabricarlo; se arma a mano, como lo haría un atacante.
    signed = ".".join(
        _b64(json.dumps(part).encode()) for part in ({**headers, "alg": "HS256"}, claims)
    )
    symmetric = f"{signed}.{_b64(hmac.new(der, signed.encode(), hashlib.sha256).digest())}"

    _assert_rejected(login(token=unsigned), repository)
    _assert_rejected(login(token=symmetric), repository)


def test_tok_004_firma_de_otra_clave_se_rechaza(login, add_account, repository):
    """[TOK-004] Firma que no corresponde al `kid`."""
    add_account()

    _assert_rejected(login(token=internal_token(ec_key())), repository)


def test_tok_007_la_identidad_por_cabeceras_se_ignora(client, repository):
    """[TOK-007] Sin token válido no hay acceso."""
    response = client.post(
        "/password",
        json={"email": "ana@universidad.test", "password": "x", "ip": "203.0.113.7"},
        headers={"X-User-Id": str(uuid.uuid4())},
    )

    _assert_rejected(response, repository)


def test_tok_006_un_kid_desconocido_descarga_el_jwks_una_vez():
    """[TOK-006] Una descarga por `kid` desconocido, con límite de frecuencia."""
    from app.internal_token import JwksCache

    key = ec_key().public_key()
    downloads = []

    def fetch():
        downloads.append(1)
        return {KID: key}

    cache = JwksCache(fetch)

    assert cache.get(KID) is key
    assert cache.get(KID) is key
    assert len(downloads) == 1
    assert cache.get("desconocido") is None
    assert cache.get("desconocido") is None
    assert len(downloads) == 1
