"""Vectores de la RFC 6238 (apéndice B, HMAC-SHA1) y comparación en tiempo constante."""

import hmac

import pytest

SECRET = b"12345678901234567890"
# (instante, código de 8 dígitos de la RFC): el servicio usa 6, los últimos seis.
RFC_VECTORS = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
    (20000000000, "65353130"),
]


@pytest.mark.parametrize(("at", "rfc_code"), RFC_VECTORS)
def test_aut_007_vectores_de_la_rfc_6238(at, rfc_code):
    """[AUT-007] El código de la RFC para ese instante coincide con el paso `at // 30`."""
    from app.totp import matching_step

    assert matching_step(SECRET, rfc_code[-6:], at) == at // 30


def test_aut_007_devuelve_el_paso_que_coincide_dentro_de_la_ventana():
    """[AUT-007] El paso (no un booleano) permite el anti-replay: N-1, N y N+1; N±2 no."""
    from app.totp import matching_step

    at = 1111111109
    step = at // 30
    codes = {offset: _code(step + offset) for offset in (-2, -1, 0, 1, 2)}

    assert matching_step(SECRET, codes[-1], at) == step - 1
    assert matching_step(SECRET, codes[0], at) == step
    assert matching_step(SECRET, codes[1], at) == step + 1
    assert matching_step(SECRET, codes[-2], at) is None
    assert matching_step(SECRET, codes[2], at) is None


def test_aut_007_compara_los_tres_candidatos_con_compare_digest(monkeypatch):
    """[AUT-007] Sin salir antes al acertar: tres comparaciones en tiempo constante."""
    from app.totp import matching_step

    calls = []
    real = hmac.compare_digest

    def spy(a, b):
        calls.append((a, b))
        return real(a, b)

    monkeypatch.setattr(hmac, "compare_digest", spy)
    at = 1111111109

    assert matching_step(SECRET, _code(at // 30), at) == at // 30
    assert len(calls) == 3
    calls.clear()
    assert matching_step(SECRET, "000000" if _code(at // 30) != "000000" else "111111", at) is None
    assert len(calls) == 3


@pytest.mark.parametrize("code", ["", "12345", "1234567", "abcdef", "12345é", "１２３４５６"])
def test_aut_007_un_codigo_mal_formado_no_coincide_y_no_lanza(code):
    """[AUT-007] Triangula: `compare_digest` lanza con texto no ASCII; aquí solo devuelve None."""
    from app.totp import matching_step

    assert matching_step(SECRET, code, 1111111109) is None


def _code(step):
    import struct

    digest = hmac.new(SECRET, struct.pack(">Q", step), "sha1").digest()
    start = digest[-1] & 0x0F
    return f"{(struct.unpack('>I', digest[start : start + 4])[0] & 0x7FFFFFFF) % 10**6:06d}"
