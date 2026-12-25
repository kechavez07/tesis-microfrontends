"""Aplicación HTTP. `uvicorn --factory app.main:build_app`; nunca migra al arrancar (R13)."""

import contextlib
import ipaddress
import os
import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from typing import Annotated, Literal, Protocol

import anyio.to_thread
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from app import conditions, face_routes, internal_token, user_admin
from app.bio_client import HttpBioClient
from app.config import DEFAULT_SUPPRESSION_RETRY_S, load_settings
from app.consent import (
    ConsentRepository,
    Gate,
    grant_consent,
    revoke_consent,
    session_gate,
)
from app.face import BioService, FaceRepository, FaceService
from app.login import Repository, verify_password
from app.logs import log
from app.password_change import PasswordChangeRepository, change_password
from app.passwords import PasswordVerifier, VerifierSaturated
from app.profile import ProfileRepository
from app.repository import build_repository
from app.second_factor import verify_totp
from app.suppression_retry import PendingDeletionRepository, periodic, retry_pending_deletions
from app.totp_cipher import TotpCipher
from app.totp_setup import TotpSetupRepository, configure_totp, confirm_totp

HEALTH_DEADLINE_S = 2


class AppRepository(
    Repository,
    TotpSetupRepository,
    PasswordChangeRepository,
    ConsentRepository,
    PendingDeletionRepository,
    ProfileRepository,
    FaceRepository,
    user_admin.UserAdminRepository,
    Protocol,
):
    """Todo lo que las rutas piden al repositorio."""

    def revoke_session(self, user_id: uuid.UUID, session_id: uuid.UUID, *, reason: str) -> bool:
        """`REVOCADA` con fecha y motivo (SES-012); `False` si no existe o es de otro usuario."""
        ...


class ClientRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    ip: str

    @field_validator("ip")
    @classmethod
    def ip_address(cls, value: str) -> str:
        # Una dirección con zona (`fe80::1%eth0`) no cabe en INET.
        if "%" in value:
            raise ValueError("ip no válida")
        return str(ipaddress.ip_address(value))


class PasswordRequest(ClientRequest):
    email: str = Field(max_length=254, pattern=r"^[^@\s\x00]+@[^@\s\x00]+$")
    password: SecretStr = Field(min_length=1, max_length=256)

    @field_validator("password")
    @classmethod
    def utf8_password(cls, value: SecretStr) -> SecretStr:
        # Un sustituto suelto (`\ud800`) es JSON válido pero Argon2 no puede codificarlo.
        value.get_secret_value().encode("utf-8")
        return value


class TotpRequest(ClientRequest):
    sesion_ref: uuid.UUID = Field(strict=False)  # llega como texto
    codigo: str = Field(pattern=r"^[0-9]{6}$", repr=False)  # nunca en un repr ni en un log


class SessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    sesion_ref: uuid.UUID = Field(strict=False)  # llega como texto


class ConsentRequest(ClientRequest):
    sesion_ref: uuid.UUID = Field(strict=False)  # llega como texto
    version: str = Field(min_length=1, max_length=32)


class RevocationRequest(ClientRequest):
    sesion_ref: uuid.UUID = Field(strict=False)  # llega como texto


class LogoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    motivo: Literal["LOGOUT"]


class PasswordChangeRequest(ClientRequest):
    sesion_ref: uuid.UUID = Field(strict=False)  # llega como texto
    password_actual: SecretStr = Field(min_length=1, max_length=256)
    password_nueva: SecretStr = Field(min_length=12, max_length=256)  # AUT-017

    @field_validator("password_actual", "password_nueva")
    @classmethod
    def utf8_password(cls, value: SecretStr) -> SecretStr:
        value.get_secret_value().encode("utf-8")  # un sustituto suelto no se puede codificar
        return value

    @model_validator(mode="after")
    def differs_from_current(self):
        if self.password_nueva.get_secret_value() == self.password_actual.get_secret_value():
            raise ValueError("la contraseña nueva es igual a la actual")
        return self


def _correlation_id(header: str | None) -> uuid.UUID:
    try:
        return uuid.UUID(header)
    except (TypeError, ValueError):
        return uuid.uuid4()


def _error(status: int, code: str) -> JSONResponse:
    return JSONResponse({"error": code}, status_code=status)


def _presession_rejected(terminated: bool) -> JSONResponse:
    """401 uniforme de las rutas de presesión: no distingue la causa (R14)."""
    return JSONResponse(
        {"error": "verificacion_no_superada", "presesion_terminada": terminated},
        status_code=401,
    )


def create_app(
    *,
    repository: AppRepository,
    key_resolver: internal_token.KeyResolver,
    verifier: PasswordVerifier | None = None,
    assertion_key: ec.EllipticCurvePrivateKey | None = None,
    bio_client: BioService | None = None,
    suppression_key: ec.EllipticCurvePrivateKey | None = None,
    suppression_retry_s: float = DEFAULT_SUPPRESSION_RETRY_S,
    clock: Callable[[], float] = time.time,
) -> FastAPI:
    verifier = verifier or PasswordVerifier()

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        if bio_client is None or suppression_key is None:
            yield
            return
        task = partial(retry_pending_deletions, repository, bio_client, suppression_key)
        with periodic(task, interval_s=suppression_retry_s):  # BIO-027
            yield

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, debug=False, lifespan=lifespan)

    @app.middleware("http")
    async def correlate(request: Request, call_next):
        request.state.correlation_id = _correlation_id(request.headers.get("x-request-id"))
        try:
            response = await call_next(request)
        except Exception as error:
            # Solo el tipo: el mensaje puede llevar datos (R11, R14).
            log(
                "unhandled_error",
                correlation_id=request.state.correlation_id,
                error_type=type(error).__name__,
            )
            response = _error(500, "error_interno")
        if request.url.path != "/health":
            log(
                "request",
                correlation_id=request.state.correlation_id,
                method=request.method,
                status=response.status_code,
            )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, _: RequestValidationError):
        return _error(400, "solicitud_invalida")

    @app.exception_handler(VerifierSaturated)
    async def saturated(request: Request, _: VerifierSaturated):
        # Sin `intento_autenticacion`: `resultado_intento` no tiene un valor para este rechazo.
        log("password_saturated", correlation_id=request.state.correlation_id)
        return _error(503, "servicio_no_disponible")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        return _error(error.status_code, str(error.detail))

    def authenticate(request: Request, accept: Callable[[dict], object]):
        """Token interno válido y aceptado por la fase de la ruta; fallo cerrado y auditado."""
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        try:
            if scheme != "Bearer":
                raise internal_token.InvalidToken
            return accept(internal_token.validate(token, key_resolver))
        except internal_token.InvalidToken:
            audit_rejection(request, "token_rejected", "TOKEN_INTERNO")
            raise HTTPException(401, "no_autorizado") from None

    def audit_rejection(request: Request, event: str, action: str) -> None:
        correlation_id = request.state.correlation_id
        log(event, correlation_id=correlation_id)
        try:
            repository.record_audit(
                correlation_id=correlation_id,
                action=action,
                resource=f"{request.method} {request.url.path}",
                result="RECHAZADO",
            )
        except Exception as error:  # el rechazo no depende de la auditoría
            log("audit_failed", correlation_id=correlation_id, error_type=type(error).__name__)

    def _only_password_call(claims: dict) -> None:
        if not internal_token.is_password_call(claims):
            raise internal_token.InvalidToken

    def password_caller(request: Request) -> None:
        authenticate(request, _only_password_call)

    def presession_caller(request: Request) -> uuid.UUID:
        return authenticate(request, internal_token.presession_subject)

    def session_caller(request: Request) -> uuid.UUID:
        return authenticate(request, internal_token.own_session_subject)

    def session_amr(request: Request) -> tuple[uuid.UUID, list[str]]:
        return authenticate(
            request,
            lambda claims: (internal_token.own_session_subject(claims), claims["amr"]),
        )

    def administrator(request: Request) -> uuid.UUID:
        subject, claims = authenticate(
            request, lambda claims: (internal_token.session_subject(claims), claims)
        )
        if not internal_token.is_admin_actor(claims):
            audit_rejection(request, "admin_forbidden", "ADMIN_USUARIOS")
            raise HTTPException(403, "prohibido")
        return subject

    app.include_router(user_admin.build_router(repository, verifier, administrator))
    app.include_router(
        face_routes.build_router(
            FaceService(repository, bio_client) if bio_client is not None else None,
            session_request=SessionRequest,
            presession_caller=presession_caller,
            session_amr=session_amr,
            assertion_key=assertion_key,
            clock=clock,
        )
    )

    @app.get("/perfil")
    def read_profile(user_id: Annotated[uuid.UUID, Depends(session_caller)]):
        profile = repository.find_profile(user_id)
        if profile is None:
            raise HTTPException(401, "no_autorizado")
        return {
            "usuario_id": str(user_id),
            "nombre": profile.full_name,
            "enrolamiento_requerido": profile.enrollment_required,
        }

    @app.post("/totp")
    def totp(
        body: TotpRequest,
        request: Request,
        user_id: Annotated[uuid.UUID, Depends(presession_caller)],
    ):
        if assertion_key is None:
            raise HTTPException(503, "servicio_no_disponible")
        result = verify_totp(
            repository,
            user_id=user_id,
            session_id=body.sesion_ref,
            code=body.codigo,
            ip=body.ip,
            correlation_id=request.state.correlation_id,
            now=clock(),
            assertion_key=assertion_key,
        )
        if result.assertion is None:
            return _presession_rejected(result.session_terminated)
        return {"asercion": result.assertion}

    @app.post("/password/cambio")
    def password_change(
        body: PasswordChangeRequest,
        request: Request,
        user_id: Annotated[uuid.UUID, Depends(presession_caller)],
    ):
        result = change_password(
            repository,
            verifier,
            user_id=user_id,
            session_id=body.sesion_ref,
            current=body.password_actual.get_secret_value(),
            new=body.password_nueva.get_secret_value(),
            ip=body.ip,
            correlation_id=request.state.correlation_id,
        )
        if result.next_factor is None:
            return _presession_rejected(result.session_terminated)
        return {"siguiente_factor": result.next_factor}

    @app.get("/condiciones/vigente", dependencies=[Depends(session_caller)])
    def current_conditions():
        current = conditions.current()
        return {"version": current.version, "texto": current.text}

    @app.post("/consentimiento")
    def consent(
        body: ConsentRequest,
        caller: Annotated[tuple[uuid.UUID, list[str]], Depends(session_amr)],
    ):
        user_id, amr = caller
        gate = session_gate(repository, user_id, body.sesion_ref, state="PENDIENTE_ENROLAMIENTO")
        if gate is Gate.UNAUTHORIZED:
            return _error(401, "no_autorizado")
        if gate is Gate.FORBIDDEN or "otp" not in amr:  # el enrolamiento exige pwd + otp
            return _error(403, "prohibido")
        current = conditions.current()
        if body.version != current.version:
            return _error(400, "solicitud_invalida")
        grant_consent(
            repository,
            current,
            user_id=user_id,
            ip=body.ip,
            granted_at=datetime.fromtimestamp(clock(), UTC),
        )
        return Response(status_code=204)

    @app.post("/consentimiento/revocacion")
    def consent_revocation(
        body: RevocationRequest,
        request: Request,
        user_id: Annotated[uuid.UUID, Depends(session_caller)],
    ):
        gate = session_gate(repository, user_id, body.sesion_ref, state="ACTIVA")
        if gate is Gate.UNAUTHORIZED:
            return _error(401, "no_autorizado")
        if gate is Gate.FORBIDDEN:
            return _error(403, "prohibido")
        revoke_consent(
            repository,
            bio_client,
            user_id=user_id,
            bio_token=request.headers.get("x-token-bio"),
            correlation_id=request.state.correlation_id,
        )
        return Response(status_code=204)

    @app.post("/sesiones/{sesion_ref}/revocacion", status_code=204)
    def session_revocation(
        sesion_ref: uuid.UUID,
        body: LogoutRequest,
        user_id: Annotated[uuid.UUID, Depends(session_caller)],
    ):
        if not repository.revoke_session(user_id, sesion_ref, reason=body.motivo):
            return _error(404, "no_encontrado")
        return Response(status_code=204)

    @app.post("/totp/configuracion")
    def totp_configuration(
        body: SessionRequest,
        user_id: Annotated[uuid.UUID, Depends(presession_caller)],
    ):
        result = configure_totp(repository, user_id=user_id, session_id=body.sesion_ref)
        if result.forbidden:
            return _error(403, "prohibido")
        if result.otpauth_uri is None:
            return _presession_rejected(result.session_terminated)
        return JSONResponse(
            {"otpauth_uri": result.otpauth_uri}, headers={"Cache-Control": "no-store"}
        )

    @app.post("/totp/configuracion/confirmacion")
    def totp_confirmation(
        body: TotpRequest,
        request: Request,
        user_id: Annotated[uuid.UUID, Depends(presession_caller)],
    ):
        if assertion_key is None:
            raise HTTPException(503, "servicio_no_disponible")
        result = confirm_totp(
            repository,
            user_id=user_id,
            session_id=body.sesion_ref,
            code=body.codigo,
            ip=body.ip,
            correlation_id=request.state.correlation_id,
            now=clock(),
            assertion_key=assertion_key,
        )
        if result.assertion is None:
            return _presession_rejected(result.session_terminated)
        return {"asercion": result.assertion}

    @app.post("/password", dependencies=[Depends(password_caller)])
    def password(body: PasswordRequest, request: Request):
        pending = verify_password(
            repository,
            verifier,
            email=body.email,
            password=body.password.get_secret_value(),
            ip=body.ip,
            correlation_id=request.state.correlation_id,
        )
        if pending is None:
            return _error(401, "credenciales_invalidas")
        return {
            "usuario_ref": str(pending.user_id),
            "sesion_ref": str(pending.session_id),
            "siguiente_factor": pending.next_factor,
        }

    # Hilo propio: las peticiones que esperan a Argon2id llenan el threadpool compartido.
    health_limiter = anyio.CapacityLimiter(1)
    # Al vencer el plazo se abandona el hilo y el limitador libera su hueco: este candado
    # impide que cada sonda siguiente deje otro hilo colgado.
    ping_running = threading.Lock()

    def exclusive_ping() -> None:
        if not ping_running.acquire(blocking=False):
            raise TimeoutError("ping anterior sin terminar")
        try:
            repository.ping()
        finally:
            ping_running.release()

    @app.get("/health")
    async def health():
        # Un ping fallido o un plazo vencido acaban en el mismo 503, sin detalles.
        with contextlib.suppress(Exception), anyio.move_on_after(HEALTH_DEADLINE_S):
            await anyio.to_thread.run_sync(
                exclusive_ping, limiter=health_limiter, abandon_on_cancel=True
            )
            return {"status": "ok"}
        return JSONResponse({"status": "error"}, status_code=503)

    return app


def build_app() -> FastAPI:
    settings = load_settings(os.environ)
    keys = internal_token.JwksCache(partial(internal_token.fetch_jwks, settings.bff_jwks_url))
    return create_app(
        repository=build_repository(settings.database_url, TotpCipher(settings.totp_key)),
        key_resolver=keys.get,
        verifier=PasswordVerifier(concurrency=settings.argon2_concurrency),
        assertion_key=settings.assertion_signing_key,
        bio_client=HttpBioClient(settings.bio_svc_url),
        suppression_key=settings.suppression_signing_key,
        suppression_retry_s=settings.suppression_retry_s,
    )
