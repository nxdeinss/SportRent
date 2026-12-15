from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException


class ProblemError(Exception):

    def __init__(
        self,
        status: int,
        title: str,
        detail: str
    ):
        self.status = status
        self.title = title
        self.detail = detail

        super().__init__(detail)


def problem_response(status, title, detail):
    return JSONResponse(
        status_code=status,
        media_type="application/problem+json",
        content={
            "type": "about:blank",
            "title": title,
            "status": status,
            "detail": detail
        }
    )


def register_error_handlers(app: FastAPI):

    @app.exception_handler(ProblemError)
    async def problem_handler(
        request: Request,
        exc: ProblemError
    ):
        return problem_response(
            exc.status,
            exc.title,
            exc.detail
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(
        request: Request,
        exc: RequestValidationError
    ):
        return problem_response(
            422,
            "Validation error",
            str(exc)
        )

    @app.exception_handler(HTTPException)
    async def http_handler(
        request: Request,
        exc: HTTPException
    ):
        return problem_response(
            exc.status_code,
            HTTPStatus(exc.status_code).phrase,
            str(exc.detail)
        )