import logging

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.routers import favorite_streamers, twitch, users

settings = get_settings()

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Manage users and favorite Twitch streamers.",
    debug=False,
    redoc_url=None,
)

register_exception_handlers(app)
app.include_router(users.router)
app.include_router(favorite_streamers.router)
app.include_router(twitch.router)


@app.get("/health", tags=["Health"])
def health() -> dict[str, str]:
    return {"status": "ok"}
