from functools import lru_cache
from pathlib import Path

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.services.favorite_streamer_service import FavoriteStreamerService
from app.services.twitch_service import TwitchService
from app.services.user_service import UserService
from app.storage.json_repository import JsonRepository


@lru_cache
def _repository(path: Path) -> JsonRepository:
    # One instance per file so that every request shares the same lock.
    return JsonRepository(path)


def get_user_service(settings: Settings = Depends(get_settings)) -> UserService:
    return UserService(
        _repository(settings.data_dir / "users.json"),
        _repository(settings.data_dir / "favorite_streamers.json"),
    )


@lru_cache
def _twitch_service(settings: Settings) -> TwitchService:
    # Singleton per configuration so the access token cache is shared.
    return TwitchService(settings)


def get_twitch_service(settings: Settings = Depends(get_settings)) -> TwitchService:
    return _twitch_service(settings)


def get_favorite_streamer_service(
    settings: Settings = Depends(get_settings),
    users: UserService = Depends(get_user_service),
    twitch: TwitchService = Depends(get_twitch_service),
) -> FavoriteStreamerService:
    return FavoriteStreamerService(
        _repository(settings.data_dir / "favorite_streamers.json"), users, twitch
    )
