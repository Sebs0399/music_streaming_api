import httpx
from django.test import SimpleTestCase, override_settings

from streamers.exceptions import (
    ExternalServiceError,
    ExternalServiceUnavailableError,
    NotFoundError,
)
from streamers.services.twitch_service import TwitchService


@override_settings(
    TWITCH_CLIENT_ID="test-id",
    TWITCH_CLIENT_SECRET="test-secret",
)
class TwitchServiceTests(SimpleTestCase):
    def test_token_is_cached_and_cleared_properly(self) -> None:
        calls = {"auth": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/oauth2/token":
                calls["auth"] += 1
                return httpx.Response(
                    200, json={"access_token": f"tok-{calls['auth']}", "expires_in": 3600}
                )
            return httpx.Response(
                200, json={"data": [{"id": "1", "login": "ninja", "display_name": "Ninja"}]}
            )

        svc = TwitchService(transport=httpx.MockTransport(handler))
        svc.get_streamer("ninja")
        svc.get_streamer("ninja")
        self.assertEqual(calls["auth"], 1)

        svc.clear_token_cache()
        svc.get_streamer("ninja")
        self.assertEqual(calls["auth"], 2)

    def test_retry_once_on_401_and_fail_on_double_401(self) -> None:
        calls = {"auth": 0, "users": 0}

        def retry_ok(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/oauth2/token":
                calls["auth"] += 1
                return httpx.Response(
                    200, json={"access_token": f"tok-{calls['auth']}", "expires_in": 3600}
                )
            calls["users"] += 1
            if calls["users"] == 1:
                return httpx.Response(401)
            return httpx.Response(
                200, json={"data": [{"id": "1", "login": "ninja", "display_name": "Ninja"}]}
            )

        svc = TwitchService(transport=httpx.MockTransport(retry_ok))
        info = svc.get_streamer("ninja")
        self.assertEqual(info.username, "ninja")
        self.assertEqual(calls["auth"], 2)

        def always_401(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/oauth2/token":
                return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
            return httpx.Response(401)

        svc_fail = TwitchService(transport=httpx.MockTransport(always_401))
        with self.assertRaises(ExternalServiceError):
            svc_fail.get_streamer("ninja")

    @override_settings(TWITCH_CLIENT_ID="", TWITCH_CLIENT_SECRET="")
    def test_missing_credentials_raises_503(self) -> None:
        svc = TwitchService(transport=httpx.MockTransport(lambda r: httpx.Response(200)))
        with self.assertRaises(ExternalServiceUnavailableError):
            svc.get_streamer("ninja")

    def test_auth_errors_map_to_502_or_503(self) -> None:
        for status in (400, 401, 403, 500):
            with self.subTest(status=status):
                svc = TwitchService(
                    transport=httpx.MockTransport(lambda r, s=status: httpx.Response(s))
                )
                with self.assertRaises(ExternalServiceError):
                    svc.get_streamer("ninja")

        bad_json = TwitchService(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, text="not-json"))
        )
        with self.assertRaises(ExternalServiceError):
            bad_json.get_streamer("ninja")

        missing_token = TwitchService(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"expires_in": 100}))
        )
        with self.assertRaises(ExternalServiceError):
            missing_token.get_streamer("ninja")

        def auth_timeout(request: httpx.Request) -> httpx.Response:
            raise httpx.TimeoutException("timed out", request=request)

        timeout_svc = TwitchService(transport=httpx.MockTransport(auth_timeout))
        with self.assertRaises(ExternalServiceUnavailableError):
            timeout_svc.get_streamer("ninja")

    def test_helix_errors_map_to_502_or_503(self) -> None:
        def make_svc(response_factory):
            def handler(request: httpx.Request) -> httpx.Response:
                if request.url.path == "/oauth2/token":
                    return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
                return response_factory(request)

            return TwitchService(transport=httpx.MockTransport(handler))

        for status in (429, 500, 503):
            with self.subTest(status=status):
                with self.assertRaises(ExternalServiceUnavailableError):
                    make_svc(lambda r, s=status: httpx.Response(s)).get_streamer("ninja")

        for status in (400, 404):
            with self.subTest(status=status):
                with self.assertRaises(ExternalServiceError):
                    make_svc(lambda r, s=status: httpx.Response(s)).get_streamer("ninja")

        with self.assertRaises(ExternalServiceError):
            make_svc(lambda r: httpx.Response(200, text="not-json")).get_streamer("ninja")

        def api_down(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("down", request=request)

        with self.assertRaises(ExternalServiceUnavailableError):
            make_svc(api_down).get_streamer("ninja")

    def test_offline_live_status_and_not_found(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/oauth2/token":
                return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
            if request.url.path == "/helix/users":
                login = request.url.params.get("login")
                if login == "offline_user":
                    return httpx.Response(
                        200,
                        json={
                            "data": [
                                {"id": "99", "login": "offline_user", "display_name": "Offline"}
                            ]
                        },
                    )
                return httpx.Response(200, json={"data": []})
            return httpx.Response(200, json={"data": []})

        svc = TwitchService(transport=httpx.MockTransport(handler))
        status = svc.get_live_status("offline_user")
        self.assertFalse(status.is_live)
        self.assertIsNone(status.title)
        self.assertIsNone(status.game_name)
        self.assertIsNone(status.viewer_count)
        self.assertIsNone(status.started_at)

        with self.assertRaises(NotFoundError):
            svc.get_streamer("nobody")

    def test_get_live_statuses_empty_and_chunking_over_100(self) -> None:
        chunk_sizes: list[int] = []

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/oauth2/token":
                return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
            if request.url.path == "/helix/streams":
                ids = request.url.params.get_list("user_id")
                chunk_sizes.append(len(ids))
                data = [
                    {"user_id": "104", "title": "Last stream", "game_name": "Chat", "viewer_count": 7}
                ] if "104" in ids else []
                return httpx.Response(200, json={"data": data})
            return httpx.Response(404)

        svc = TwitchService(transport=httpx.MockTransport(handler))
        self.assertEqual(svc.get_live_statuses([]), [])
        self.assertEqual(chunk_sizes, [])

        streamers = [
            {"twitch_id": str(i), "username": f"u{i}", "display_name": f"U{i}"}
            for i in range(105)
        ]
        statuses = svc.get_live_statuses(streamers)
        self.assertEqual(chunk_sizes, [100, 5])
        self.assertEqual(len(statuses), 105)
        live = [s for s in statuses if s.is_live]
        self.assertEqual(len(live), 1)
        self.assertEqual(live[0].twitch_id, "104")

