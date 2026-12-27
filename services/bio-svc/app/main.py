"""Aplicación HTTP. `uvicorn --factory app.main:build_app`; nunca migra al arrancar (R13)."""

import os
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

import anyio.to_thread
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text

from app.api import Biometrics, router
from app.challenges import consume_challenge, issue_challenge
from app.config import load_settings
from app.crypto import TemplateCipher
from app.logs import log
from app.pipeline import CaptureControls
from app.templates import Embedder, TemplateVault

TEMPLATE_KEY_ID = "v1"
MODELS_DIR = Path(__file__).parents[1] / "models"


def _correlation_id(header: str | None) -> uuid.UUID:
    try:
        return uuid.UUID(header)
    except (TypeError, ValueError):
        return uuid.uuid4()


def create_app(
    *,
    ping: Callable[[], None],
    biometrics: Biometrics | None = None,
    on_shutdown: Callable[[], None] | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        if on_shutdown is not None:
            on_shutdown()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, debug=False, lifespan=lifespan)

    @app.middleware("http")
    async def correlate(request: Request, call_next):
        correlation_id = _correlation_id(request.headers.get("x-request-id"))
        request.state.correlation_id = correlation_id
        try:
            response = await call_next(request)
        except Exception as error:
            # Solo el tipo: el mensaje puede llevar datos (R11, R14).
            log("unhandled_error", correlation_id=correlation_id, error_type=type(error).__name__)
            response = JSONResponse({"error": "error_interno"}, status_code=500)
        if request.url.path != "/health":
            log(
                "request",
                correlation_id=correlation_id,
                method=request.method,
                status=response.status_code,
            )
        return response

    health_limiter = anyio.CapacityLimiter(1)

    @app.get("/health")
    async def health():
        try:
            await anyio.to_thread.run_sync(ping, limiter=health_limiter)
        except Exception:
            return JSONResponse({"status": "error"}, status_code=503)
        return {"status": "ok"}

    if biometrics is not None:
        app.include_router(router(biometrics))

    return app


def build_app(
    *, controls: CaptureControls | None = None, embedder: Embedder | None = None
) -> FastAPI:
    """Uvicorn la llama sin argumentos: lo que no se inyecta se carga, o no arranca (R7)."""
    settings = load_settings(os.environ)
    close = None
    if controls is None or embedder is None:
        from app import loader

        loaded_controls, loaded_embedder = loader.load_models(MODELS_DIR, settings.thresholds)
        close = loaded_controls.close  # También si solo se usa su detector para alinear.
        controls = loaded_controls if controls is None else controls
        embedder = loaded_embedder if embedder is None else embedder
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )

    def ping() -> None:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    biometrics = Biometrics(
        public_keys=settings.jwt_public_keys,
        suppression_keys=settings.suppression_public_keys,
        tau=settings.tau,
        issue=partial(issue_challenge, engine),
        consume=partial(consume_challenge, engine),
        controls=controls,
        vault=TemplateVault(
            engine, TemplateCipher(settings.template_key, key_id=TEMPLATE_KEY_ID), embedder
        ),
    )
    return create_app(ping=ping, biometrics=biometrics, on_shutdown=close)
