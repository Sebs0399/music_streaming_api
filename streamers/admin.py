from django.contrib import admin

from streamers.models import FavoriteStreamer, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "email", "age", "created_at", "updated_at")
    search_fields = ("name", "email", "id")
    readonly_fields = ("id", "created_at", "updated_at")
    exclude = ("password",)


@admin.register(FavoriteStreamer)
class FavoriteStreamerAdmin(admin.ModelAdmin):
    list_display = ("user", "twitch_id", "username", "display_name", "added_at")
    search_fields = ("username", "display_name", "twitch_id", "user__email")
    readonly_fields = ("added_at",)

