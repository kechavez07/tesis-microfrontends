"""API interna que consume `auth-svc` (contracts/openapi/auth-bio.yaml).

Los fotogramas nunca tocan disco (BIO-007): el `multipart` se lee a memoria con un tope propio,
porque el analizador de formularios de Starlette vuelca a archivos temporales los de más de 1 MB,
y solo se decodifica JPEG, porque con otros formatos OpenCV puede recurrir a archivos temporales.
"""

import math
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from typing import Literal, Protocol

import anyio.to_thread
import cv2
import jwt
import numpy as np
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import MultipartParser, parse_options_header

from app.challenges import Challenge
from app.logs import log
from app.pipeline import CaptureControls, check_capture, is_match
from app.templates import SingleUse

ISSUER = "https://bff.internal"
AUDIENCE = "bio-svc"
MAX_TOKEN_SECONDS = 300
CLOCK_LEEWAY_SECONDS = 30
SUPPRESSION_TYPE = "supresion+jwt"  # ADR-0019: solo vale en `DELETE /plantillas/{usuario_ref}`.
SUPPRESSION_ISSUER = "auth-svc"
MAX_SUPPRESSION_SECONDS = 60
ENROLMENT_FACTORS = {"pwd", "otp"}
MAX_JSON_BYTES = 4_096
MAX_UPLOAD_BYTES = 8_000_000  # El mismo tope que `edge-proxy`.
MAX_FRAMES = 15
MAX_DISTANCE = 2.0  # La distancia coseno va de 0 a 2.
REJECTION_REASONS = {  # BIO-036
    "single_face": "FALLO_CALIDAD",
    "no_phone": "FALLO_PAD",
    "no_occlusion": "FALLO_CALIDAD",
    "gesture": "FALLO_GESTO",
    "liveness": "FALLO_PAD",
}


class Vault(Protocol):
    def distance(
        self, usuario_ref: uuid.UUID, frames: Sequence[np.ndarray], *, correlation_id: uuid.UUID
    ) -> float | None: ...

    def enroll(self, usuario_ref: uuid.UUID, frames: Sequence[np.ndarray]) -> None: ...

    def delete(
        self,
        usuario_ref: uuid.UUID,
        *,
        created_before: datetime,
        single_use: SingleUse | None = None,
    ) -> bool: ...


@dataclass(frozen=True)
class Biometrics:
    public_keys: Sequence[ec.EllipticCurvePublicKey] = field(repr=False)
    suppression_keys: Sequence[ec.EllipticCurvePublicKey] = field(repr=False)
    tau: float = field(repr=False)
    issue: Callable[..., Challenge]
    consume: Callable[..., tuple[str, ...] | None]
    controls: CaptureControls
    vault: Vault


class ChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usuario_ref: uuid.UUID
    sesion_ref: uuid.UUID
    proposito: Literal["LOGIN", "ENROLAMIENTO"]


class CaptureFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usuario_ref: uuid.UUID
    sesion_ref: uuid.UUID
    challenge_id: uuid.UUID
    nonce: str = Field(min_length=32, max_length=128)


class Rejected(Exception):
    def __init__(self, status: int, error: str):
        self.status = status
        self.error = error


def _invalid() -> Rejected:
    return Rejected(400, "solicitud_invalida")


def _too_large() -> Rejected:
    return Rejected(413, "demasiado_grande")


def _unauthorized() -> Rejected:
    return Rejected(401, "no_autorizado")


def _token_type(token: str) -> object:
    try:
        return jwt.get_unverified_header(token).get("typ")
    except jwt.PyJWTError:
        return None


def _verified(
    token: str,
    keys: Sequence[ec.EllipticCurvePublicKey],
    *,
    issuer: str,
    required: Sequence[str],
    max_seconds: int,
) -> dict:
    """Firma ES256, `iss`, `aud`, vigencia y claims obligatorios. Fallo cerrado."""
    try:
        for key in keys:
            try:
                claims = jwt.decode(
                    token,
                    key,
                    algorithms=["ES256"],
                    audience=AUDIENCE,
                    issuer=issuer,
                    leeway=CLOCK_LEEWAY_SECONDS,
                    options={
                        "require": ["iss", "sub", "aud", "iat", "exp", "jti", *required],
                        "strict_aud": True,
                    },
                )
            except jwt.InvalidSignatureError:
                continue
            if claims["exp"] - claims["iat"] > max_seconds:
                break
            return claims
    except jwt.PyJWTError:
        pass
    raise _unauthorized()


def _bearer(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        raise _unauthorized()
    return token


def _claims(request: Request, public_keys: Sequence[ec.EllipticCurvePublicKey]) -> dict:
    """Claims de un token interno válido (contracts/token-interno)."""
    token = _bearer(request)
    if _token_type(token) != "at+jwt":
        raise _unauthorized()
    return _verified(
        token, public_keys, issuer=ISSUER, required=["roles"], max_seconds=MAX_TOKEN_SECONDS
    )


def _suppression_claims(token: str, keys: Sequence[ec.EllipticCurvePublicKey]) -> dict:
    return _verified(
        token,
        keys,
        issuer=SUPPRESSION_ISSUER,
        required=["creadas_antes"],
        max_seconds=MAX_SUPPRESSION_SECONDS,
    )


def _require_owner(claims: dict, usuario_ref: uuid.UUID) -> None:
    if claims["sub"] != str(usuario_ref):
        raise _unauthorized()


def _require_enrolment_factors(claims: dict) -> None:
    """Contraseña y TOTP (BIO-012, BIO-020). El consentimiento lo comprueba `auth-svc`."""
    amr = claims.get("amr")
    if not isinstance(amr, list) or not all(factor in amr for factor in ENROLMENT_FACTORS):
        raise Rejected(403, "prohibido")


async def _body(request: Request, limit: int) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise _too_large()
    return bytes(body)


def _multipart(content_type: str, body: bytes) -> tuple[dict[str, str], list[bytes]]:
    """Campos de texto y fotogramas JPEG, sin salir de la memoria."""
    media_type, options = parse_options_header(content_type)
    if media_type != b"multipart/form-data" or b"boundary" not in options:
        raise _invalid()

    fields: dict[str, str] = {}
    frames: list[bytes] = []
    headers: dict[bytes, bytes] = {}
    name, value, data = bytearray(), bytearray(), bytearray()
    finished = []

    def header_end():
        headers[bytes(name).lower()] = bytes(value)
        name.clear()
        value.clear()

    def part_end():
        _, disposition = parse_options_header(headers.get(b"content-disposition", b""))
        part = disposition.get(b"name", b"").decode("latin-1")
        if part == "frames":
            if headers.get(b"content-type") != b"image/jpeg":
                raise _invalid()
            if len(frames) == MAX_FRAMES:
                raise _too_large()
            frames.append(bytes(data))
        elif part in CaptureFields.model_fields and part not in fields:
            fields[part] = data.decode("utf-8", "replace")
        else:
            raise _invalid()
        headers.clear()
        data.clear()

    parser = MultipartParser(
        options[b"boundary"],
        callbacks={
            "on_header_field": lambda chunk, start, end: name.extend(chunk[start:end]),
            "on_header_value": lambda chunk, start, end: value.extend(chunk[start:end]),
            "on_header_end": header_end,
            "on_part_data": lambda chunk, start, end: data.extend(chunk[start:end]),
            "on_part_end": part_end,
            "on_end": lambda: finished.append(True),
        },
    )
    try:
        parser.write(body)
    except MultipartParseError:
        raise _invalid() from None
    if not finished or not frames:
        raise _invalid()
    return fields, frames


async def _capture(request: Request, claims: dict) -> tuple[CaptureFields, list[bytes]]:
    body = await _body(request, MAX_UPLOAD_BYTES)
    fields, jpegs = _multipart(request.headers.get("content-type", ""), body)
    try:
        capture = CaptureFields.model_validate(fields)
    except ValidationError:
        raise _invalid() from None
    _require_owner(claims, capture.usuario_ref)
    return capture, jpegs


def _decode(jpeg: bytes) -> np.ndarray:
    if not jpeg.startswith(b"\xff\xd8\xff"):
        raise _invalid()
    try:
        frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:  # Por ejemplo, más píxeles que `OPENCV_IO_MAX_IMAGE_PIXELS`.
        frame = None
    if frame is None:
        raise _invalid()
    return frame


@contextmanager
def _checked_frames(
    biometrics: Biometrics,
    capture: CaptureFields,
    jpegs: list[bytes],
    purpose: str,
    correlation_id: uuid.UUID,
) -> Iterator[tuple[list[np.ndarray], str | None]]:
    """Consume el reto, aplica los controles y sobrescribe los fotogramas al salir."""
    frames: list[np.ndarray] = []
    try:
        for jpeg in jpegs:
            frames.append(_decode(jpeg))
        gestures = biometrics.consume(**capture.model_dump(), proposito=purpose)
        if gestures is None:
            log("reto_rechazado", correlation_id=correlation_id, resultado="NONCE_INVALIDO")
            raise Rejected(409, "reto_invalido")
        yield frames, check_capture(frames, gestures=gestures, controls=biometrics.controls)
    finally:
        for frame in frames:
            frame.fill(0)


def _verify(
    biometrics: Biometrics,
    capture: CaptureFields,
    jpegs: list[bytes],
    correlation_id: uuid.UUID,
) -> dict:
    with _checked_frames(biometrics, capture, jpegs, "LOGIN", correlation_id) as (frames, failed):
        distance = None
        if failed is None:
            distance = biometrics.vault.distance(
                capture.usuario_ref, frames, correlation_id=correlation_id
            )
    if distance is None or not math.isfinite(distance):
        distance, match = None, False
    else:
        distance = min(max(float(distance), 0.0), MAX_DISTANCE)
        match = is_match(distance, tau=biometrics.tau)

    result = "FALLO_PAD" if failed else "OK" if match else "FALLO_MATCH"
    # El control fallido solo va al log interno, nunca a la respuesta (R11, R14).
    log("verificacion", correlation_id=correlation_id, resultado=result, control=failed)
    # Un control que no llegó a ejecutarse no cuenta como superado.
    return {
        "pad_ok": failed is None,
        "reto_ok": failed in (None, "liveness"),
        "match": match,
        "puntaje": distance,
    }


def _enroll(
    biometrics: Biometrics,
    capture: CaptureFields,
    jpegs: list[bytes],
    correlation_id: uuid.UUID,
) -> JSONResponse:
    with _checked_frames(biometrics, capture, jpegs, "ENROLAMIENTO", correlation_id) as (
        frames,
        failed,
    ):
        if failed is None:
            biometrics.vault.enroll(capture.usuario_ref, frames)
    if failed is None:
        log("enrolamiento", correlation_id=correlation_id, resultado="ACTIVADA")
        return JSONResponse({"resultado": "ACTIVADA"}, status_code=201)
    log("enrolamiento", correlation_id=correlation_id, resultado="NO_SUPERADO", control=failed)
    reason = REJECTION_REASONS[failed]
    return JSONResponse({"resultado": "NO_SUPERADO", "motivo": reason}, status_code=422)


def _cutoff(raw: str | None) -> datetime:
    try:
        moment = datetime.fromisoformat(raw or "")
    except ValueError:
        raise _invalid() from None
    if moment.tzinfo is None:
        raise _invalid()
    return moment


def _single_use(claims: dict, before: datetime) -> SingleUse:
    """El token solo vale para el corte que firmó `auth-svc`, comparado como instante."""
    try:
        signed = datetime.fromisoformat(claims["creadas_antes"])
        jti = uuid.UUID(claims["jti"])
    except (TypeError, ValueError, AttributeError):
        raise _unauthorized() from None
    if signed != before:  # Una fecha sin zona nunca es igual a una con zona.
        raise _unauthorized()
    return SingleUse(jti, datetime.fromtimestamp(claims["exp"], UTC))


def router(biometrics: Biometrics) -> APIRouter:
    api = APIRouter()

    def reject(request: Request, rejected: Rejected) -> JSONResponse:
        if rejected.status in (401, 403):
            log("token_rechazado", correlation_id=request.state.correlation_id)
        return JSONResponse({"error": rejected.error}, status_code=rejected.status)

    @api.post("/retos")
    async def create_challenge(request: Request):
        try:
            claims = _claims(request, biometrics.public_keys)
            try:
                wanted = ChallengeRequest.model_validate_json(await _body(request, MAX_JSON_BYTES))
            except ValidationError:
                raise _invalid() from None
            _require_owner(claims, wanted.usuario_ref)
            if wanted.proposito == "ENROLAMIENTO":
                _require_enrolment_factors(claims)
        except Rejected as rejected:
            return reject(request, rejected)
        challenge = await anyio.to_thread.run_sync(partial(biometrics.issue, **wanted.model_dump()))
        return JSONResponse(
            {
                "challenge_id": str(challenge.challenge_id),
                "nonce": challenge.nonce,
                "instruccion": challenge.instruccion,
                "expira_en": challenge.expira_en.isoformat(),
            },
            status_code=201,
        )

    @api.post("/verificaciones")
    async def verify(request: Request):
        try:
            # El token se comprueba antes de leer los megabytes de fotogramas.
            claims = _claims(request, biometrics.public_keys)
            capture, jpegs = await _capture(request, claims)
            return await anyio.to_thread.run_sync(
                _verify, biometrics, capture, jpegs, request.state.correlation_id
            )
        except Rejected as rejected:
            return reject(request, rejected)

    @api.post("/enrolamientos")
    async def enroll(request: Request):
        try:
            claims = _claims(request, biometrics.public_keys)
            _require_enrolment_factors(claims)
            capture, jpegs = await _capture(request, claims)
            return await anyio.to_thread.run_sync(
                _enroll, biometrics, capture, jpegs, request.state.correlation_id
            )
        except Rejected as rejected:
            return reject(request, rejected)

    @api.delete("/plantillas/{usuario_ref}")
    async def delete_templates(usuario_ref: str, request: Request):
        try:
            token = _bearer(request)
            suppression = _token_type(token) == SUPPRESSION_TYPE
            if suppression:
                claims = _suppression_claims(token, biometrics.suppression_keys)
            else:
                claims = _claims(request, biometrics.public_keys)
            if claims["sub"] != usuario_ref:
                raise _unauthorized()
            try:
                owner = uuid.UUID(usuario_ref)
            except ValueError:
                raise _unauthorized() from None
            before = _cutoff(request.query_params.get("creadas_antes"))
            single_use = _single_use(claims, before) if suppression else None
            deleted = await anyio.to_thread.run_sync(
                partial(
                    biometrics.vault.delete, owner, created_before=before, single_use=single_use
                )
            )
            if not deleted:  # `jti` repetido.
                raise _unauthorized()
        except Rejected as rejected:
            return reject(request, rejected)
        log("plantilla_suprimida", correlation_id=request.state.correlation_id)
        return Response(status_code=204)

    return api
