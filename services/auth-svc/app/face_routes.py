"""Rutas `/face/*` (`contracts/openapi/auth-svc.yaml`).

La captura se lee y se analiza en memoria: el analizador de formularios de Starlette vuelca a
disco los archivos grandes, y R8 lo prohíbe.
"""

import ipaddress
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from email.parser import BytesParser
from email.policy import HTTP
from typing import Annotated

from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app.bio_client import BioUnavailable, Capture, CaptureTooLarge, InvalidChallenge
from app.face import FaceRejected, FaceService
from app.logs import log

MAX_BODY_BYTES = 8_100_000  # el límite del borde y del `bff` más sus dos campos
MAX_FRAMES = 15
FIELDS = ("sesion_ref", "challenge_id", "nonce", "ip")

BioToken = Annotated[str, Header(alias="x-token-bio", min_length=1, max_length=4096)]


@dataclass(frozen=True)
class CaptureForm:
    session_id: uuid.UUID
    challenge_id: uuid.UUID
    nonce: str = field(repr=False)
    ip: str
    frames: tuple[bytes, ...] = field(repr=False)

    def of(self, user_id: uuid.UUID) -> Capture:
        return Capture(user_id, self.session_id, self.challenge_id, self.nonce, self.frames)


def _invalid() -> HTTPException:
    return HTTPException(400, "solicitud_invalida")


def parse_capture(body: bytes, content_type: str) -> CaptureForm:
    """`CapturaFacial` estricta: ni campos de más ni repetidos."""
    if not content_type.lower().startswith("multipart/form-data;") or body.count(b"\r\n--") > 40:
        raise _invalid()
    head = f"Content-Type: {content_type}\r\n\r\n".encode("latin-1")
    message = BytesParser(policy=HTTP).parsebytes(head + body)
    if not message.is_multipart() or message.defects:
        raise _invalid()
    values: dict[str, str] = {}
    frames: list[bytes] = []
    try:
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            payload = part.get_payload(decode=True)
            if name == "frames" and part.get_content_type() == "image/jpeg" and payload:
                frames.append(payload)
            elif name in FIELDS and name not in values and payload is not None:
                values[name] = payload.decode("ascii")
            else:
                raise _invalid()
        if not 1 <= len(frames) <= MAX_FRAMES or not 32 <= len(values["nonce"]) <= 128:
            raise _invalid()
        if "%" in values["ip"]:
            raise _invalid()
        return CaptureForm(
            uuid.UUID(values["sesion_ref"]),
            uuid.UUID(values["challenge_id"]),
            values["nonce"],
            str(ipaddress.ip_address(values["ip"])),
            tuple(frames),
        )
    except (KeyError, ValueError, UnicodeDecodeError):
        raise _invalid() from None


async def read_capture(request: Request) -> CaptureForm:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            raise _invalid()
    content_type = request.headers.get("content-type", "")
    # Analizar varios MB en el bucle de eventos detendría las demás peticiones.
    return await run_in_threadpool(parse_capture, bytes(body), content_type)


def build_router(
    service: FaceService | None,
    *,
    session_request: type,
    presession_caller: Callable,
    session_amr: Callable,
    assertion_key: ec.EllipticCurvePrivateKey | None,
    clock: Callable[[], float],
) -> APIRouter:
    router = APIRouter(prefix="/face")

    def reply(request: Request, action: Callable[[FaceService], JSONResponse]) -> JSONResponse:
        correlation_id = request.state.correlation_id
        try:
            if service is None:
                raise BioUnavailable
            return action(service)
        except FaceRejected as rejected:
            headers = None
            if rejected.status == 429:
                headers = {"Retry-After": str(rejected.body["reintentar_en_s"])}
            return JSONResponse(rejected.body, status_code=rejected.status, headers=headers)
        except InvalidChallenge:
            return JSONResponse({"error": "reto_invalido"}, status_code=409)
        except CaptureTooLarge:
            return JSONResponse({"error": "solicitud_invalida"}, status_code=400)
        except (BioUnavailable, OSError) as error:
            log("bio_unavailable", correlation_id=correlation_id, error_type=type(error).__name__)
            return JSONResponse({"error": "servicio_no_disponible"}, status_code=503)

    @router.post("/challenge")
    def login_challenge(
        body: session_request,
        request: Request,
        user_id: Annotated[uuid.UUID, Depends(presession_caller)],
        token: BioToken,
    ):
        return reply(
            request,
            lambda face: JSONResponse(
                face.login_challenge(
                    user_id,
                    body.sesion_ref,
                    token=token,
                    correlation_id=request.state.correlation_id,
                ),
                status_code=201,
            ),
        )

    # La identidad va antes que la captura: sin token válido no se lee el cuerpo.
    @router.post("/verify")
    def verify(
        request: Request,
        user_id: Annotated[uuid.UUID, Depends(presession_caller)],
        token: BioToken,
        form: Annotated[CaptureForm, Depends(read_capture)],
    ):
        if assertion_key is None:
            raise HTTPException(503, "servicio_no_disponible")
        return reply(
            request,
            lambda face: JSONResponse(
                {
                    "asercion": face.verify(
                        form.of(user_id),
                        ip=form.ip,
                        token=token,
                        correlation_id=request.state.correlation_id,
                        now=clock(),
                        assertion_key=assertion_key,
                    )
                }
            ),
        )

    @router.post("/enroll/challenge")
    def enrolment_challenge(
        body: session_request,
        request: Request,
        caller: Annotated[tuple[uuid.UUID, list[str]], Depends(session_amr)],
        token: BioToken,
    ):
        user_id, amr = caller
        return reply(
            request,
            lambda face: JSONResponse(
                face.enrolment_challenge(
                    user_id,
                    body.sesion_ref,
                    amr=amr,
                    token=token,
                    correlation_id=request.state.correlation_id,
                ),
                status_code=201,
            ),
        )

    @router.post("/enroll")
    def enroll(
        request: Request,
        caller: Annotated[tuple[uuid.UUID, list[str]], Depends(session_amr)],
        token: BioToken,
        form: Annotated[CaptureForm, Depends(read_capture)],
    ):
        user_id, amr = caller

        def action(face: FaceService) -> JSONResponse:
            face.enroll(
                form.of(user_id),
                amr=amr,
                token=token,
                correlation_id=request.state.correlation_id,
            )
            return JSONResponse({"resultado": "ENROLADO"}, status_code=201)

        return reply(request, action)

    return router
