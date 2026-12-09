import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        self.status_code = status_code
        self.code = code
        self.message = message


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "request_id": getattr(request.state, "request_id", "-"),
            }
        },
    )


async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    fields = [
        {"location": error.get("loc", ()), "type": error.get("type", "unknown")}
        for error in exc.errors()
    ]
    logger.info("request_validation_failed path=%s fields=%s", request.url.path, fields)
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "The supplied request is invalid.",
                "request_id": getattr(request.state, "request_id", "-"),
            }
        },
    )


async def http_error_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    messages = {
        401: "Authentication is required.",
        403: "You are not permitted to perform this operation.",
        404: "The requested resource was not found.",
    }
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": "HTTP_ERROR",
                "message": messages.get(exc.status_code, "The request could not be completed."),
                "request_id": getattr(request.state, "request_id", "-"),
            }
        },
    )