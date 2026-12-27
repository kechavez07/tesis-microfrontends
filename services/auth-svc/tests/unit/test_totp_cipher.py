"""Cifrado del secreto TOTP en reposo (AES-256-GCM con `key_id`; R8, R11, R12)."""

import uuid

import pytest

SECRET = b"secreto-totp-ficticio-de-20-bytes"
USER = uuid.UUID("11111111-1111-4111-8111-111111111111")


@pytest.fixture
def cipher():
    from app.totp_cipher import TotpCipher

    return TotpCipher("material-de-clave-ficticio", key_id="k1")


def test_aut_020_el_secreto_cifrado_se_descifra_y_no_contiene_el_original(cipher):
    """[AUT-020] Ida y vuelta; el texto en claro no aparece en lo que se guarda."""
    blob = cipher.encrypt(SECRET, user_id=USER)

    assert SECRET not in blob
    assert cipher.decrypt(blob, user_id=USER, key_id="k1") == SECRET
    assert cipher.key_id == "k1"


def test_aut_020_dos_cifrados_del_mismo_secreto_son_distintos(cipher):
    """[AUT-020] Nonce aleatorio por cifrado."""
    assert cipher.encrypt(SECRET, user_id=USER) != cipher.encrypt(SECRET, user_id=USER)


def test_aut_020_el_cifrado_queda_ligado_al_usuario(cipher):
    """[AUT-020] Un secreto copiado a la fila de otro usuario no se descifra."""
    from app.totp_cipher import TotpCipherError

    blob = cipher.encrypt(SECRET, user_id=USER)

    with pytest.raises(TotpCipherError):
        cipher.decrypt(blob, user_id=uuid.uuid4(), key_id="k1")


@pytest.mark.parametrize(
    "mutate", [lambda b: b[:-1] + bytes([b[-1] ^ 1]), lambda b: b[:5], lambda b: b""]
)
def test_aut_020_un_cifrado_alterado_o_truncado_falla_cerrado(cipher, mutate):
    """[AUT-020] Triangula: GCM autentica; un blob roto no devuelve nada."""
    from app.totp_cipher import TotpCipherError

    blob = cipher.encrypt(SECRET, user_id=USER)

    with pytest.raises(TotpCipherError):
        cipher.decrypt(mutate(blob), user_id=USER, key_id="k1")


def test_aut_020_otra_clave_o_otro_key_id_no_descifran(cipher):
    """[AUT-020] Rotación: un `key_id` que el servicio no tiene falla cerrado."""
    from app.totp_cipher import TotpCipher, TotpCipherError

    blob = cipher.encrypt(SECRET, user_id=USER)

    with pytest.raises(TotpCipherError):
        TotpCipher("otro-material", key_id="k1").decrypt(blob, user_id=USER, key_id="k1")
    with pytest.raises(TotpCipherError):
        cipher.decrypt(blob, user_id=USER, key_id="k0")


def test_r11_el_secreto_descifrado_no_sale_en_el_repr():
    """[AUT-020] R11: ni un log accidental de `TotpState` lo imprime."""
    from app.second_factor import TotpState

    assert SECRET.decode() not in repr(TotpState(secret=SECRET, active=True, last_step=None))


def test_r11_el_error_no_revela_el_secreto_ni_el_material_de_clave(cipher):
    """[AUT-020] R11: el mensaje de error no lleva datos."""
    from app.totp_cipher import TotpCipherError

    blob = cipher.encrypt(SECRET, user_id=USER)

    with pytest.raises(TotpCipherError) as error:
        cipher.decrypt(blob[:-1], user_id=USER, key_id="k1")
    text = repr(error.value) + str(error.value)
    assert SECRET.decode() not in text and "material-de-clave-ficticio" not in text
