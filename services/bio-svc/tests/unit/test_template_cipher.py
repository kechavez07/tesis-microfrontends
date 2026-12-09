"""Template encryption (R8). The "embeddings" are synthetic NumPy arrays made here."""

import dataclasses
import json
import os
import uuid

import numpy as np
import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

VERSION = "synthetic-model-1"
USER_A = uuid.UUID("11111111-1111-4111-8111-111111111111")
USER_B = uuid.UUID("22222222-2222-4222-8222-222222222222")
CID = uuid.UUID("33333333-3333-4333-8333-333333333333")


@pytest.fixture
def key():
    return os.urandom(32)


@pytest.fixture
def cipher(key):
    from app.crypto import TemplateCipher

    return TemplateCipher(key, key_id="k1")


@pytest.fixture
def embedding():
    return np.random.default_rng(7).random(512, dtype=np.float32).tobytes()


def test_bio_016_aad_of_another_user_fails_and_is_logged(cipher, embedding, capsys):
    """[BIO-016] A template of user A cannot be decrypted with the AAD of user B."""
    from app.crypto import TemplateDecryptionError

    template = cipher.encrypt(embedding, usuario_ref=USER_A, version_modelo=VERSION)
    correlation_id = uuid.uuid4()

    with pytest.raises(TemplateDecryptionError):
        cipher.decrypt(
            template, usuario_ref=USER_B, version_modelo=VERSION, correlation_id=correlation_id
        )

    out = capsys.readouterr().out
    record = json.loads(out)
    assert record["event"] == "template_decrypt_failed"
    assert record["correlation_id"] == str(correlation_id)
    assert set(record) == {"ts", "service", "event", "correlation_id"}


def test_bio_016_aad_of_another_model_version_fails(cipher, embedding):
    """[BIO-016] `version_modelo` is part of the AAD."""
    from app.crypto import TemplateDecryptionError

    template = cipher.encrypt(embedding, usuario_ref=USER_A, version_modelo=VERSION)

    with pytest.raises(TemplateDecryptionError):
        cipher.decrypt(
            template, usuario_ref=USER_A, version_modelo="synthetic-model-2", correlation_id=CID
        )


def test_bio_016_aad_is_exactly_user_then_model_version(cipher, key, embedding):
    """[BIO-016] AAD = `usuario_ref‖version_modelo`, checked with AESGCM directly."""
    template = cipher.encrypt(embedding, usuario_ref=USER_A, version_modelo=VERSION)
    aad = f"{USER_A}{VERSION}".encode()

    assert AESGCM(key).decrypt(template.iv, template.ciphertext, aad) == embedding


def test_bio_016_aad_uses_the_lowercase_canonical_uuid(cipher, key, embedding):
    """[BIO-016] The same user always yields the same AAD, however the UUID was written."""
    uppercase = uuid.UUID("AAAAAAAA-BBBB-4CCC-8DDD-EEEEEEEEEEEE")

    template = cipher.encrypt(embedding, usuario_ref=uppercase, version_modelo=VERSION)
    aad = f"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee{VERSION}".encode()

    assert AESGCM(key).decrypt(template.iv, template.ciphertext, aad) == embedding
    clear = cipher.decrypt(
        template, usuario_ref=uppercase, version_modelo=VERSION, correlation_id=CID
    )
    assert clear == embedding


def test_bio_016_correlation_id_is_mandatory_so_the_event_is_always_traceable(cipher, embedding):
    """[BIO-016] A decryption without `correlation_id` is a programming error, not a null log."""
    template = cipher.encrypt(embedding, usuario_ref=USER_A, version_modelo=VERSION)

    with pytest.raises(TypeError):
        cipher.decrypt(template, usuario_ref=USER_A, version_modelo=VERSION)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("iv", b""),
        ("iv", b"x" * 7),
        ("iv", b"x" * 11),
        ("iv", b"x" * 13),
        ("iv", b"x" * 129),
        ("ciphertext", b""),
        ("ciphertext", b"x" * 15),
    ],
)
def test_r8_malformed_template_fails_with_the_event_never_a_bare_value_error(
    cipher, embedding, capsys, field, value
):
    from app.crypto import TemplateDecryptionError

    template = cipher.encrypt(embedding, usuario_ref=USER_A, version_modelo=VERSION)
    capsys.readouterr()
    correlation_id = uuid.uuid4()

    with pytest.raises(TemplateDecryptionError):
        cipher.decrypt(
            dataclasses.replace(template, **{field: value}),
            usuario_ref=USER_A,
            version_modelo=VERSION,
            correlation_id=correlation_id,
        )

    record = json.loads(capsys.readouterr().out)
    assert record["event"] == "template_decrypt_failed"
    assert record["correlation_id"] == str(correlation_id)


def test_r8_round_trip_returns_the_same_bytes_and_stores_no_clear_text(cipher, embedding):
    template = cipher.encrypt(embedding, usuario_ref=USER_A, version_modelo=VERSION)

    assert template.key_id == "k1"
    assert len(template.ciphertext) == len(embedding) + 16
    assert embedding[:64] not in template.ciphertext
    clear = cipher.decrypt(template, usuario_ref=USER_A, version_modelo=VERSION, correlation_id=CID)
    assert clear == embedding


def test_r8_iv_is_96_bits_and_new_on_every_encryption(cipher, embedding):
    templates = [
        cipher.encrypt(embedding, usuario_ref=USER_A, version_modelo=VERSION) for _ in range(100)
    ]

    assert {len(t.iv) for t in templates} == {12}
    assert len({t.iv for t in templates}) == 100
    assert len({t.ciphertext for t in templates}) == 100


@pytest.mark.parametrize("field", ["ciphertext", "iv"])
def test_r8_altered_template_fails(cipher, embedding, field):
    from app.crypto import TemplateDecryptionError

    template = cipher.encrypt(embedding, usuario_ref=USER_A, version_modelo=VERSION)
    value = bytearray(getattr(template, field))
    value[0] ^= 1

    with pytest.raises(TemplateDecryptionError):
        cipher.decrypt(
            dataclasses.replace(template, **{field: bytes(value)}),
            usuario_ref=USER_A,
            version_modelo=VERSION,
            correlation_id=CID,
        )


def test_r8_template_of_another_key_id_is_rejected(cipher, embedding):
    from app.crypto import TemplateDecryptionError

    template = cipher.encrypt(embedding, usuario_ref=USER_A, version_modelo=VERSION)

    with pytest.raises(TemplateDecryptionError):
        cipher.decrypt(
            dataclasses.replace(template, key_id="k2"),
            usuario_ref=USER_A,
            version_modelo=VERSION,
            correlation_id=CID,
        )


@pytest.mark.parametrize("size", [16, 24, 31, 33])
def test_r8_only_aes_256_keys(size):
    from app.crypto import TemplateCipher

    with pytest.raises(ValueError):
        TemplateCipher(os.urandom(size), key_id="k1")


@pytest.mark.parametrize(
    ("usuario_ref", "version_modelo"),
    [(str(USER_A), VERSION), (USER_A, "")],
    ids=["user_as_free_text", "empty_version"],
)
def test_r8_ambiguous_aad_inputs_are_refused(cipher, embedding, usuario_ref, version_modelo):
    """Without a separator the AAD is unambiguous only because the UUID has a fixed length."""
    with pytest.raises((TypeError, ValueError)):
        cipher.encrypt(embedding, usuario_ref=usuario_ref, version_modelo=version_modelo)
