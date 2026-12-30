from django.db import IntegrityError
from django.test import TestCase

from streamers.models import FavoriteStreamer, User, format_utc, utc_now


class UserModelTests(TestCase):
    def test_defaults_str_and_to_dict(self) -> None:
        user = User.objects.create(name="Sebastián", email="sebas@example.com", age=27)
        self.assertTrue(len(user.id) == 36)
        self.assertIn("Sebastián", str(user))
        self.assertIn("sebas@example.com", str(user))

        data = user.to_dict()
        self.assertEqual(data["id"], user.id)
        self.assertEqual(data["name"], "Sebastián")
        self.assertEqual(data["email"], "sebas@example.com")
        self.assertEqual(data["age"], 27)
        self.assertTrue(data["created_at"].endswith("Z"))
        self.assertTrue(data["updated_at"].endswith("Z"))

    def test_email_unique_constraint_case_insensitive(self) -> None:
        User.objects.create(name="Alice", email="alice@example.com", age=30)
        with self.assertRaises(IntegrityError):
            User.objects.create(name="Alice Two", email="ALICE@example.com", age=25)

    def test_format_utc_strips_microseconds_and_uses_z(self) -> None:
        dt = utc_now().replace(microsecond=123456)
        formatted = format_utc(dt)
        self.assertTrue(formatted.endswith("Z"))
        self.assertNotIn(".", formatted)


class FavoriteStreamerModelTests(TestCase):
    def setUp(self) -> None:
        self.user = User.objects.create(name="Owner", email="owner@example.com", age=25)

    def test_defaults_str_and_to_dict(self) -> None:
        fav = FavoriteStreamer.objects.create(
            user=self.user,
            twitch_id="39276140",
            username="rubius",
            display_name="Rubius",
            profile_image_url=None,
        )
        self.assertIn("Rubius", str(fav))
        self.assertIn("39276140", str(fav))

        data = fav.to_dict()
        self.assertEqual(data["user_id"], self.user.id)
        self.assertEqual(data["twitch_id"], "39276140")
        self.assertEqual(data["username"], "rubius")
        self.assertEqual(data["display_name"], "Rubius")
        self.assertIsNone(data["profile_image_url"])
        self.assertTrue(data["added_at"].endswith("Z"))

    def test_unique_favorite_per_user_constraint(self) -> None:
        FavoriteStreamer.objects.create(
            user=self.user,
            twitch_id="123",
            username="ninja",
            display_name="Ninja",
        )
        with self.assertRaises(IntegrityError):
            FavoriteStreamer.objects.create(
                user=self.user,
                twitch_id="123",
                username="ninja",
                display_name="Ninja",
            )

    def test_same_streamer_allowed_for_different_users(self) -> None:
        other = User.objects.create(name="Other", email="other@example.com", age=22)
        FavoriteStreamer.objects.create(
            user=self.user, twitch_id="123", username="ninja", display_name="Ninja"
        )
        FavoriteStreamer.objects.create(
            user=other, twitch_id="123", username="ninja", display_name="Ninja"
        )
        self.assertEqual(FavoriteStreamer.objects.count(), 2)

    def test_cascade_delete_when_user_deleted(self) -> None:
        FavoriteStreamer.objects.create(
            user=self.user, twitch_id="123", username="ninja", display_name="Ninja"
        )
        self.user.delete()
        self.assertEqual(FavoriteStreamer.objects.count(), 0)

