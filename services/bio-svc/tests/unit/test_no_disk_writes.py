"""R8 basics. BIO-007 over the endpoints: `test_api.py`, `test_enrolment_api.py` and
`tests/integration/test_no_disk_writes_db.py`.
"""

import os
import uuid

import numpy as np
from support import record_file_writes


def test_r8_the_write_detector_sees_writes():
    """Control: without it, an empty record would prove nothing. Creates no file."""
    with record_file_writes() as writes:
        with open(os.devnull, "wb"):
            pass
        with open(os.devnull, "rb"):
            pass

    assert writes == [("open", os.devnull)]


def test_r8_health_writes_no_file():
    from fastapi.testclient import TestClient

    from app.main import create_app

    client = TestClient(create_app(ping=lambda: None))

    with record_file_writes() as writes:
        assert client.get("/health").status_code == 200

    assert writes == []


def test_r8_synthetic_template_round_trip_writes_no_file():
    """Encrypting and decrypting a synthetic array stays in memory."""
    from app.crypto import TemplateCipher

    cipher = TemplateCipher(os.urandom(32), key_id="k1")
    user = uuid.uuid4()
    embedding = np.random.default_rng(7).random(512, dtype=np.float32)

    with record_file_writes() as writes:
        template = cipher.encrypt(embedding.tobytes(), usuario_ref=user, version_modelo="v")
        clear = cipher.decrypt(
            template, usuario_ref=user, version_modelo="v", correlation_id=uuid.uuid4()
        )

    assert np.array_equal(np.frombuffer(clear, dtype=np.float32), embedding)
    assert writes == []
