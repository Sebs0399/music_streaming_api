import json
from unittest.mock import patch

from django.db import DatabaseError, IntegrityError
from django.test import Client, RequestFactory, TestCase

from streamers.auth import create_access_token
from streamers.exceptions import ConflictError
from streamers.middleware import json_not_found_handler, json_server_error_handler
from streamers.models import FavoriteStreamer, User
from streamers.services.user_service import UserService
from streamers.validators import UserInput


class HealthAndErrorHandlingTests(TestCase):
    def setUp(self) -> None:
        self.client = Client()
        self.factory = RequestFactory()

    def test_health_ok(self) -> None:
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok"})

    def test_health_method_not_allowed_returns_json(self) -> None:
        res = self.client.post("/health")
        self.assertEqual(res.status_code, 405)
        self.assertEqual(res["Content-Type"], "application/json")
        self.assertIn("Allow", res)
        self.assertFalse(res.json()["success"])

    def test_unknown_api_route_returns_json_404(self) -> None:
        res = self.client.get("/api/unknown/endpoint")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res["Content-Type"], "application/json")
        self.assertEqual(
            res.json(),
            {"success": False, "message": "Resource not found", "data": None},
        )

    def _headers_for(self, user: User) -> dict[str, str]:
        token, _ = create_access_token(user)
        return {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    def test_database_error_returns_safe_500_json(self) -> None:
        user = User.objects.create(name="Tester", email="t1@example.com", age=25)
        with patch.object(User, "to_dict", side_effect=DatabaseError("secret sql")):
            res = self.client.get("/api/users", **self._headers_for(user))
        self.assertEqual(res.status_code, 500)
        self.assertEqual(
            res.json(),
            {"success": False, "message": "Internal server error", "data": None},
        )
        self.assertNotIn("secret sql", res.content.decode("utf-8"))

    def test_unhandled_exception_returns_safe_500_json(self) -> None:
        user = User.objects.create(name="Tester", email="t2@example.com", age=25)
        with patch.object(User, "to_dict", side_effect=RuntimeError("boom detail")):
            res = self.client.get("/api/users", **self._headers_for(user))
        self.assertEqual(res.status_code, 500)
        self.assertEqual(
            res.json(),
            {"success": False, "message": "Internal server error", "data": None},
        )
        self.assertNotIn("boom detail", res.content.decode("utf-8"))

    def test_custom_django_error_handlers(self) -> None:
        req = self.factory.get("/missing")
        res404 = json_not_found_handler(req)
        self.assertEqual(res404.status_code, 404)
        self.assertFalse(json.loads(res404.content)["success"])

        res500 = json_server_error_handler(req)
        self.assertEqual(res500.status_code, 500)
        self.assertFalse(json.loads(res500.content)["success"])


class UserApiTests(TestCase):
    def setUp(self) -> None:
        self.client = Client()
        self.auth_user = User.objects.create(
            name="Admin Caller", email="caller@example.com", age=29
        )
        self.token, _ = create_access_token(self.auth_user)
        self.auth_headers = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}

    def _post_json(self, url: str, data, headers: dict[str, str] | None = None):
        return self.client.post(
            url,
            data=json.dumps(data),
            content_type="application/json",
            **(self.auth_headers if headers is None else headers),
        )

    def _put_json(self, url: str, data, headers: dict[str, str] | None = None):
        return self.client.put(
            url,
            data=json.dumps(data),
            content_type="application/json",
            **(self.auth_headers if headers is None else headers),
        )

    def _headers_for(self, user: User) -> dict[str, str]:
        token, _ = create_access_token(user)
        return {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    def test_list_users_returns_authenticated_user(self) -> None:
        res = self.client.get("/api/users", **self.auth_headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["message"], "Users retrieved successfully")
        self.assertEqual([u["id"] for u in res.json()["data"]], [self.auth_user.id])

    def test_user_crud_lifecycle(self) -> None:
        create_res = self._post_json(
            "/api/users",
            {"name": "  Sebastián  ", "email": "sebastian@example.com", "age": 27},
        )
        self.assertEqual(create_res.status_code, 201)
        created = create_res.json()
        self.assertTrue(created["success"])
        self.assertEqual(created["message"], "User created successfully")
        user_id = created["data"]["id"]
        self.assertEqual(created["data"]["name"], "Sebastián")
        self.assertEqual(created["data"]["email"], "sebastian@example.com")
        self.assertEqual(created["data"]["age"], 27)
        self.assertTrue(created["data"]["created_at"].endswith("Z"))
        self.assertTrue(created["data"]["updated_at"].endswith("Z"))

        user_headers = self._headers_for(User.objects.get(id=user_id))

        list_res = self.client.get("/api/users", **user_headers)
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual([u["id"] for u in list_res.json()["data"]], [user_id])

        get_res = self.client.get(f"/api/users/{user_id}", **user_headers)
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.json()["data"]["id"], user_id)

        put_res = self._put_json(
            f"/api/users/{user_id}",
            {"name": "Sebastian Castro", "email": "SEBASTIAN@example.com", "age": 28},
            headers=user_headers,
        )
        self.assertEqual(put_res.status_code, 200)
        self.assertEqual(put_res.json()["message"], "User updated successfully")
        self.assertEqual(put_res.json()["data"]["name"], "Sebastian Castro")
        self.assertEqual(put_res.json()["data"]["age"], 28)

        del_res = self.client.delete(f"/api/users/{user_id}", **user_headers)
        self.assertEqual(del_res.status_code, 204)
        self.assertEqual(del_res.content, b"")

        # Deleted user's token is no longer valid -> 401
        missing_res = self.client.get(f"/api/users/{user_id}", **user_headers)
        self.assertEqual(missing_res.status_code, 401)
        self.assertFalse(missing_res.json()["success"])

    def test_other_user_or_non_uuid_returns_403(self) -> None:
        for action in (
            lambda: self.client.get("/api/users/not-a-uuid", **self.auth_headers),
            lambda: self._put_json(
                "/api/users/not-a-uuid",
                {"name": "Test", "email": "t@example.com", "age": 20},
            ),
            lambda: self.client.delete("/api/users/not-a-uuid", **self.auth_headers),
        ):
            res = action()
            self.assertEqual(res.status_code, 403)
            self.assertFalse(res.json()["success"])

    def test_duplicate_email_case_insensitive_returns_409(self) -> None:
        self._post_json("/api/users", {"name": "Alice", "email": "alice@example.com", "age": 30})
        dup = self._post_json(
            "/api/users", {"name": "Alice 2", "email": "ALICE@example.com", "age": 25}
        )
        self.assertEqual(dup.status_code, 409)
        self.assertFalse(dup.json()["success"])

        bob_id = self._post_json(
            "/api/users", {"name": "Bob", "email": "bob@example.com", "age": 22}
        ).json()["data"]["id"]
        bob_headers = self._headers_for(User.objects.get(id=bob_id))
        put_dup = self._put_json(
            f"/api/users/{bob_id}",
            {"name": "Bob", "email": "Alice@Example.com", "age": 22},
            headers=bob_headers,
        )
        self.assertEqual(put_dup.status_code, 409)

    def test_user_validation_and_bad_json_errors(self) -> None:
        for payload in (
            {},
            {"name": "  ", "email": "bad", "age": -1},
            {"name": "Ok", "email": "ok@example.com", "age": True},
            {"name": "Ok", "email": "ok@example.com", "age": 151},
        ):
            with self.subTest(payload=payload):
                res = self._post_json("/api/users", payload)
                self.assertEqual(res.status_code, 422)
                self.assertEqual(res.json()["message"], "Validation error")
                self.assertTrue(res.json()["errors"])

        bad_put = self._put_json(
            f"/api/users/{self.auth_user.id}", {"name": "", "email": "bad", "age": "x"}
        )
        self.assertEqual(bad_put.status_code, 422)

        for raw in ("", "{not-json", '["list"]'):
            res = self.client.post(
                "/api/users", data=raw, content_type="application/json", **self.auth_headers
            )
            self.assertEqual(res.status_code, 400)
            self.assertFalse(res.json()["success"])

    def test_method_not_allowed_on_users_routes(self) -> None:
        col_res = self.client.delete("/api/users", **self.auth_headers)
        self.assertEqual(col_res.status_code, 405)
        self.assertEqual(col_res["Content-Type"], "application/json")
        self.assertIn("Allow", col_res)

        det_res = self.client.post(f"/api/users/{self.auth_user.id}", **self.auth_headers)
        self.assertEqual(det_res.status_code, 405)
        self.assertEqual(det_res["Content-Type"], "application/json")

    def test_delete_user_cascades_favorite_streamers(self) -> None:
        user = User.objects.create(name="Owner", email="owner@example.com", age=25)
        FavoriteStreamer.objects.create(
            user=user, twitch_id="12345", username="rubius", display_name="Rubius"
        )
        res = self.client.delete(f"/api/users/{user.id}", **self._headers_for(user))
        self.assertEqual(res.status_code, 204)
        self.assertEqual(FavoriteStreamer.objects.count(), 0)

    def test_integrity_error_maps_to_conflict_in_service(self) -> None:
        service = UserService()
        data = UserInput(name="Test", email="race@example.com", age=25)
        with patch.object(User.objects, "create", side_effect=IntegrityError("dup")):
            with self.assertRaises(ConflictError):
                service.create(data)

        user = User.objects.create(name="Existing", email="existing@example.com", age=25)
        with patch.object(User, "save", side_effect=IntegrityError("dup")):
            with self.assertRaises(ConflictError):
                service.update(user.id, data)

