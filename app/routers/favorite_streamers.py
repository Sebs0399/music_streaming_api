from fastapi import APIRouter, Depends, Response, status

from app.core.dependencies import get_favorite_streamer_service
from app.schemas.streamer_schema import FavoriteStreamerCreate
from app.schemas.user_schema import ApiResponse
from app.services.favorite_streamer_service import FavoriteStreamerService

router = APIRouter(prefix="/api/users/{user_id}/streamers", tags=["Favorite Streamers"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiResponse)
async def add_favorite(
    user_id: str,
    data: FavoriteStreamerCreate,
    service: FavoriteStreamerService = Depends(get_favorite_streamer_service),
):
    return ApiResponse(
        message="Favorite streamer added successfully",
        data=await service.add(user_id, data.username),
    )


@router.get("", response_model=ApiResponse)
def list_favorites(
    user_id: str,
    service: FavoriteStreamerService = Depends(get_favorite_streamer_service),
):
    return ApiResponse(
        message="Favorite streamers retrieved successfully", data=service.list(user_id)
    )


@router.get("/live", response_model=ApiResponse)
async def list_live_favorites(
    user_id: str,
    service: FavoriteStreamerService = Depends(get_favorite_streamer_service),
):
    return ApiResponse(
        message="Live favorite streamers retrieved successfully",
        data=await service.list_live(user_id),
    )


@router.delete("/{twitch_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_favorite(
    user_id: str,
    twitch_id: str,
    service: FavoriteStreamerService = Depends(get_favorite_streamer_service),
):
    service.remove(user_id, twitch_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
