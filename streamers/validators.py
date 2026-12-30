import json
import re
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import HttpRequest

from streamers.exceptions import BadRequestError, ValidationApiError

WHITESPACE_RE = re.compile(r"\s")
TWITCH_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{1,25}$")


@dataclass(frozen=True)
class UserInput:
    name: str
    email: str
    age: int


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
    raw_username = _validate_string(payload, "username", min_length=1, max_length=50, errors=errors)
    if errors:
        raise ValidationApiError(errors)
    username = validate_twitch_username(raw_username)  # type: ignore[arg-type]
    return FavoriteStreamerInput(username=username)


def validate_search_query(request: HttpRequest) -> str:
    raw = request.GET.get("username")
    if raw is None:
        raise ValidationApiError([{"field": "username", "message": "Field required"}])
    query = raw.strip()
    if len(query) < 1:
        raise ValidationApiError(
            [{"field": "username", "message": "String should have at least 1 character"}]
        )
    if len(query) > 100:
        raise ValidationApiError(
            [{"field": "username", "message": "String should have at most 100 characters"}]
        )
    return query

