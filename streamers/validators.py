import json
import re
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import HttpRequest

from streamers.exceptions import BadRequestError, ValidationApiError

WHITESPACE_RE = re.compile(r"\s")
TWITCH_USERNAME_MAX_LENGTH = 25
TWITCH_USERNAME_PATTERN = r"^[A-Za-z0-9_]{1,25}$"
TWITCH_USERNAME_RE = re.compile(TWITCH_USERNAME_PATTERN)

SEARCH_LIMIT_DEFAULT = 20
SEARCH_LIMIT_MIN = 1
SEARCH_LIMIT_MAX = 100


@dataclass(frozen=True)
class UserInput:
    name: str
    email: str
    age: int


@dataclass(frozen=True)
class RegisterInput:
    name: str
    email: str
    age: int
    password: str


@dataclass(frozen=True)
class LoginInput:
    email: str
    password: str


@dataclass(frozen=True)
class FavoriteStreamerInput:
    username: str


def parse_json_body(request: HttpRequest) -> dict[str, Any]:
    """Decode a request body and require a JSON object."""
    if not request.body:
        raise BadRequestError("Request body must be valid JSON")
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BadRequestError("Request body must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise BadRequestError("Request body must be a JSON object")
    return payload


def _validate_string(
    payload: dict[str, Any],
    field: str,
    *,
    min_length: int = 1,
    max_length: int = 100,
    errors: list[dict[str, str]],
) -> str | None:
    if field not in payload:
        errors.append({"field": field, "message": "Field required"})
        return None
    value = payload[field]
    if not isinstance(value, str):
        errors.append({"field": field, "message": "Input should be a valid string"})
        return None
    value = value.strip()
    if len(value) < min_length:
        errors.append({"field": field, "message": f"{field} must not be blank"})
        return None
    if len(value) > max_length:
        errors.append(
            {"field": field, "message": f"String should have at most {max_length} characters"}
        )
        return None
    return value


def validate_user_payload(payload: dict[str, Any]) -> UserInput:
    errors: list[dict[str, str]] = []

    name = _validate_string(payload, "name", min_length=1, max_length=100, errors=errors)

    email: str | None = None
    if "email" not in payload:
        errors.append({"field": "email", "message": "Field required"})
    elif not isinstance(payload["email"], str):
        errors.append({"field": "email", "message": "Input should be a valid string"})
    else:
        candidate = payload["email"].strip()
        if not candidate:
            errors.append({"field": "email", "message": "email must not be blank"})
        elif len(candidate) > 254:
            errors.append(
                {"field": "email", "message": "String should have at most 254 characters"}
            )
        else:
            try:
                validate_email(candidate)
                email = candidate
            except ValidationError:
                errors.append({"field": "email", "message": "value is not a valid email address"})

    age: int | None = None
    if "age" not in payload:
        errors.append({"field": "age", "message": "Field required"})
    else:
        raw_age = payload["age"]
        if isinstance(raw_age, bool) or not isinstance(raw_age, int):
            errors.append({"field": "age", "message": "Input should be a valid integer"})
        elif raw_age < 0:
            errors.append({"field": "age", "message": "Input should be greater than or equal to 0"})
        elif raw_age > 150:
            errors.append({"field": "age", "message": "Input should be less than or equal to 150"})
        else:
            age = raw_age

    if errors:
        raise ValidationApiError(errors)

    return UserInput(name=name, email=email, age=age)  # type: ignore[arg-type]


def _check_password(
    payload: dict[str, Any],
    errors: list[dict[str, str]],
    *,
    min_length: int = 8,
    max_length: int = 128,
) -> str | None:
    if "password" not in payload:
        errors.append({"field": "password", "message": "Field required"})
        return None
    raw = payload["password"]
    if not isinstance(raw, str):
        errors.append({"field": "password", "message": "Input should be a valid string"})
        return None
    if not raw.strip():
        errors.append({"field": "password", "message": "password must not be blank"})
        return None
    if len(raw) < min_length:
        errors.append(
            {"field": "password", "message": f"String should have at least {min_length} characters"}
        )
        return None
    if len(raw) > max_length:
        errors.append(
            {"field": "password", "message": f"String should have at most {max_length} characters"}
        )
        return None
    return raw


def validate_register_payload(payload: dict[str, Any]) -> RegisterInput:
    errors: list[dict[str, str]] = []
    name = _validate_string(payload, "name", min_length=1, max_length=100, errors=errors)

    email: str | None = None
    if "email" not in payload:
        errors.append({"field": "email", "message": "Field required"})
    elif not isinstance(payload["email"], str):
        errors.append({"field": "email", "message": "Input should be a valid string"})
    else:
        candidate = payload["email"].strip()
        if not candidate:
            errors.append({"field": "email", "message": "email must not be blank"})
        elif len(candidate) > 254:
            errors.append(
                {"field": "email", "message": "String should have at most 254 characters"}
            )
        else:
            try:
                validate_email(candidate)
                email = candidate
            except ValidationError:
                errors.append({"field": "email", "message": "value is not a valid email address"})

    age: int | None = None
    if "age" not in payload:
        errors.append({"field": "age", "message": "Field required"})
    else:
        raw_age = payload["age"]
        if isinstance(raw_age, bool) or not isinstance(raw_age, int):
            errors.append({"field": "age", "message": "Input should be a valid integer"})
        elif raw_age < 0:
            errors.append({"field": "age", "message": "Input should be greater than or equal to 0"})
        elif raw_age > 150:
            errors.append({"field": "age", "message": "Input should be less than or equal to 150"})
        else:
            age = raw_age

    password = _check_password(payload, errors, min_length=8, max_length=128)

    if errors:
        raise ValidationApiError(errors)

    return RegisterInput(name=name, email=email, age=age, password=password)  # type: ignore[arg-type]


def validate_login_payload(payload: dict[str, Any]) -> LoginInput:
    errors: list[dict[str, str]] = []
    email: str | None = None
    if "email" not in payload:
        errors.append({"field": "email", "message": "Field required"})
    elif not isinstance(payload["email"], str):
        errors.append({"field": "email", "message": "Input should be a valid string"})
    else:
        candidate = payload["email"].strip()
        if not candidate:
            errors.append({"field": "email", "message": "email must not be blank"})
        else:
            try:
                validate_email(candidate)
                email = candidate
            except ValidationError:
                errors.append({"field": "email", "message": "value is not a valid email address"})

    password = _check_password(payload, errors, min_length=1, max_length=128)

    if errors:
        raise ValidationApiError(errors)

    return LoginInput(email=email, password=password)  # type: ignore[arg-type]


def validate_twitch_username(raw_username: str) -> str:
    """Validate a Twitch login username, rejecting internal whitespace and invalid chars."""
    if not isinstance(raw_username, str):
        raise ValidationApiError(
            [{"field": "username", "message": "Input should be a valid string"}]
        )
    value = raw_username.strip()
    if not value:
        raise ValidationApiError(
            [{"field": "username", "message": "username must not be blank"}]
        )
    if WHITESPACE_RE.search(value):
        raise ValidationApiError(
            [
                {
                    "field": "username",
                    "message": (
                        "username must not contain whitespace; "
                        "use the Twitch login without spaces (or /api/twitch/search)"
                    ),
                }
            ]
        )
    if not TWITCH_USERNAME_RE.match(value):
        raise ValidationApiError(
            [
                {
                    "field": "username",
                    "message": (
                        "username must contain only letters, numbers, and underscores "
                        "(1 to 25 characters)"
                    ),
                }
            ]
        )
    return value


def validate_favorite_streamer_payload(payload: dict[str, Any]) -> FavoriteStreamerInput:
    errors: list[dict[str, str]] = []
    raw_username = _validate_string(
        payload, "username", min_length=1, max_length=TWITCH_USERNAME_MAX_LENGTH, errors=errors
    )
    if errors:
        raise ValidationApiError(errors)
    username = validate_twitch_username(raw_username)  # type: ignore[arg-type]
    return FavoriteStreamerInput(username=username)


def _check_search_query(request: HttpRequest, errors: list[dict[str, str]]) -> str | None:
    raw = request.GET.get("username")
    if raw is None:
        errors.append({"field": "username", "message": "Field required"})
        return None
    query = raw.strip()
    if len(query) < 1:
        errors.append(
            {"field": "username", "message": "String should have at least 1 character"}
        )
        return None
    if len(query) > 100:
        errors.append(
            {"field": "username", "message": "String should have at most 100 characters"}
        )
        return None
    return query


def _check_search_limit(request: HttpRequest, errors: list[dict[str, str]]) -> int | None:
    raw = request.GET.get("limit")
    if raw is None:
        return SEARCH_LIMIT_DEFAULT
    stripped = raw.strip()
    if not stripped:
        errors.append({"field": "limit", "message": "Input should be a valid integer"})
        return None
    try:
        value = int(stripped)
    except ValueError:
        errors.append({"field": "limit", "message": "Input should be a valid integer"})
        return None
    if value < SEARCH_LIMIT_MIN:
        errors.append(
            {
                "field": "limit",
                "message": f"Input should be greater than or equal to {SEARCH_LIMIT_MIN}",
            }
        )
        return None
    if value > SEARCH_LIMIT_MAX:
        errors.append(
            {
                "field": "limit",
                "message": f"Input should be less than or equal to {SEARCH_LIMIT_MAX}",
            }
        )
        return None
    return value


def validate_search_query(request: HttpRequest) -> str:
    errors: list[dict[str, str]] = []
    query = _check_search_query(request, errors)
    if errors:
        raise ValidationApiError(errors)
    return query  # type: ignore[return-value]


def validate_search_limit(request: HttpRequest) -> int:
    errors: list[dict[str, str]] = []
    limit = _check_search_limit(request, errors)
    if errors:
        raise ValidationApiError(errors)
    return limit  # type: ignore[return-value]


def validate_search_params(request: HttpRequest) -> tuple[str, int]:
    errors: list[dict[str, str]] = []
    query = _check_search_query(request, errors)
    limit = _check_search_limit(request, errors)
    if errors:
        raise ValidationApiError(errors)
    return query, limit  # type: ignore[return-value]

