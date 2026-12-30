from django.db import IntegrityError, transaction

from streamers.exceptions import ConflictError, NotFoundError
from streamers.models import FavoriteStreamer, utc_now
from streamers.services.twitch_service import TwitchService
from streamers.services.user_service import UserService


class FavoriteStreamerService:
    def __init__(self, users: UserService, twitch: TwitchService) -> None:
        self._users = users
        self._twitch = twitch

    def add(self, user_id: str, username: str) -> dict:
        user = self._users.get_model(user_id)
        streamer = self._twitch.get_streamer(username)
        with transaction.atomic():
            if FavoriteStreamer.objects.filter(
                user=user, twitch_id=streamer.twitch_id
            ).exists():
                raise ConflictError("Streamer is already in the favorites")
            try:
                favorite = FavoriteStreamer.objects.create(
                    user=user,
                    twitch_id=streamer.twitch_id,
                    username=streamer.username,
                    display_name=streamer.display_name,
                    profile_image_url=streamer.profile_image_url,
                    added_at=utc_now(),
                )
            except IntegrityError as exc:
                raise ConflictError("Streamer is already in the favorites") from exc
            return favorite.to_dict()

    def list(self, user_id: str) -> list[dict]:
        user = self._users.get_model(user_id)
        return [fav.to_dict() for fav in user.favorite_streamers.all()]

    def list_live(self, user_id: str) -> list[dict]:
        statuses = self._twitch.get_live_statuses(self.list(user_id))
        return [s.to_dict() for s in statuses if s.is_live]

    def remove(self, user_id: str, twitch_id: str) -> None:
        user = self._users.get_model(user_id)
        deleted_count, _ = FavoriteStreamer.objects.filter(
            user=user, twitch_id=twitch_id
        ).delete()
        if deleted_count == 0:
            raise NotFoundError("Favorite streamer not found")

