import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api.v1.router import router as v1_router
from .core.config import Settings, get_settings
from .core.exceptions import (
    AppError,
    app_error_handler,
    http_error_handler,
    validation_error_handler,
)
from .core.logging import RequestIdFilter, configure_logging
from .core.request_context import RequestContextMiddleware
from .db.session import build_session_factory
from .storage import LocalStorage, UnconfiguredMalwareScanner

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    engine: Engine | None = None,
    session_factory: sessionmaker | None = None,
) -> FastAPI:
    runtime_settings = settings or get_settings()
    if engine is None or session_factory is None:
        engine, session_factory = build_session_factory(runtime_settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        runtime_settings.upload_dir.mkdir(parents=True, exist_ok=True)
        application.state.storage = LocalStorage(runtime_settings.upload_dir)
        yield
        engine.dispose()

    application = FastAPI(
        title="RuleTrace API",
        description="Evidence-grounded enterprise policy reasoning and evaluation API.",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = runtime_settings
    application.state.engine = engine
    application.state.session_factory = session_factory
    application.state.malware_scanner = UnconfiguredMalwareScanner()

    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=runtime_settings.allowed_hosts,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=runtime_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID", "Authorization"],
    )

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    application.add_exception_handler(AppError, app_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.add_exception_handler(StarletteHTTPException, http_error_handler)

    @application.exception_handler(Exception)
    async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
        logger.error("request_failed exception_type=%s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "The request could not be completed.",
                    "request_id": getattr(request.state, "request_id", "-"),
                }
            },
        )

    application.include_router(v1_router, prefix="/api/v1")

    @application.get("/", tags=["system"])
    def root() -> dict[str, str]:
        return {
            "service": "RuleTrace API",
            "message": "API is running.",
            "version": "0.1.0",
        }

    return application


configure_logging()
for _handler in logging.getLogger().handlers:
    _handler.addFilter(RequestIdFilter())

app = create_app()
