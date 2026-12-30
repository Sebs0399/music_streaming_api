from typing import Any


class AppError(Exception):
    status_code = 500
    message = "Internal server error"

    def __init__(
        self,
        message: str | None = None,
        errors: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        self.errors = errors


class BadRequestError(AppError):
    status_code = 400
    message = "Invalid request"


class UnauthorizedError(AppError):
    status_code = 401
    message = "Authentication required"


class ForbiddenError(AppError):
    status_code = 403
    message = "You do not have permission to access this resource"


class NotFoundError(AppError):
    status_code = 404
    message = "Resource not found"


class ConflictError(AppError):
    status_code = 409
    message = "Resource conflict"


class ValidationApiError(AppError):
    status_code = 422
    message = "Validation error"

    def __init__(
        self,
        errors: list[dict[str, str]],
        message: str = "Validation error",
    ) -> None:
        super().__init__(message=message, errors=errors)


class StorageError(AppError):
    status_code = 500
    message = "Internal server error"


class ExternalServiceError(AppError):
    status_code = 502
    message = "External service failure"


class ExternalServiceUnavailableError(AppError):
    status_code = 503
    message = "External service unavailable"


def error_payload(message: str, errors: list[dict[str, str]] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "success": False,
        "message": message,
        "data": None,
    }
    if errors is not None:
        payload["errors"] = errors
    return payload

