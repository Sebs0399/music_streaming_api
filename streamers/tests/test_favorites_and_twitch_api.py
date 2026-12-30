import json
from unittest.mock import patch

import httpx
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings

from streamers.auth import create_access_token
from streamers.exceptions import ConflictError
from streamers.models import FavoriteStreamer, User
from streamers.services.favorite_streamer_service import FavoriteStreamerService
from streamers.services.twitch_service import TwitchService
from streamers.services.user_service import UserService


@override_settings(
    TWITCH_CLIENT_ID="test-client-id",
    TWITCH_CLIENT_SECRET="test-client-secret",
)
class FavoritesAndTwitchApiTests(TestCase):
    def setUp(self) -> None:
        self.client = Client()
        self.user = User.objects.create(name="Sebas", email="sebas@example.com", age=27)
        token, _ = create_access_token(self.user)
        self.auth_headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    def _twitch_handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth2/token":
            return httpx.Response(200, json={"access_token": "tok-1", "expires_in": 3600})

        if request.url.path == "/helix/users":
            login = request.url.params.get("login", "").lower()
            users = {
                "ninja": {
                    "id": "19571641",
                    "login": "ninja",
                    "display_name": "Ninja",
                    "profile_image_url": "https://example.com/ninja.png",
                    "broadcaster_type": "partner",
                    "description": "Gaming channel",
                },
                "rubius": {
                    "id": "39276140",
                    "login": "rubius",
                    "display_name": "Rubius",
                    "profile_image_url": "https://example.com/rubius.png",
                    "broadcaster_type": "partner",
                    "description": "Variety streamer",
                },
            }
            item = users.get(login)
            return httpx.Response(200, json={"data": [item] if item else []})

        if request.url.path == "/helix/streams":
            user_ids = request.url.params.get_list("user_id")
            data = []
            if "19571641" in user_ids:
                data.append(
                    {
                        "user_id": "19571641",
                        "title": "Playing Fortnite",
                        "game_name": "Fortnite",
                        "viewer_count": 4321,
                        "started_at": "2026-12-29T18:00:00Z",
                    }
                )
            return httpx.Response(200, json={"data": data})

        if request.url.path == "/helix/search/channels":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "19571641",
                            "broadcaster_login": "ninja",
                            "display_name": "Ninja",
                            "thumbnail_url": "https://example.com/ninja.png",
                            "is_live": True,
                            "title": "Playing Fortnite",
                            "game_name": "Fortnite",
                            "started_at": "2026-12-29T18:00:00Z",
                        }
                    ]
                },
            )

        return httpx.Response(404)

    def _service(self, handler=None) -> TwitchService:
        return TwitchService(transport=httpx.MockTransport(handler or self._twitch_handler))

    def _post_json(self, url: str, data):
        return self.client.post(
            url, data=json.dumps(data), content_type="application/json", **self.auth_headers
        )

    def test_twitch_endpoints(self) -> None:
        with patch("streamers.views.get_twitch_service", return_value=self._service()):
            info = self.client.get("/api/twitch/streamers/ninja")
            self.assertEqual(info.status_code, 200)
            self.assertEqual(info.json()["data"]["twitch_id"], "19571641")

            missing = self.client.get("/api/twitch/streamers/nobody")
            self.assertEqual(missing.status_code, 404)

            live = self.client.get("/api/twitch/streamers/ninja/live")
            self.assertEqual(live.status_code, 200)
            self.assertTrue(live.json()["data"]["is_live"])
            self.assertEqual(live.json()["data"]["viewer_count"], 4321)

            offline = self.client.get("/api/twitch/streamers/rubius/live")
            self.assertEqual(offline.status_code, 200)
            self.assertFalse(offline.json()["data"]["is_live"])
            self.assertIsNone(offline.json()["data"]["title"])

            search = self.client.get("/api/twitch/search?username=ninja")
            self.assertEqual(search.status_code, 200)
            self.assertEqual(len(search.json()["data"]), 1)

            self.assertEqual(self.client.get("/api/twitch/search").status_code, 422)
            self.assertEqual(self.client.get("/api/twitch/search?username=%20%20").status_code, 422)
            self.assertEqual(
                self.client.get(f"/api/twitch/search?username={'a' * 101}").status_code, 422
            )

    def test_twitch_username_with_spaces_returns_specific_422_without_calling_twitch(self) -> None:
        called = False

        def fail_if_called(request: httpx.Request) -> httpx.Response:
            nonlocal called
            called = True
            return httpx.Response(500)

        with patch("streamers.views.get_twitch_service", return_value=self._service(fail_if_called)):
            for url in (
                "/api/twitch/streamers/el%20mariana",
                "/api/twitch/streamers/el%20mariana/live",
            ):
                with self.subTest(url=url):
                    res = self.client.get(url)
                    self.assertEqual(res.status_code, 422)
                    body = res.json()
                    self.assertFalse(body["success"])
                    self.assertEqual(body["errors"][0]["field"], "username")
                    self.assertIn("whitespace", body["errors"][0]["message"])

            fav_res = self._post_json(
                f"/api/users/{self.user.id}/streamers", {"username": "el mariana"}
            )
            self.assertEqual(fav_res.status_code, 422)
            self.assertIn("whitespace", fav_res.json()["errors"][0]["message"])

        self.assertFalse(called)

        # Search endpoint still accepts spaces
        with patch("streamers.views.get_twitch_service", return_value=self._service()):
            search_res = self.client.get("/api/twitch/search?username=el%20mariana")
            self.assertEqual(search_res.status_code, 200)

    def test_twitch_search_limit_param_forwarded_and_validated(self) -> None:
        seen_first: list[str | None] = []

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/helix/search/channels":
                seen_first.append(request.url.params.get("first"))
            return self._twitch_handler(request)

        with patch("streamers.views.get_twitch_service", return_value=self._service(handler)):
            res_default = self.client.get("/api/twitch/search?username=ninja")
            self.assertEqual(res_default.status_code, 200)

            res_custom = self.client.get("/api/twitch/search?username=ninja&limit=5")
            self.assertEqual(res_custom.status_code, 200)

            for bad_url in (
                "/api/twitch/search?username=ninja&limit=0",
                "/api/twitch/search?username=ninja&limit=101",
                "/api/twitch/search?username=ninja&limit=abc",
            ):
                with self.subTest(url=bad_url):
                    res_bad = self.client.get(bad_url)
                    self.assertEqual(res_bad.status_code, 422)
                    self.assertEqual(res_bad.json()["errors"][0]["field"], "limit")

        self.assertEqual(seen_first, ["20", "5"])

    def test_favorites_full_flow_and_live_filtering(self) -> None:
        with patch("streamers.views.get_twitch_service", return_value=self._service()):
            # Empty list initially
            empty_res = self.client.get(
                f"/api/users/{self.user.id}/streamers", **self.auth_headers
            )
            self.assertEqual(empty_res.status_code, 200)
            self.assertEqual(empty_res.json()["data"], [])

            # Add one online and one offline favorite
            add_ninja = self._post_json(
                f"/api/users/{self.user.id}/streamers", {"username": "  ninja  "}
            )
            self.assertEqual(add_ninja.status_code, 201)
            self.assertEqual(add_ninja.json()["data"]["twitch_id"], "19571641")

            add_rubius = self._post_json(
                f"/api/users/{self.user.id}/streamers", {"username": "rubius"}
            )
            self.assertEqual(add_rubius.status_code, 201)

            # Duplicate favorite -> 409
            dup = self._post_json(f"/api/users/{self.user.id}/streamers", {"username": "ninja"})
            self.assertEqual(dup.status_code, 409)

            # Unknown Twitch streamer -> 404
            unknown_streamer = self._post_json(
                f"/api/users/{self.user.id}/streamers", {"username": "nobody"}
            )
            self.assertEqual(unknown_streamer.status_code, 404)

            # Validation and bad JSON
            bad_val = self._post_json(f"/api/users/{self.user.id}/streamers", {"username": "   "})
            self.assertEqual(bad_val.status_code, 422)
            bad_json = self.client.post(
                f"/api/users/{self.user.id}/streamers",
                data="{bad",
                content_type="application/json",
                **self.auth_headers,
            )
            self.assertEqual(bad_json.status_code, 400)

            # List returns both
            list_res = self.client.get(
                f"/api/users/{self.user.id}/streamers", **self.auth_headers
            )
            self.assertEqual(list_res.status_code, 200)
            self.assertEqual(len(list_res.json()["data"]), 2)

            # /live returns only Ninja (not Rubius)
            live_res = self.client.get(
                f"/api/users/{self.user.id}/streamers/live", **self.auth_headers
            )
            self.assertEqual(live_res.status_code, 200)
            self.assertEqual(len(live_res.json()["data"]), 1)
            self.assertEqual(live_res.json()["data"][0]["username"], "ninja")

            # Remove favorite -> 204, second time -> 404
            del_res = self.client.delete(
                f"/api/users/{self.user.id}/streamers/19571641", **self.auth_headers
            )
            self.assertEqual(del_res.status_code, 204)
            del_again = self.client.delete(
                f"/api/users/{self.user.id}/streamers/19571641", **self.auth_headers
            )
            self.assertEqual(del_again.status_code, 404)

            # Now /live returns empty list
            live_empty = self.client.get(
                f"/api/users/{self.user.id}/streamers/live", **self.auth_headers
            )
            self.assertEqual(live_empty.status_code, 200)
            self.assertEqual(live_empty.json()["data"], [])

    def test_favorites_other_user_returns_403(self) -> None:
        with patch("streamers.views.get_twitch_service", return_value=self._service()):
            self.assertEqual(
                self.client.get("/api/users/missing/streamers", **self.auth_headers).status_code,
                403,
            )
            self.assertEqual(
                self.client.get(
                    "/api/users/missing/streamers/live", **self.auth_headers
                ).status_code,
                403,
            )
            self.assertEqual(
                self._post_json("/api/users/missing/streamers", {"username": "ninja"}).status_code,
                403,
            )
            self.assertEqual(
                self.client.delete(
                    "/api/users/missing/streamers/19571641", **self.auth_headers
                ).status_code,
                403,
            )

    def test_method_not_allowed_on_twitch_and_favorites_routes(self) -> None:
        for res in (
            self.client.post("/api/twitch/search"),
            self.client.post("/api/twitch/streamers/ninja"),
            self.client.delete("/api/twitch/streamers/ninja/live"),
            self.client.put(f"/api/users/{self.user.id}/streamers"),
            self.client.post(f"/api/users/{self.user.id}/streamers/live"),
            self.client.get(f"/api/users/{self.user.id}/streamers/19571641"),
        ):
            self.assertEqual(res.status_code, 405)
            self.assertEqual(res["Content-Type"], "application/json")
            self.assertIn("Allow", res)

    def test_twitch_errors_mapped_to_502_and_503(self) -> None:
        svc_502 = self._service(lambda r: httpx.Response(403))
        with patch("streamers.views.get_twitch_service", return_value=svc_502):
            self.assertEqual(self.client.get("/api/twitch/streamers/ninja").status_code, 502)

        svc_503 = self._service(
            lambda r: (_ for _ in ()).throw(httpx.ConnectError("down", request=r))
        )
        with patch("streamers.views.get_twitch_service", return_value=svc_503):
            self.assertEqual(self.client.get("/api/twitch/streamers/ninja").status_code, 503)

    def test_integrity_error_maps_to_conflict_in_favorite_service(self) -> None:
        fav_service = FavoriteStreamerService(UserService(), self._service())
        with patch.object(FavoriteStreamer.objects, "create", side_effect=IntegrityError("dup")):
            with self.assertRaises(ConflictError):
                fav_service.add(self.user.id, "ninja")

