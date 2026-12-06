import importlib
import os
import re
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

import manage
import sekyu.asgi as sekyu_asgi
import sekyu.settings as sekyu_settings
import sekyu.wsgi as sekyu_wsgi
from accounts.models import CustomUser


class ProjectConfigurationAndStructureTests(TestCase):
    def test_settings_postgresql_and_security_defaults(self):
        self.assertEqual(settings.DATABASES["default"]["ENGINE"], "django.db.backends.postgresql")
        self.assertNotIn("sqlite", settings.DATABASES["default"]["ENGINE"].lower())
        self.assertEqual(settings.AUTH_USER_MODEL, "accounts.CustomUser")
        self.assertEqual(settings.TIME_ZONE, "Asia/Manila")
        self.assertEqual(settings.LOGIN_URL, "login")
        self.assertEqual(settings.LOGIN_REDIRECT_URL, "dashboard")
        self.assertEqual(settings.LOGOUT_REDIRECT_URL, "login")
        self.assertIn("accounts.backends.EmailOrUsernameModelBackend", settings.AUTHENTICATION_BACKENDS)
        self.assertIn("whitenoise.middleware.WhiteNoiseMiddleware", settings.MIDDLEWARE)
        self.assertEqual(settings.SECURE_PROXY_SSL_HEADER, ("HTTP_X_FORWARDED_PROTO", "https"))
        self.assertTrue(settings.STATICFILES_DIRS)

    def test_sqlite_rejection_and_env_fallback_in_settings(self):
        # Verify SQLite is blocked when DB_ENGINE points to sqlite and fallback is disabled
        with patch.dict(
            os.environ,
            {
                "DB_ENGINE": "django.db.backends.sqlite3",
                "ENABLE_SQLITE_FALLBACK": "False",
            },
        ):
            with self.assertRaises(ImproperlyConfigured):
                importlib.reload(sekyu_settings)

        # Verify fallback .env parser branch when dotenv import fails (both with and without .env)
        import sys

        with patch.dict(os.environ, {"DB_ENGINE": "django.db.backends.postgresql"}):
            with patch.dict(sys.modules, {"dotenv": None}):
                importlib.reload(sekyu_settings)
                with patch("pathlib.Path.exists", return_value=False):
                    importlib.reload(sekyu_settings)

        # Verify missing DJANGO_SECRET_KEY raises ImproperlyConfigured
        with patch.dict(
            os.environ,
            {"DB_ENGINE": "django.db.backends.postgresql", "DJANGO_SECRET_KEY": ""},
        ):
            with patch("pathlib.Path.exists", return_value=False):
                with patch.dict(sys.modules, {"dotenv": None}):
                    with self.assertRaises(ImproperlyConfigured):
                        importlib.reload(sekyu_settings)

        # Verify DEBUG defaults to False when DJANGO_DEBUG is unset
        clean_env = os.environ.copy()
        clean_env.pop("DJANGO_DEBUG", None)
        clean_env["DB_ENGINE"] = "django.db.backends.postgresql"
        clean_env["DJANGO_SECRET_KEY"] = "test-env-secret-key-for-settings-check"
        with patch.dict(os.environ, clean_env, clear=True):
            with patch("pathlib.Path.exists", return_value=False):
                with patch.dict(sys.modules, {"dotenv": None}):
                    importlib.reload(sekyu_settings)
                    self.assertFalse(sekyu_settings.DEBUG)

        # Verify Render hostname auto-configures ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, and secure cookies
        render_env = clean_env.copy()
        render_env["RENDER"] = "true"
        render_env["RENDER_EXTERNAL_HOSTNAME"] = "sekyu-demo.onrender.com"
        with patch.dict(os.environ, render_env, clear=True):
            with patch("pathlib.Path.exists", return_value=False):
                with patch.dict(sys.modules, {"dotenv": None}):
                    importlib.reload(sekyu_settings)
                    self.assertIn("sekyu-demo.onrender.com", sekyu_settings.ALLOWED_HOSTS)
                    self.assertIn("https://sekyu-demo.onrender.com", sekyu_settings.CSRF_TRUSTED_ORIGINS)
                    self.assertTrue(sekyu_settings.SESSION_COOKIE_SECURE)
                    self.assertTrue(sekyu_settings.CSRF_COOKIE_SECURE)

        # Restore clean module state
        with patch.dict(os.environ, {"DB_ENGINE": "django.db.backends.postgresql"}):
            importlib.reload(sekyu_settings)

    def test_asgi_wsgi_and_manage_entrypoint(self):
        self.assertTrue(callable(sekyu_wsgi.application))
        self.assertTrue(callable(sekyu_asgi.application))

        with patch("django.core.management.execute_from_command_line") as mock_exec:
            with patch("sys.argv", ["manage.py", "check"]):
                manage.main()
                mock_exec.assert_called_once_with(["manage.py", "check"])

        # Reload urls with DEBUG=True and DEBUG=False to cover static media branch
        import sekyu.urls as sekyu_urls

        with self.settings(DEBUG=True):
            importlib.reload(sekyu_urls)
        with self.settings(DEBUG=False):
            importlib.reload(sekyu_urls)
        importlib.reload(sekyu_urls)

    def test_project_files_static_branding_and_bootstrap_cdn(self):
        base_dir = Path(settings.BASE_DIR)

        for rel in (
            "README.md",
            "PRODUCT.md",
            "requirements.txt",
            "build.sh",
            ".python-version",
            ".gitignore",
            ".coveragerc",
            ".env.example",
            "static/css/sekyu.css",
            "static/css/landing.css",
            "static/css/tutorial.css",
            "static/js/landing.js",
            "static/js/tutorial.js",
            "static/img/sekyu-logo.png",
            "static/img/favicon.ico",
            "static/img/favicon.png",
            "static/img/apple-touch-icon.png",
        ):
            self.assertTrue((base_dir / rel).exists(), f"Missing expected project file: {rel}")

        gi = (base_dir / ".gitignore").read_text(encoding="utf-8")
        for entry in ("__pycache__/", ".venv/", "venv/", ".env", ".coverage", "htmlcov/"):
            self.assertIn(entry, gi)
        self.assertNotIn("requirements.txt", gi)

        readme = (base_dir / "README.md").read_text(encoding="utf-8")
        self.assertIn("John Devinrey A. Molina", readme)
        self.assertIn("manage.py migrate", readme)
        self.assertIn("manage.py runserver", readme)

        base_html = (base_dir / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertIn("cdn.jsdelivr.net/npm/bootstrap@5", base_html)
        self.assertIn("bootstrap.min.css", base_html)
        self.assertIn("bootstrap.bundle.min.js", base_html)
        self.assertIn("img/favicon.ico", base_html)
        self.assertIn("img/sekyu-logo.png", base_html)
        self.assertIn("css/sekyu.css", base_html)

        local_bootstrap = [
            p for p in base_dir.rglob("*bootstrap*") if ".venv" not in p.parts and "venv" not in p.parts
        ]
        self.assertEqual(local_bootstrap, [])

        template_files = [
            "403.html",
            "404.html",
            "registration/login.html",
            "registration/signup.html",
            "accounts/profile.html",
            "accounts/profile_edit.html",
            "dashboard/resident_dashboard.html",
            "dashboard/guard_dashboard.html",
            "dashboard/admin_dashboard.html",
            "households/household_list.html",
            "households/household_form.html",
            "households/household_confirm_delete.html",
            "households/admin_household_list.html",
            "vehicles/vehicle_list.html",
            "vehicles/vehicle_form.html",
            "vehicles/vehicle_confirm_delete.html",
            "vehicles/vehicle_directory.html",
            "passes/pass_list.html",
            "passes/pass_form.html",
            "passes/pass_detail.html",
            "passes/pass_confirm_delete.html",
            "passes/guard_validate.html",
            "passes/guard_walkin.html",
            "passes/gate_logs.html",
            "announcements/announcement_list.html",
            "announcements/announcement_form.html",
            "announcements/announcement_confirm_delete.html",
            "landing/home.html",
        ]
        for rel_path in template_files:
            text = (base_dir / "templates" / rel_path).read_text(encoding="utf-8")
            self.assertIn('{% extends "base.html" %}', text)
            self.assertNotRegex(text, r"\{\{\s*form(\.as_p|\.as_table|\.as_ul)?\s*\}\}")
            self.assertNotIn("|safe", text)

        # Ensure modular landing partials also contain zero |safe filters
        for partial_name in (
            "hero.html",
            "problem_solution.html",
            "features.html",
            "how_it_works.html",
            "roles.html",
            "trust_compliance.html",
            "cta_banner.html",
        ):
            partial_text = (
                base_dir / "templates" / "landing" / "partials" / partial_name
            ).read_text(encoding="utf-8")
            self.assertNotIn("|safe", partial_text)

        # Ensure shared navigation tutorial partial also contains zero |safe filters
        tutorial_partial = (
            base_dir / "templates" / "dashboard" / "partials" / "navigation_tutorial.html"
        ).read_text(encoding="utf-8")
        self.assertNotIn("|safe", tutorial_partial)

        # Standalone 500 error page exists with zero template/user dependencies
        template_500 = (base_dir / "templates" / "500.html").read_text(encoding="utf-8")
        self.assertIn("HTTP 500", template_500)
        self.assertNotIn("|safe", template_500)

        # Verify Bootstrap form-control styling on rendered forms
        client = Client()
        user = CustomUser.objects.create_user(
            username="ui_check_res",
            email="uicheck@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.RESIDENT,
        )
        client.force_login(user)
        for url in (reverse("login"), reverse("signup"), reverse("profile_edit")):
            html = client.get(url).content.decode("utf-8")
            inputs = [inp for inp in re.findall(r"<input[^>]+>", html) if 'type="hidden"' not in inp]
            self.assertTrue(len(inputs) > 0)
            for inp in inputs:
                if 'id="guardResidentSearch"' not in inp:
                    self.assertIn("form-control", inp)

        # Admin site reachable for superuser
        su = CustomUser.objects.create_superuser(
            username="su_check",
            email="su.check@sekyu.ph",
            password="SecurePassword123!",
        )
        client.force_login(su)
        self.assertEqual(client.get("/admin/").status_code, 200)

        call_command("check")

    def test_custom_error_pages_403_404_and_500_when_debug_false(self):
        from django.test import RequestFactory, override_settings
        from django.views.defaults import permission_denied, server_error

        client = Client()
        with override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"]):
            # Anonymous 404 renders custom 404.html without Django debug traceback
            anon_404 = client.get("/nonexistent-sekyu-route/")
            self.assertEqual(anon_404.status_code, 404)
            self.assertContains(anon_404, "Page or Record Not Found", status_code=404)
            self.assertContains(anon_404, "Return to Sign In", status_code=404)
            self.assertNotContains(anon_404, "Using the URLconf defined in", status_code=404)

            # Authenticated 404 shows dashboard link
            user = CustomUser.objects.create_user(
                username="err_page_res",
                email="errpage@sekyu.ph",
                password="SecurePassword123!",
                role=CustomUser.Role.RESIDENT,
            )
            client.force_login(user)
            auth_404 = client.get("/passes/999999/")
            self.assertEqual(auth_404.status_code, 404)
            self.assertContains(auth_404, "Page or Record Not Found", status_code=404)
            self.assertContains(auth_404, "Return to My Dashboard", status_code=404)

            # Anonymous 403 renders custom 403.html with Sign In link
            rf = RequestFactory()
            req_403 = rf.get("/dashboard/admin/")
            from django.contrib.auth.models import AnonymousUser

            req_403.user = AnonymousUser()
            resp_403 = permission_denied(req_403, exception=Exception("Denied"))
            self.assertEqual(resp_403.status_code, 403)
            self.assertIn("Sign In", resp_403.content.decode("utf-8"))

            # Server 500 renders standalone custom 500.html without traceback
            req_500 = rf.get("/trigger-500/")
            resp_500 = server_error(req_500)
            self.assertEqual(resp_500.status_code, 500)
            html_500 = resp_500.content.decode("utf-8")
            self.assertIn("Unexpected Server Error", html_500)
            self.assertNotIn("Traceback", html_500)

        # Security headers & cookie settings enforced
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")
        self.assertTrue(settings.SECURE_CONTENT_TYPE_NOSNIFF)
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
