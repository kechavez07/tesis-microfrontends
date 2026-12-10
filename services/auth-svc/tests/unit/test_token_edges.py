import json
import time
import uuid

import jwt
import pytest
from support import KID, ec_key, internal_token


def test_tok_003_cada_rechazo_queda_en_auditoria(client, repository, signing_key):
    """[TOK-003] Contrato del token: evento en `auditoria` con `correlation_id`."""
    request_id = uuid.uuid4()

    client.post(
        "/password",
        json={"email": "ana@universidad.test", "password": "x", "ip": "203.0.113.7"},
        headers={
            "Authorization": f"Bearer {internal_token(signing_key, aud='bio-svc')}",
            "X-Request-Id": str(request_id),
        },
    )

    assert repository.audit == [(request_id, "TOKEN_INTERNO", "POST /password", "RECHAZADO")]


def test_tok_005_un_iat_futuro_se_rechaza(login, add_account, signing_key):
    """[TOK-005] No se puede alargar la vida adelantando `iat`."""
    add_account()
    future = int(time.time()) + 3600
    token = internal_token(signing_key, iat=future, exp=future + 60)

    assert login(token=token).status_code == 401


@pytest.mark.parametrize("claim", ["exp", "iat"])
def test_tok_005_un_tiempo_como_texto_se_rechaza(
    login, add_account, signing_key, repository, claim
):
    """[TOK-005] Fallo cerrado con 401 y auditoría, no con un error interno."""
    add_account()
    now = int(time.time())
    times = {"iat": now, "exp": now + 60}
    times[claim] = str(times[claim])

    response = login(token=internal_token(signing_key, **times))

    assert response.status_code == 401
    assert len(repository.audit) == 1


def test_tok_006_tras_el_intervalo_se_vuelve_a_descargar():
    """[TOK-006] Una clave rotada se recoge sin reiniciar."""
    from app.internal_token import JwksCache

    now = [0.0]
    published = {}
    cache = JwksCache(lambda: dict(published), clock=lambda: now[0])
    key = ec_key().public_key()

    assert cache.get(KID) is None
    published[KID] = key
    now[0] += 60

    assert cache.get(KID) is key


def test_tok_006_si_la_descarga_falla_se_rechaza_sin_perder_la_cache():
    """[TOK-006] Fallo cerrado ante un `kid` desconocido."""
    from app.internal_token import JwksCache

    now = [0.0]
    key = ec_key().public_key()
    answers = [{KID: key}]

    def fetch():
        if not answers:
            raise OSError("bff no responde")
        return answers.pop()

    cache = JwksCache(fetch, clock=lambda: now[0])
    cache.get(KID)
    now[0] += 60

    assert cache.get("otro") is None
    assert cache.get(KID) is key


def test_tok_004_del_jwks_solo_se_aceptan_claves_ec_p256():
    """[TOK-004] Una clave simétrica o RSA publicada no sirve para validar."""
    from app.internal_token import parse_jwks

    public = ec_key().public_key()
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(public))
    document = {
        "keys": [
            {**jwk, "kid": "buena"},
            {"kty": "oct", "kid": "simetrica", "k": "c2VjcmV0bw"},
            {**jwk, "crv": "P-384", "kid": "otra-curva"},
        ]
    }

    keys = parse_jwks(document)

    assert list(keys) == ["buena"]
    assert keys["buena"].public_numbers() == public.public_numbers()
