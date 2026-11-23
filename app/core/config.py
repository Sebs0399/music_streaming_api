import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_DATA_DIR = BASE_DIR / "app" / "storage" / "data"

load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = "Favorite Streamers API by Sebas"
    app_version: str = "1.0.0"
    app_env: str = "development"
    debug: bool = False
    twitch_client_id: str = ""
    twitch_client_secret: str = ""
    twitch_auth_url: str = "https://id.twitch.tv/oauth2/token"
    twitch_api_url: str = "https://api.twitch.tv/helix"
    data_dir: Path = DEFAULT_DATA_DIR


@lru_cache
def get_settings() -> Settings:
    return Settings(
        app_name=os.getenv("APP_NAME", "Favorite Streamers API by Sebas"),
        app_version=os.getenv("APP_VERSION", "1.0.0"),
        app_env=os.getenv("APP_ENV", "development"),
        debug=_as_bool(os.getenv("DEBUG")),
        twitch_client_id=os.getenv("TWITCH_CLIENT_ID", ""),
        twitch_client_secret=os.getenv("TWITCH_CLIENT_SECRET", ""),
        data_dir=Path(os.getenv("DATA_DIR", str(DEFAULT_DATA_DIR))),
    )
