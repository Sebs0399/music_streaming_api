from app.core.exceptions import ConflictError, NotFoundError
from app.core.utils import utc_now
from app.models.favorite_streamer import FavoriteStreamer
from app.schemas.streamer_schema import LiveStatus
from app.services.twitch_service import TwitchService
from app.services.user_service import UserService
from app.storage.json_repository import JsonRepository


class FavoriteStreamerService:
    def __init__(
        self, favorites: JsonRepository, users: UserService, twitch: TwitchService
    ) -> None:
        self._favorites = favorites
        self._users = users
        self._twitch = twitch

    async def add(self, user_id: str, username: str) -> dict:
        self._users.get(user_id)
        streamer = await self._twitch.get_streamer(username)
        with self._favorites.lock:
            if self._favorites.find_one(
                lambda r: r["user_id"] == user_id and r["twitch_id"] == streamer.twitch_id
            ):
                raise ConflictError("Streamer is already in the favorites")
            favorite = FavoriteStreamer(
                user_id=user_id,
                twitch_id=streamer.twitch_id,
                username=streamer.username,
                display_name=streamer.display_name,
                profile_image_url=streamer.profile_image_url,
                added_at=utc_now(),
            )
            return self._favorites.insert(favorite.model_dump(mode="json"))

    def list(self, user_id: str) -> list[dict]:
        self._users.get(user_id)
        return self._favorites.find(lambda r: r["user_id"] == user_id)

    async def list_live(self, user_id: str) -> list[LiveStatus]:
        statuses = await self._twitch.get_live_statuses(self.list(user_id))
        return [s for s in statuses if s.is_live]

    def remove(self, user_id: str, twitch_id: str) -> None:
        self._users.get(user_id)
        removed = self._favorites.delete(
            lambda r: r["user_id"] == user_id and r["twitch_id"] == twitch_id
        )
        if not removed:
            raise NotFoundError("Favorite streamer not found")
