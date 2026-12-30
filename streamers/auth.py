import base64
import binascii
import hashlib
import hmac
import json
import time
from collections.abc import Callable
from functools import wraps
from typing import Any, TypeVar

from django.conf import settings
from django.http import HttpRequest

from streamers.exceptions import ForbiddenError, UnauthorizedError
from streamers.models import User

_F = TypeVar("_F", bound=Callable[..., Any])


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(segment + padding)
    except (binascii.Error, ValueError) as exc:
        raise UnauthorizedError("Invalid token") from exc


def create_access_token(user: User, expires_in: int | None = None) -> tuple[str, int]:
    """Create a signed HS256 JWT access token for a user."""
    ttl = settings.JWT_EXPIRES_SECONDS if expires_in is None else expires_in
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user.id,
        "email": user.email,
        "iat": now,
        "exp": now + ttl,
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(
        settings.JWT_SECRET_KEY.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()
    token = f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"
    return token, ttl


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify signature, algorithm, and expiration of an HS256 JWT."""
    parts = token.split(".")
    if len(parts) != 3 or not all(parts):
        raise UnauthorizedError("Invalid token")

    header_b64, payload_b64, signature_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(
        settings.JWT_SECRET_KEY.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()
    provided_sig = _b64url_decode(signature_b64)
    if not hmac.compare_digest(expected_sig, provided_sig):
        raise UnauthorizedError("Invalid token")

    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UnauthorizedError("Invalid token") from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256" or header.get("typ") != "JWT":
        raise UnauthorizedError("Invalid token")

    if not isinstance(payload, dict):
        raise UnauthorizedError("Invalid token")

    sub = payload.get("sub")
    exp = payload.get("exp")
    if not isinstance(sub, str) or not sub:
        raise UnauthorizedError("Invalid token")
    if isinstance(exp, bool) or not isinstance(exp, int):
        raise UnauthorizedError("Invalid token")
    if int(time.time()) >= exp:
        raise UnauthorizedError("Token has expired")

    return payload


def extract_bearer_token(request: HttpRequest) -> str:
    """Extract the JWT from an Authorization: Bearer <token> header."""
    header = request.headers.get("Authorization", "").strip()
    if not header:
        raise UnauthorizedError("Authentication required")
    parts = header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise UnauthorizedError("Authorization header must use Bearer scheme")
    return parts[1].strip()


def authenticate_request(request: HttpRequest) -> User:
    token = extract_bearer_token(request)
    payload = decode_access_token(token)
    user = User.objects.filter(id=payload["sub"]).first()
    if user is None:
        raise UnauthorizedError("Invalid token")
    request.auth_user = user  # type: ignore[attr-defined]
    request.auth_payload = payload  # type: ignore[attr-defined]
    return user


def require_auth(view_method: _F) -> _F:
    """Require a valid Bearer JWT on a Django view method (sets request.auth_user)."""

    @wraps(view_method)
    def wrapper(self: Any, request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
        authenticate_request(request)
        return view_method(self, request, *args, **kwargs)

    return wrapper  # type: ignore[return-value]


def require_self(view_method: _F) -> _F:
    """Require a valid Bearer JWT whose subject matches the URL user_id parameter."""

    @wraps(view_method)
    def wrapper(self: Any, request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
        user = authenticate_request(request)
        target_user_id = kwargs.get("user_id")
        if target_user_id is not None and user.id != target_user_id:
            raise ForbiddenError("You do not have permission to access this user's resources")
        return view_method(self, request, *args, **kwargs)

    return wrapper  # type: ignore[return-value]

