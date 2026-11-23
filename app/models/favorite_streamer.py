from datetime import datetime

from pydantic import BaseModel


class FavoriteStreamer(BaseModel):
    user_id: str
    twitch_id: str
    username: str
    display_name: str
    profile_image_url: str | None = None
    added_at: datetime
