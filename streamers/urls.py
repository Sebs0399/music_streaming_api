from django.urls import path

from streamers.views import (
    FavoriteStreamerDetailView,
    FavoriteStreamersCollectionView,
    FavoriteStreamersLiveView,
    TwitchSearchView,
    TwitchStreamerLiveView,
    TwitchStreamerView,
    UserDetailView,
    UsersCollectionView,
    health_view,
    openapi_schema_view,
    swagger_ui_view,
)

urlpatterns = [
    path("", swagger_ui_view, name="swagger-root"),
    path("docs", swagger_ui_view, name="swagger-docs"),
    path("openapi.json", openapi_schema_view, name="openapi-schema"),
    path("health", health_view, name="health"),
    # Users CRUD
    path("api/users", UsersCollectionView.as_view(), name="users-collection"),
    path("api/users/<str:user_id>", UserDetailView.as_view(), name="user-detail"),
    # Favorite streamers (keep /live before /<twitch_id>)
    path(
        "api/users/<str:user_id>/streamers",
        FavoriteStreamersCollectionView.as_view(),
        name="favorite-streamers-collection",
    ),
    path(
        "api/users/<str:user_id>/streamers/live",
        FavoriteStreamersLiveView.as_view(),
        name="favorite-streamers-live",
    ),
    path(
        "api/users/<str:user_id>/streamers/<str:twitch_id>",
        FavoriteStreamerDetailView.as_view(),
        name="favorite-streamer-detail",
    ),
    # Twitch Helix integration
    path("api/twitch/search", TwitchSearchView.as_view(), name="twitch-search"),
    path(
        "api/twitch/streamers/<str:username>",
        TwitchStreamerView.as_view(),
        name="twitch-streamer",
    ),
    path(
        "api/twitch/streamers/<str:username>/live",
        TwitchStreamerLiveView.as_view(),
        name="twitch-streamer-live",
    ),
]

