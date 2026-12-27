"""Un hash almacenado que Argon2 no puede usar cuesta lo mismo que uno válido."""

import pytest
from argon2 import PasswordHasher


class SpyHasher:
    def __init__(self):
        self.real = PasswordHasher()
        self.verified = []

    def verify(self, password_hash, password):
        self.verified.append(password_hash)
        return self.real.verify(password_hash, password)


@pytest.mark.parametrize(
    "stored",
    ["no-es-un-hash", "", "$1$abc$def", "$argon2id$basura", "$argon2id$ñ", "contraseña"],
    ids=["texto", "vacio", "otro_algoritmo", "argon2_corrupto", "argon2_no_ascii", "no_ascii"],
)
def test_aut_005_un_hash_inservible_verifica_contra_el_ficticio(verifier, stored):
    """[AUT-005] Sin esto respondería al instante y se distinguiría."""
    verifier._hasher = spy = SpyHasher()

    assert verifier.verify(stored, "cualquiera") is False
    assert spy.verified == [stored, verifier.dummy_hash]


def test_aut_005_una_contrasena_incorrecta_no_verifica_dos_veces(verifier):
    """[AUT-005] Con un hash válido el coste ya está pagado."""
    stored = verifier.hash("correcta")
    verifier._hasher = spy = SpyHasher()

    assert verifier.verify(stored, "incorrecta") is False
    assert spy.verified == [stored]
