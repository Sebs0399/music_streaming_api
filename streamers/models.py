import uuid
from datetime import datetime, timezone

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class User(models.Model):
    id = models.CharField(
        primary_key=True,
        max_length=36,
        default=generate_uuid,
        editable=False,
    )
    name = models.CharField(max_length=100)
    email = models.EmailField(max_length=254)
    age = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(150)]
    )
    password = models.CharField(max_length=128, default="", blank=True)
    created_at = models.DateTimeField(default=utc_now)
    updated_at = models.DateTimeField(default=utc_now)

    class Meta:
        db_table = "users"
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="unique_user_email_ci",
            ),
        ]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "age": self.age,
            "created_at": format_utc(self.created_at),
            "updated_at": format_utc(self.updated_at),
        }

    def __str__(self) -> str:
        return f"{self.name} <{self.email}>"


class FavoriteStreamer(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="favorite_streamers",
        db_column="user_id",
    )
    twitch_id = models.CharField(max_length=50)
    username = models.CharField(max_length=100)
    display_name = models.CharField(max_length=100)
    profile_image_url = models.URLField(max_length=500, null=True, blank=True)
    added_at = models.DateTimeField(default=utc_now)

    class Meta:
        db_table = "favorite_streamers"
        ordering = ["added_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "twitch_id"],
                name="unique_user_favorite_streamer",
            ),
        ]

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "twitch_id": self.twitch_id,
            "username": self.username,
            "display_name": self.display_name,
            "profile_image_url": self.profile_image_url,
            "added_at": format_utc(self.added_at),
        }

    def __str__(self) -> str:
        return f"{self.display_name} ({self.twitch_id}) - {self.user_id}"

