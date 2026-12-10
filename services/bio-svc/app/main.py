"""Aplicación HTTP. `uvicorn --factory app.main:build_app`; nunca migra al arrancar (R13)."""

import os
import uuid
from collections.abc import Callable

import anyio.to_thread
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text

from app.config import load_settings
from app.logs import log


def _correlation_id(header: str | None) -> uuid.UUID:
    try:
        return uuid.UUID(header)
    except (TypeError, ValueError):
        return uuid.uuid4()


def create_app(*, ping: Callable[[], None]) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, debug=False)

    @app.middleware("http")
    async def correlate(request: Request, call_next):
        correlation_id = _correlation_id(request.headers.get("x-request-id"))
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

    return app


def build_app() -> FastAPI:
    settings = load_settings(os.environ)
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )

    def ping() -> None:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    return create_app(ping=ping)
