import importlib
import os
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

import config.settings as app_settings


class SettingsSecurityTests(SimpleTestCase):
    def _reload_settings(self, env: dict[str, str]):
        with patch.dict(os.environ, env, clear=False):
            # Ensure keys removed in a test stay absent even if set locally.
            if "DJANGO_SECRET_KEY" not in env:
                os.environ.pop("DJANGO_SECRET_KEY", None)
            with patch("dotenv.load_dotenv"):
                return importlib.reload(app_settings)

    def tearDown(self) -> None:
        # Restore settings module to the normal environment after each test.
        importlib.reload(app_settings)

    def test_production_without_secret_key_raises(self) -> None:
        with self.assertRaises(ImproperlyConfigured):
            self._reload_settings({"APP_ENV": "production"})

    def test_production_with_blank_or_dev_secret_key_raises(self) -> None:
        for bad_key in ("", "   ", "django-insecure-dev-only-change-me-in-production"):
            with self.subTest(bad_key=bad_key):
                with self.assertRaises(ImproperlyConfigured):
                    self._reload_settings(
                        {"APP_ENV": "production", "DJANGO_SECRET_KEY": bad_key}
                    )

    def test_production_with_real_secret_key_succeeds(self) -> None:
        mod = self._reload_settings(
            {"APP_ENV": "production", "DJANGO_SECRET_KEY": "prod-real-secret-value"}
        )
        self.assertEqual(mod.SECRET_KEY, "prod-real-secret-value")

    def test_development_falls_back_to_dev_secret_key(self) -> None:
        mod = self._reload_settings({"APP_ENV": "development"})
        self.assertEqual(mod.SECRET_KEY, mod._DEV_SECRET_KEY)

