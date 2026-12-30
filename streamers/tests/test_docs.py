from django.test import Client, SimpleTestCase


class SwaggerDocsTests(SimpleTestCase):
    def setUp(self) -> None:
        self.client = Client()

    def test_root_and_docs_serve_swagger_ui_html(self) -> None:
        for url in ("/", "/docs"):
            with self.subTest(url=url):
                res = self.client.get(url)
                self.assertEqual(res.status_code, 200)
                self.assertIn("text/html", res["Content-Type"])
                body = res.content.decode("utf-8")
                self.assertIn("swagger-ui", body)
                self.assertIn("/openapi.json", body)

    def test_openapi_schema_lists_all_api_paths(self) -> None:
        res = self.client.get("/openapi.json")
        self.assertEqual(res.status_code, 200)
        schema = res.json()
        self.assertEqual(schema["openapi"], "3.0.3")
        self.assertNotIn("servers", schema)
        expected_paths = {
            "/health",
            "/api/users",
            "/api/users/{user_id}",
            "/api/users/{user_id}/streamers",
            "/api/users/{user_id}/streamers/live",
            "/api/users/{user_id}/streamers/{twitch_id}",
            "/api/twitch/search",
            "/api/twitch/streamers/{username}",
            "/api/twitch/streamers/{username}/live",
        }
        self.assertEqual(set(schema["paths"].keys()), expected_paths)

    def test_all_operations_use_view_decorator_summary(self) -> None:
        from streamers import views

        schema = self.client.get("/openapi.json").json()
        self.assertEqual(
            schema["paths"]["/health"]["get"]["summary"],
            views.health_view.openapi_summary,
        )
        self.assertEqual(
            schema["paths"]["/api/users"]["post"]["summary"],
            views.UsersCollectionView.post.openapi_summary,
        )
        for path, methods in schema["paths"].items():
            for method, operation in methods.items():
                if method == "parameters":
                    continue
                with self.subTest(path=path, method=method):
                    self.assertTrue(operation.get("summary"))

    def test_docs_routes_reject_post(self) -> None:
        for url in ("/", "/docs", "/openapi.json"):
            with self.subTest(url=url):
                res = self.client.post(url)
                self.assertEqual(res.status_code, 405)

