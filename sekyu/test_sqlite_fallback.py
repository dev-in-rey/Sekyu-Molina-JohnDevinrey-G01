import io
from pathlib import Path
from unittest.mock import MagicMock, patch
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import CustomUser
from announcements.models import Announcement
from households.models import Household
from passes.models import GateAccessLog, VisitorPass
from sekyu.db_fallback import (
    build_database_config,
    is_postgresql_available,
    parse_database_url,
)
from vehicles.models import Vehicle


class SqliteFallbackDatabaseTests(TestCase):
    databases = {"default", "sqlite_fallback"}

    def test_is_postgresql_available_probe_success_and_failure(self):
        pg_cfg = {
            "NAME": "sekyu_db",
            "USER": "postgres",
            "PASSWORD": "pw",
            "HOST": "localhost",
            "PORT": "5432",
            "OPTIONS": {"sslmode": "require"},
        }
        mock_conn = MagicMock()
        with patch("psycopg.connect", return_value=mock_conn) as mock_connect:
            self.assertTrue(is_postgresql_available(pg_cfg))
            mock_conn.close.assert_called_once()
            self.assertEqual(mock_connect.call_args.kwargs["sslmode"], "require")

        with patch("psycopg.connect", side_effect=OSError("connection refused")):
            self.assertFalse(is_postgresql_available(pg_cfg))

    def test_parse_database_url_and_strict_hosted_mode(self):
        base = Path("/tmp/sekyu_test")

        # Remote Supabase URI automatically enables sslmode=require and decodes password
        remote_cfg = parse_database_url(
            "postgresql://postgres.projref:p%40ssword!@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
        )
        self.assertEqual(remote_cfg["NAME"], "postgres")
        self.assertEqual(remote_cfg["USER"], "postgres.projref")
        self.assertEqual(remote_cfg["PASSWORD"], "p@ssword!")
        self.assertEqual(remote_cfg["OPTIONS"]["sslmode"], "require")
        self.assertTrue(remote_cfg["CONN_HEALTH_CHECKS"])

        # Localhost URI does not force sslmode unless requested
        local_cfg = parse_database_url("postgres://postgres:pw@localhost:5432/sekyu_db")
        self.assertNotIn("OPTIONS", local_cfg)

        # Invalid scheme or missing database name raises ImproperlyConfigured
        with self.assertRaises(ImproperlyConfigured):
            parse_database_url("sqlite:///tmp/bad.sqlite3")
        with self.assertRaises(ImproperlyConfigured):
            parse_database_url("postgresql://postgres:pw@localhost:5432/")

        # Hosted production mode (DATABASE_URL + ENABLE_SQLITE_FALLBACK=False) omits SQLite completely
        dbs_prod, using_fb_prod = build_database_config(
            base,
            {
                "DATABASE_URL": "postgresql://postgres.ref:pw@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
                "DB_SSLMODE": "require",
                "ENABLE_SQLITE_FALLBACK": "False",
            },
        )
        self.assertFalse(using_fb_prod)
        self.assertEqual(set(dbs_prod.keys()), {"default"})
        self.assertEqual(dbs_prod["default"]["OPTIONS"]["sslmode"], "require")

        # Explicit DB_SSLMODE on DB_* env vars
        dbs_ssl, using_fb_ssl = build_database_config(
            base,
            {
                "DB_ENGINE": "django.db.backends.postgresql",
                "DB_NAME": "postgres",
                "DB_SSLMODE": "require",
                "ENABLE_SQLITE_FALLBACK": "False",
            },
        )
        self.assertFalse(using_fb_ssl)
        self.assertEqual(dbs_ssl["default"]["OPTIONS"]["sslmode"], "require")

    def test_build_database_config_primary_fallback_and_strict_mode(self):
        base = Path("/tmp/sekyu_test")

        # Strict mode: sqlite explicitly disabled when ENABLE_SQLITE_FALLBACK=False
        with self.assertRaises(ImproperlyConfigured):
            build_database_config(
                base,
                {
                    "DB_ENGINE": "django.db.backends.sqlite3",
                    "ENABLE_SQLITE_FALLBACK": "False",
                },
            )

        # Explicit SQLite allowed when fallback enabled
        dbs, using_fb = build_database_config(
            base,
            {
                "DB_ENGINE": "django.db.backends.sqlite3",
                "ENABLE_SQLITE_FALLBACK": "True",
                "SQLITE_FALLBACK_PATH": str(base / "custom.sqlite3"),
            },
        )
        self.assertTrue(using_fb)
        self.assertEqual(dbs["default"]["ENGINE"], "django.db.backends.sqlite3")

        # PostgreSQL primary reachable -> uses PostgreSQL + configures sqlite_fallback alias
        with patch("sekyu.db_fallback.is_postgresql_available", return_value=True):
            dbs_pg, using_fb_pg = build_database_config(
                base,
                {"DB_ENGINE": "django.db.backends.postgresql", "ENABLE_SQLITE_FALLBACK": "True"},
            )
            self.assertFalse(using_fb_pg)
            self.assertEqual(dbs_pg["default"]["ENGINE"], "django.db.backends.postgresql")
            self.assertEqual(dbs_pg["sqlite_fallback"]["ENGINE"], "django.db.backends.sqlite3")

        # PostgreSQL unreachable -> automatic SQLite fallback activates
        with patch("sekyu.db_fallback.is_postgresql_available", return_value=False):
            dbs_auto, using_fb_auto = build_database_config(
                base,
                {"DB_ENGINE": "django.db.backends.postgresql", "ENABLE_SQLITE_FALLBACK": "True"},
            )
            self.assertTrue(using_fb_auto)
            self.assertEqual(dbs_auto["default"]["ENGINE"], "django.db.backends.sqlite3")

    def test_sync_sqlite_fallback_mirrors_records_and_pushes_pending_logs(self):
        admin = CustomUser.objects.create_user(
            username="fb_admin",
            email="fb.admin@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.ADMIN,
        )
        guard = CustomUser.objects.create_user(
            username="fb_guard",
            email="fb.guard@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.GUARD,
        )
        resident = CustomUser.objects.create_user(
            username="fb_res",
            email="fb.res@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
        )
        hh = Household.objects.create(
            user=resident,
            block_number=1,
            lot_number=2,
            street_name="Narra Street",
        )
        Vehicle.objects.create(
            household=hh,
            plate_number="FBK1234",
            vehicle_type=Vehicle.VehicleType.SEDAN,
            make_model="Toyota Vios",
            color="White",
        )
        Announcement.objects.create(
            admin_user=admin,
            title="Fallback Test Advisory",
            content="Testing mirroring into local SQLite fallback cache.",
            priority_level=Announcement.PriorityLevel.NORMAL,
        )

        # Command raises clear error if PostgreSQL is currently down
        with override_settings(USING_SQLITE_FALLBACK=True):
            with self.assertRaises(CommandError):
                call_command("sync_sqlite_fallback", "--skip-migrate")

        # Sync PostgreSQL -> sqlite_fallback
        out = io.StringIO()
        call_command("sync_sqlite_fallback", "--skip-migrate", stdout=out)
        self.assertIn("SQLite fallback synchronized", out.getvalue())
        self.assertTrue(
            CustomUser.objects.using("sqlite_fallback").filter(username="fb_res").exists()
        )
        self.assertTrue(
            Vehicle.objects.using("sqlite_fallback").filter(plate_number="FBK1234").exists()
        )
        self.assertTrue(
            Announcement.objects.using("sqlite_fallback")
            .filter(title="Fallback Test Advisory")
            .exists()
        )

        # Simulate a PENDING_SYNC gate log recorded during an outage in sqlite_fallback
        GateAccessLog.objects.using("sqlite_fallback").create(
            guard_user_id=guard.pk,
            visitor_pass=None,
            household_id=hh.pk,
            visitor_name="Outage Walk-In Guest",
            visitor_type=GateAccessLog.VisitorType.WALK_IN,
            verification_status=GateAccessLog.VerificationStatus.MANUAL_OVERRIDE,
            sync_status=GateAccessLog.SyncStatus.PENDING_SYNC,
            remarks="Logged while PostgreSQL was offline.",
        )

        out_push = io.StringIO()
        call_command("sync_sqlite_fallback", "--skip-migrate", "--push-logs", stdout=out_push)
        self.assertIn("pushed_pending_logs=1", out_push.getvalue())
        self.assertTrue(
            GateAccessLog.objects.using("default")
            .filter(
                visitor_name="Outage Walk-In Guest",
                sync_status=GateAccessLog.SyncStatus.SYNCED,
            )
            .exists()
        )

        # Fallback UI banner renders in base.html when USING_SQLITE_FALLBACK=True
        client = Client()
        client.force_login(resident)
        with override_settings(USING_SQLITE_FALLBACK=True):
            resp = client.get(reverse("resident_dashboard"))
            self.assertContains(resp, "Offline Fallback Mode Active")
