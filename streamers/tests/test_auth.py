import json
import time

from django.test import Client, TestCase

from streamers.auth import create_access_token, decode_access_token
from streamers.exceptions import UnauthorizedError
from streamers.models import User


class JwtAuthAndAuthorizationTests(TestCase):
    def setUp(self) -> None:
        self.client = Client()

    def _post_json(self, url: str, data, token: str | None = None):
        headers = {}
        if token:
            headers["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        return self.client.post(
            url, data=json.dumps(data), content_type="application/json", **headers
        )

    def _auth_header(self, token: str) -> dict[str, str]:
        return {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    def _register(self, name: str, email: str, age: int = 27, password: str = "StrongPass123!"):
        res = self._post_json(
            "/api/auth/register",
            {"name": name, "email": email, "age": age, "password": password},
        )
        self.assertEqual(res.status_code, 201)
        return res.json()["data"]

    def test_register_hashes_password_and_hides_it_from_response(self) -> None:
        data = self._register("Sebastián", "sebas@example.com", 27, "MySecretPass99")
        self.assertEqual(data["token_type"], "Bearer")
        self.assertIn("access_token", data)
        self.assertNotIn("password", data["user"])

        db_user = User.objects.get(id=data["user"]["id"])
        self.assertNotEqual(db_user.password, "MySecretPass99")
        self.assertTrue(db_user.password.startswith("pbkdf2_"))

        # Duplicate email (case-insensitive) -> 409
        dup = self._post_json(
            "/api/auth/register",
            {"name": "Other", "email": "SEBAS@example.com", "age": 20, "password": "AnotherPass123"},
        )
        self.assertEqual(dup.status_code, 409)

    def test_register_and_login_validation_errors(self) -> None:
        weak = self._post_json(
            "/api/auth/register",
            {"name": "A", "email": "a@example.com", "age": 20, "password": "short"},
        )
        self.assertEqual(weak.status_code, 422)
        self.assertEqual(weak.json()["errors"][0]["field"], "password")

        bad_login = self._post_json("/api/auth/login", {"email": "not-email", "password": ""})
        self.assertEqual(bad_login.status_code, 422)
        self.assertEqual({e["field"] for e in bad_login.json()["errors"]}, {"email", "password"})

    def test_login_success_and_failures(self) -> None:
        self._register("Alice", "alice@example.com", 30, "CorrectHorse99")

        ok = self._post_json(
            "/api/auth/login", {"email": "ALICE@example.com", "password": "CorrectHorse99"}
        )
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.json()["success"])
        self.assertIn("access_token", ok.json()["data"])
        self.assertNotIn("password", ok.json()["data"]["user"])

        wrong_pw = self._post_json(
            "/api/auth/login", {"email": "alice@example.com", "password": "WrongPassword"}
        )
        self.assertEqual(wrong_pw.status_code, 401)

        unknown = self._post_json(
            "/api/auth/login", {"email": "nobody@example.com", "password": "WrongPassword"}
        )
        self.assertEqual(unknown.status_code, 401)

        # Legacy user without password cannot log in
        User.objects.create(name="Legacy", email="legacy@example.com", age=25, password="")
        legacy = self._post_json(
            "/api/auth/login", {"email": "legacy@example.com", "password": "AnyPassword1"}
        )
        self.assertEqual(legacy.status_code, 401)

    def test_auth_me_and_token_verification_edges(self) -> None:
        reg = self._register("Bob", "bob@example.com", 22)
        token = reg["access_token"]
        user_id = reg["user"]["id"]

        me = self.client.get("/api/auth/me", **self._auth_header(token))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["data"]["id"], user_id)

        # Missing header -> 401
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

        # Wrong scheme -> 401
        self.assertEqual(
            self.client.get("/api/auth/me", HTTP_AUTHORIZATION=f"Basic {token}").status_code, 401
        )

        # Tampered token -> 401
        tampered = token[:-2] + ("AA" if token[-2:] != "AA" else "BB")
        self.assertEqual(
            self.client.get("/api/auth/me", **self._auth_header(tampered)).status_code, 401
        )

        # Expired token -> 401
        user = User.objects.get(id=user_id)
        expired_token, _ = create_access_token(user, expires_in=-10)
        exp_res = self.client.get("/api/auth/me", **self._auth_header(expired_token))
        self.assertEqual(exp_res.status_code, 401)
        self.assertIn("expired", exp_res.json()["message"].lower())

        # Malformed token -> 401
        with self.assertRaises(UnauthorizedError):
            decode_access_token("not-a-jwt")

        # Valid token for deleted user -> 401
        user.delete()
        self.assertEqual(
            self.client.get("/api/auth/me", **self._auth_header(token)).status_code, 401
        )

    def test_authorization_prevents_accessing_other_users_resources(self) -> None:
        alice = self._register("Alice", "alice@example.com", 30)
        bob = self._register("Bob", "bob@example.com", 25)
        alice_headers = self._auth_header(alice["access_token"])
        bob_id = bob["user"]["id"]

        # GET /api/users only returns the authenticated user (no leak of Bob)
        list_res = self.client.get("/api/users", **alice_headers)
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual([u["id"] for u in list_res.json()["data"]], [alice["user"]["id"]])

        # Alice cannot access or mutate Bob's profile or favorites -> 403
        for res in (
            self.client.get(f"/api/users/{bob_id}", **alice_headers),
            self.client.put(
                f"/api/users/{bob_id}",
                data=json.dumps({"name": "Hacked", "email": "h@example.com", "age": 99}),
                content_type="application/json",
                **alice_headers,
            ),
            self.client.delete(f"/api/users/{bob_id}", **alice_headers),
            self.client.get(f"/api/users/{bob_id}/streamers", **alice_headers),
            self.client.get(f"/api/users/{bob_id}/streamers/live", **alice_headers),
            self.client.post(
                f"/api/users/{bob_id}/streamers",
                data=json.dumps({"username": "ninja"}),
                content_type="application/json",
                **alice_headers,
            ),
            self.client.delete(f"/api/users/{bob_id}/streamers/19571641", **alice_headers),
        ):
            self.assertEqual(res.status_code, 403)
            self.assertFalse(res.json()["success"])

    def test_protected_routes_require_token(self) -> None:
        for res in (
            self.client.get("/api/users"),
            self._post_json("/api/users", {"name": "X", "email": "x@example.com", "age": 20}),
            self.client.get("/api/users/some-id"),
            self.client.put(
                "/api/users/some-id",
                data=json.dumps({"name": "X", "email": "x@example.com", "age": 20}),
                content_type="application/json",
            ),
            self.client.delete("/api/users/some-id"),
            self.client.get("/api/users/some-id/streamers"),
            self.client.get("/api/users/some-id/streamers/live"),
            self._post_json("/api/users/some-id/streamers", {"username": "ninja"}),
            self.client.delete("/api/users/some-id/streamers/123"),
        ):
            self.assertEqual(res.status_code, 401)

