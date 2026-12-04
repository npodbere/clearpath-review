"""API errors with a readable message and a stable code: the frontend reacts to `code`,
people read `detail`. Response body: {"detail": "...", "code": "..."}."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


def unauthorized(code: str, detail: str) -> ApiError:
    return ApiError(401, code, detail)


def forbidden(code: str, detail: str) -> ApiError:
    return ApiError(403, code, detail)


def not_found(code: str, detail: str) -> ApiError:
    return ApiError(404, code, detail)


def unprocessable(code: str, detail: str) -> ApiError:
    return ApiError(422, code, detail)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "code": exc.code},
            headers=headers,
        )
