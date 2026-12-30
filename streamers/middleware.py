import logging
from typing import Any, Callable

from django.db import DatabaseError
from django.http import HttpRequest, HttpResponse, JsonResponse

from streamers.exceptions import AppError, error_payload

logger = logging.getLogger(__name__)


def json_response(
    data: Any = None,
    message: str = "",
    status: int = 200,
    success: bool = True,
    errors: list[dict[str, str]] | None = None,
) -> JsonResponse:
    payload: dict[str, Any] = {
        "success": success,
        "message": message,
        "data": data,
    }
    if errors is not None:
        payload["errors"] = errors
    return JsonResponse(
        payload,
        status=status,
        json_dumps_params={"ensure_ascii": False},
    )


def json_error_response(
    status: int,
    message: str,
    errors: list[dict[str, str]] | None = None,
) -> JsonResponse:
    return JsonResponse(
        error_payload(message, errors),
        status=status,
        json_dumps_params={"ensure_ascii": False},
    )


def json_not_found_handler(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    return json_error_response(404, "Resource not found")


def json_server_error_handler(request: HttpRequest) -> JsonResponse:
    return json_error_response(500, "Internal server error")


class ApiExceptionMiddleware:
    """Convert domain, database, and unexpected errors into consistent JSON responses."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if request.path.startswith("/api") or request.path == "/health":
            content_type = response.get("Content-Type", "")
            if response.status_code == 404 and "application/json" not in content_type:
                return json_error_response(404, "Resource not found")
            if response.status_code == 405 and "application/json" not in content_type:
                json_resp = json_error_response(405, "Method not allowed")
                if "Allow" in response:
                    json_resp["Allow"] = response["Allow"]
                return json_resp
        return response

    def process_exception(self, request: HttpRequest, exception: Exception) -> HttpResponse | None:
        if isinstance(exception, AppError):
            if exception.status_code >= 500:
                logger.error("%s: %s", type(exception).__name__, exception.message)
            return json_error_response(
                exception.status_code,
                exception.message,
                errors=exception.errors,
            )

        if isinstance(exception, DatabaseError):
            logger.exception("Database error on %s", request.path, exc_info=exception)
            return json_error_response(500, "Internal server error")

        if request.path.startswith("/api") or request.path == "/health":
            logger.exception("Unhandled error on %s", request.path, exc_info=exception)
            return json_error_response(500, "Internal server error")

        return None

