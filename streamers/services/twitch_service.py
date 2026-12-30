import logging
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any

import httpx
from django.conf import settings

from streamers.exceptions import (
    ExternalServiceError,
    ExternalServiceUnavailableError,
    NotFoundError,
)

logger = logging.getLogger(__name__)

TOKEN_EXPIRY_MARGIN_SECONDS = 60
MAX_IDS_PER_REQUEST = 100
REQUEST_TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class StreamerInfo:
    twitch_id: str
    username: str
    display_name: str
    profile_image_url: str | None = None
    broadcaster_type: str | None = None
    description: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LiveStatus:
    twitch_id: str
    username: str
    display_name: str
    is_live: bool
    title: str | None = None
    game_name: str | None = None
    viewer_count: int | None = None
    started_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SearchResult:
    twitch_id: str
    username: str
    display_name: str
    profile_image_url: str | None = None
    is_live: bool = False
    title: str | None = None
    game_name: str | None = None
    started_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TwitchService:
    """Thread-safe Twitch Helix client using the OAuth client-credentials flow."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport
        self._token: str | None = None
        self._token_expires_at: float = 0.0
        self._token_lock = threading.Lock()

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS, transport=self._transport)

    def clear_token_cache(self) -> None:
        with self._token_lock:
            self._token = None
            self._token_expires_at = 0.0

    # ---- authentication with Twitch OAuth ----------------------------------
    def _get_token(self, force_refresh: bool = False) -> str:
        with self._token_lock:
            if (
                not force_refresh
                and self._token
                and time.monotonic() < self._token_expires_at
            ):
                return self._token
            self._token = self._fetch_token()
            return self._token

    def _fetch_token(self) -> str:
        client_id = settings.TWITCH_CLIENT_ID
        client_secret = settings.TWITCH_CLIENT_SECRET
        if not client_id or not client_secret:
            raise ExternalServiceUnavailableError("Twitch integration is not configured")
        try:
            with self._client() as client:
                response = client.post(
                    settings.TWITCH_AUTH_URL,
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "grant_type": "client_credentials",
                    },
                )
        except httpx.HTTPError as exc:
            logger.error("Twitch auth unreachable: %s", type(exc).__name__)
            raise ExternalServiceUnavailableError("Twitch is currently unavailable") from exc

        if response.status_code != 200:
            logger.error("Twitch auth error (status %s)", response.status_code)
            raise ExternalServiceError("Twitch authentication failed")
        try:
            payload = response.json()
            token = payload["access_token"]
            expires_in = int(payload.get("expires_in", 0))
        except (ValueError, KeyError, TypeError) as exc:
            raise ExternalServiceError("Invalid response from Twitch") from exc

        self._token_expires_at = (
            time.monotonic() + max(expires_in - TOKEN_EXPIRY_MARGIN_SECONDS, 0)
        )
        return token

    # ---- low-level Helix request -------------------------------------------
    def _get(self, path: str, params: list[tuple[str, str]]) -> list[dict[str, Any]]:
        token = self._get_token()
        for attempt in range(2):
            try:
                with self._client() as client:
                    response = client.get(
                        f"{settings.TWITCH_API_URL}{path}",
                        params=params,
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Client-Id": settings.TWITCH_CLIENT_ID,
                        },
                    )
            except httpx.HTTPError as exc:
                logger.error("Twitch API unreachable: %s", type(exc).__name__)
                raise ExternalServiceUnavailableError(
                    "Twitch is currently unavailable"
                ) from exc

            if response.status_code == 401 and attempt == 0:
                token = self._get_token(force_refresh=True)
                continue
            break

        if response.status_code == 401:
            raise ExternalServiceError("Twitch authentication failed")
        if response.status_code == 429 or response.status_code >= 500:
            raise ExternalServiceUnavailableError("Twitch is currently unavailable")
        if response.status_code != 200:
            logger.error("Twitch API error (status %s)", response.status_code)
            raise ExternalServiceError("Twitch API request failed")
        try:
            return response.json().get("data", [])
        except (ValueError, AttributeError) as exc:
            raise ExternalServiceError("Invalid response from Twitch") from exc

    # ---- Helix operations --------------------------------------------------
    def _get_user(self, username: str) -> dict[str, Any] | None:
        users = self._get("/users", [("login", username)])
        return users[0] if users else None

    def _get_streams(self, user_ids: list[str]) -> dict[str, dict[str, Any]]:
        streams: dict[str, dict[str, Any]] = {}
        for i in range(0, len(user_ids), MAX_IDS_PER_REQUEST):
            chunk = user_ids[i : i + MAX_IDS_PER_REQUEST]
            data = self._get("/streams", [("user_id", uid) for uid in chunk])
            for stream in data:
                streams[stream["user_id"]] = stream
        return streams

    def get_streamer(self, username: str) -> StreamerInfo:
        user = self._get_user(username)
        if user is None:
            raise NotFoundError("Twitch streamer not found")
        return StreamerInfo(
            twitch_id=user["id"],
            username=user["login"],
            display_name=user["display_name"],
            profile_image_url=user.get("profile_image_url") or None,
            broadcaster_type=user.get("broadcaster_type") or None,
            description=user.get("description") or None,
        )

    def get_live_status(self, username: str) -> LiveStatus:
        streamer = self.get_streamer(username)
        streams = self._get_streams([streamer.twitch_id])
        return self._to_live_status(
            streamer.twitch_id,
            streamer.username,
            streamer.display_name,
            streams.get(streamer.twitch_id),
        )

    def get_live_statuses(self, streamers: list[dict]) -> list[LiveStatus]:
        if not streamers:
            return []
        streams = self._get_streams([s["twitch_id"] for s in streamers])
        return [
            self._to_live_status(
                s["twitch_id"],
                s["username"],
                s["display_name"],
                streams.get(s["twitch_id"]),
            )
            for s in streamers
        ]

    @staticmethod
    def _to_live_status(
        twitch_id: str,
        username: str,
        display_name: str,
        stream: dict[str, Any] | None,
    ) -> LiveStatus:
        if not stream:
            return LiveStatus(
                twitch_id=twitch_id,
                username=username,
                display_name=display_name,
                is_live=False,
            )
        return LiveStatus(
            twitch_id=twitch_id,
            username=username,
            display_name=display_name,
            is_live=True,
            title=stream.get("title") or None,
            game_name=stream.get("game_name") or None,
            viewer_count=stream.get("viewer_count"),
            started_at=stream.get("started_at") or None,
        )

    def search_streamers(self, query: str, limit: int = 20) -> list[SearchResult]:
        channels = self._get(
            "/search/channels", [("query", query), ("first", str(limit))]
        )
        return [
            SearchResult(
                twitch_id=c["id"],
                username=c["broadcaster_login"],
                display_name=c["display_name"],
                profile_image_url=c.get("thumbnail_url") or None,
                is_live=bool(c.get("is_live")),
                title=c.get("title") or None,
                game_name=c.get("game_name") or None,
                started_at=c.get("started_at") or None,
            )
            for c in channels
        ]


# Shared singleton instance so the OAuth token cache is reused across requests.
_twitch_service_instance = TwitchService()


def get_twitch_service() -> TwitchService:
    return _twitch_service_instance

