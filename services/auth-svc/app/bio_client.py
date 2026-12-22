"""Cliente de `bio-svc` (`contracts/openapi/auth-bio.yaml`).

Reenvía el token interno `aud=bio-svc` sin leerlo ni registrarlo. Los fotogramas solo pasan por
memoria (R8). Ningún error lleva datos de la respuesta.
"""

import http.client
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime

TIMEOUT_S = 3
CHALLENGE_TIMEOUT_S = 2
CAPTURE_TIMEOUT_S = 8  # PAD y ArcFace en CPU; menor que el plazo del `bff`
MAX_RESPONSE_BYTES = 16_384
REJECTION_REASONS = ("FALLO_PAD", "FALLO_GESTO", "FALLO_CALIDAD", "EN_REVISION")
CHALLENGE_FIELDS = ("challenge_id", "nonce", "instruccion", "expira_en")


class BioUnavailable(Exception):
    """`bio-svc` no respondió según el contrato: no hay decisión."""


class InvalidChallenge(Exception):
    """409: nonce inexistente, expirado, consumido, ajeno o de otro propósito."""


class CaptureTooLarge(Exception):
    """413: demasiados fotogramas o demasiado grandes."""


@dataclass(frozen=True)
class Capture:
    user_id: uuid.UUID
    session_id: uuid.UUID
    challenge_id: uuid.UUID
    nonce: str = field(repr=False)
    frames: tuple[bytes, ...] = field(repr=False)


@dataclass(frozen=True)
class Decision:
    pad_ok: bool
    reto_ok: bool
    match: bool
    score: float | None


def _multipart(capture: Capture) -> tuple[bytes, str]:
    boundary = f"auth-{secrets.token_hex(16)}"
    fields = {
        "usuario_ref": capture.user_id,
        "sesion_ref": capture.session_id,
        "challenge_id": capture.challenge_id,
        "nonce": capture.nonce,
    }
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    for frame in capture.frames:
        head = (
            f"--{boundary}\r\nContent-Disposition: form-data; "
            'name="frames"; filename="frame.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'
        )
        parts += [head.encode(), frame, b"\r\n"]
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class HttpBioClient:
    def __init__(self, base_url: str, *, timeout_s: float | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s  # solo las pruebas lo acortan

    def create_challenge(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        purpose: str,
        token: str,
        correlation_id: uuid.UUID,
    ) -> dict:
        body = json.dumps(
            {"usuario_ref": str(user_id), "sesion_ref": str(session_id), "proposito": purpose}
        ).encode()
        status, document = self._post(
            "/retos", body, "application/json", token, correlation_id, CHALLENGE_TIMEOUT_S
        )
        if status != 201 or not all(isinstance(document.get(f), str) for f in CHALLENGE_FIELDS):
            raise BioUnavailable
        return {name: document[name] for name in CHALLENGE_FIELDS}

    def verify(self, capture: Capture, *, token: str, correlation_id: uuid.UUID) -> Decision:
        status, document = self._send_capture("/verificaciones", capture, token, correlation_id)
        flags = [document.get(name) for name in ("pad_ok", "reto_ok", "match")]
        score = document.get("puntaje")
        if (
            status != 200
            or not all(isinstance(flag, bool) for flag in flags)
            or not (score is None or (type(score) in (int, float) and 0 <= score <= 2))
        ):
            raise BioUnavailable
        return Decision(*flags, score)

    def enroll(self, capture: Capture, *, token: str, correlation_id: uuid.UUID) -> str | None:
        """`None` si la plantilla quedó activa; si no, el `motivo` del 422."""
        status, document = self._send_capture("/enrolamientos", capture, token, correlation_id)
        if status == 201 and document.get("resultado") == "ACTIVADA":
            return None
        if status == 422 and document.get("motivo") in REJECTION_REASONS:
            return document["motivo"]
        raise BioUnavailable

    def delete_templates(
        self, user_id: uuid.UUID, *, before: datetime, token: str, correlation_id: uuid.UUID
    ) -> bool:
        """`True` solo si `bio-svc` confirma con 204. Un fallo de red lanza `OSError`."""
        query = urllib.parse.urlencode({"creadas_antes": before.isoformat()})
        request = urllib.request.Request(  # noqa: S310 - la URL base se valida al configurar
            f"{self._base_url}/plantillas/{user_id}?{query}",
            method="DELETE",
            headers=self._headers(token, correlation_id),
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s or TIMEOUT_S) as response:  # noqa: S310
                return response.status == 204
        except urllib.error.HTTPError:
            return False  # 4xx/5xx: no confirmó la supresión

    @staticmethod
    def _headers(token: str, correlation_id: uuid.UUID) -> dict:
        return {"Authorization": f"Bearer {token}", "X-Request-Id": str(correlation_id)}

    def _send_capture(
        self, path: str, capture: Capture, token: str, correlation_id: uuid.UUID
    ) -> tuple[int, dict]:
        body, content_type = _multipart(capture)
        return self._post(path, body, content_type, token, correlation_id, CAPTURE_TIMEOUT_S)

    def _post(
        self,
        path: str,
        body: bytes,
        content_type: str,
        token: str,
        correlation_id: uuid.UUID,
        timeout_s: float,
    ) -> tuple[int, dict]:
        headers = self._headers(token, correlation_id) | {"Content-Type": content_type}
        request = urllib.request.Request(  # noqa: S310 - la URL base se valida al configurar
            f"{self._base_url}{path}", data=body, method="POST", headers=headers
        )
        try:
            try:
                response = urllib.request.urlopen(request, timeout=self._timeout_s or timeout_s)  # noqa: S310
            except urllib.error.HTTPError as error:
                response = error
            with response:
                status, raw = response.status, response.read(MAX_RESPONSE_BYTES)
            if status == 409:
                raise InvalidChallenge
            if status == 413:
                raise CaptureTooLarge
            document = json.loads(raw)
        except (OSError, ValueError, http.client.HTTPException):
            raise BioUnavailable from None
        if not isinstance(document, dict):
            raise BioUnavailable
        return status, document
