from pydantic import BaseModel, Field, field_validator


class FavoriteStreamerCreate(BaseModel):
    username: str = Field(min_length=1, max_length=50)

    @field_validator("username")
    @classmethod
    def strip_username(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("username must not be blank")
        return value


class StreamerInfo(BaseModel):
    twitch_id: str
    username: str
    display_name: str
    profile_image_url: str | None = None
    broadcaster_type: str | None = None
    description: str | None = None


class LiveStatus(BaseModel):
    twitch_id: str
    username: str
    display_name: str
    is_live: bool
    title: str | None = None
    game_name: str | None = None
    viewer_count: int | None = None
    started_at: str | None = None


class SearchResult(BaseModel):
    twitch_id: str
    username: str
    display_name: str
    profile_image_url: str | None = None
    is_live: bool = False
    title: str | None = None
    game_name: str | None = None
    started_at: str | None = None
