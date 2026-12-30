from django.test import RequestFactory, SimpleTestCase

from streamers.exceptions import BadRequestError, ValidationApiError
from streamers.validators import (
    parse_json_body,
    validate_favorite_streamer_payload,
    validate_search_limit,
    validate_search_params,
    validate_search_query,
    validate_twitch_username,
    validate_user_payload,
)


class ValidatorUnitTests(SimpleTestCase):
    def setUp(self) -> None:
        self.factory = RequestFactory()

    def test_parse_json_body_valid_object(self) -> None:
        req = self.factory.post(
            "/api/users",
            data='{"name": "Ana"}',
            content_type="application/json",
        )
        self.assertEqual(parse_json_body(req), {"name": "Ana"})

    def test_parse_json_body_rejects_invalid_inputs(self) -> None:
        invalid_bodies = [
            b"",
            b"{invalid",
            b"\xff\xfe",
            b'["a", "b"]',
            b'"just a string"',
            b"123",
            b"null",
        ]
        for body in invalid_bodies:
            with self.subTest(body=body):
                req = self.factory.post(
                    "/api/users", data=body, content_type="application/json"
                )
                with self.assertRaises(BadRequestError):
                    parse_json_body(req)

    def test_validate_user_payload_valid_and_boundary_ages(self) -> None:
        parsed = validate_user_payload(
            {"name": "  Sebastián  ", "email": "  sebas@example.com  ", "age": 0}
        )
        self.assertEqual(parsed.name, "Sebastián")
        self.assertEqual(parsed.email, "sebas@example.com")
        self.assertEqual(parsed.age, 0)

        parsed_max = validate_user_payload(
            {"name": "Max", "email": "max@example.com", "age": 150}
        )
        self.assertEqual(parsed_max.age, 150)

    def test_validate_user_payload_collects_multiple_errors(self) -> None:
        with self.assertRaises(ValidationApiError) as ctx:
            validate_user_payload({})
        fields = {e["field"] for e in ctx.exception.errors}
        self.assertEqual(fields, {"name", "email", "age"})

    def test_validate_user_payload_invalid_field_values(self) -> None:
        cases = [
            ({"name": "   ", "email": "a@b.com", "age": 20}, "name"),
            ({"name": 123, "email": "a@b.com", "age": 20}, "name"),
            ({"name": "x" * 101, "email": "a@b.com", "age": 20}, "name"),
            ({"name": "Ok", "email": "   ", "age": 20}, "email"),
            ({"name": "Ok", "email": 123, "age": 20}, "email"),
            ({"name": "Ok", "email": "not-an-email", "age": 20}, "email"),
            ({"name": "Ok", "email": "a" * 245 + "@example.com", "age": 20}, "email"),
            ({"name": "Ok", "email": "a@b.com", "age": True}, "age"),
            ({"name": "Ok", "email": "a@b.com", "age": False}, "age"),
            ({"name": "Ok", "email": "a@b.com", "age": 20.5}, "age"),
            ({"name": "Ok", "email": "a@b.com", "age": "20"}, "age"),
            ({"name": "Ok", "email": "a@b.com", "age": -1}, "age"),
            ({"name": "Ok", "email": "a@b.com", "age": 151}, "age"),
        ]
        for payload, expected_field in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(ValidationApiError) as ctx:
                    validate_user_payload(payload)
                self.assertIn(expected_field, {e["field"] for e in ctx.exception.errors})

    def test_validate_twitch_username(self) -> None:
        self.assertEqual(validate_twitch_username("  El_Mariana99  "), "El_Mariana99")

        with self.assertRaises(ValidationApiError) as blank_ctx:
            validate_twitch_username("   ")
        self.assertIn("blank", blank_ctx.exception.errors[0]["message"])

        for bad in ("el mariana", "el\tmariana", "a b c"):
            with self.subTest(username=bad):
                with self.assertRaises(ValidationApiError) as ws_ctx:
                    validate_twitch_username(bad)
                self.assertIn("whitespace", ws_ctx.exception.errors[0]["message"])

        for bad in ("bad@name!", "el-mariana", "a" * 26):
            with self.subTest(username=bad):
                with self.assertRaises(ValidationApiError) as fmt_ctx:
                    validate_twitch_username(bad)
                self.assertIn("letters, numbers, and underscores", fmt_ctx.exception.errors[0]["message"])

    def test_validate_favorite_streamer_payload(self) -> None:
        ok = validate_favorite_streamer_payload({"username": "  rubius  "})
        self.assertEqual(ok.username, "rubius")

        for bad in (
            {},
            {"username": 99},
            {"username": "   "},
            {"username": "el mariana"},
            {"username": "a" * 26},
            {"username": "a" * 51},
        ):
            with self.subTest(payload=bad):
                with self.assertRaises(ValidationApiError) as ctx:
                    validate_favorite_streamer_payload(bad)
                self.assertEqual(ctx.exception.errors[0]["field"], "username")

    def test_validate_search_query(self) -> None:
        ok_req = self.factory.get("/api/twitch/search", {"username": "  ibai  "})
        self.assertEqual(validate_search_query(ok_req), "ibai")

        bad_queries = [
            {},
            {"username": ""},
            {"username": "   "},
            {"username": "a" * 101},
        ]
        for params in bad_queries:
            with self.subTest(params=params):
                req = self.factory.get("/api/twitch/search", params)
                with self.assertRaises(ValidationApiError) as ctx:
                    validate_search_query(req)
                self.assertEqual(ctx.exception.errors[0]["field"], "username")

    def test_validate_search_limit_and_combined_params(self) -> None:
        default_req = self.factory.get("/api/twitch/search", {"username": "ninja"})
        self.assertEqual(validate_search_limit(default_req), 20)
        self.assertEqual(validate_search_params(default_req), ("ninja", 20))

        for raw, expected in (("1", 1), (" 15 ", 15), ("100", 100)):
            with self.subTest(limit=raw):
                req = self.factory.get("/api/twitch/search", {"username": "ninja", "limit": raw})
                self.assertEqual(validate_search_params(req), ("ninja", expected))

        for bad_limit in ("", "   ", "abc", "2.5", "0", "-5", "101"):
            with self.subTest(bad_limit=bad_limit):
                req = self.factory.get(
                    "/api/twitch/search", {"username": "ninja", "limit": bad_limit}
                )
                with self.assertRaises(ValidationApiError) as ctx:
                    validate_search_limit(req)
                self.assertEqual(ctx.exception.errors[0]["field"], "limit")

        both_bad = self.factory.get("/api/twitch/search", {"limit": "200"})
        with self.assertRaises(ValidationApiError) as both_ctx:
            validate_search_params(both_bad)
        self.assertEqual({e["field"] for e in both_ctx.exception.errors}, {"username", "limit"})

