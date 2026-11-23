from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_twitch_service
from app.schemas.user_schema import ApiResponse
from app.services.twitch_service import TwitchService

router = APIRouter(prefix="/api/twitch", tags=["Twitch"])


@router.get("/search", response_model=ApiResponse)
async def search_streamers(
    username: str = Query(
        min_length=1,
        max_length=100,
        description="Write username to search your streamer",
    ),
    service: TwitchService = Depends(get_twitch_service),
):
    return ApiResponse(
        message="Search completed successfully",
        data=await service.search_streamers(username.strip()),
    )


@router.get("/streamers/{username}", response_model=ApiResponse)
async def get_streamer(
    username: str, service: TwitchService = Depends(get_twitch_service)
):
    return ApiResponse(
        message="Streamer retrieved successfully",
        data=await service.get_streamer(username),
    )


@router.get("/streamers/{username}/live", response_model=ApiResponse)
async def get_live_status(
    username: str, service: TwitchService = Depends(get_twitch_service)
):
    return ApiResponse(
        message="Live status retrieved successfully",
        data=await service.get_live_status(username),
    )
