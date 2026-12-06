import io
from PIL import Image
from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from datetime import timedelta
from django.utils import timezone

from accounts.models import CustomUser
from announcements.models import Announcement
from dashboard.apps import DashboardConfig
from households.models import Household
from passes.models import VisitorPass


def _make_avatar(name="guard_avatar.png"):
    buf = io.BytesIO()
    Image.new("RGB", (24, 24), color=(15, 23, 42)).save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type="image/png")


class DashboardTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.resident_pending = CustomUser.objects.create_user(
            username="res_pending",
            email="res_pending@sekyu.ph",
            password="SecurePassword123!",
            first_name="Juan",
            last_name="Dela Cruz",
            phone_number="+63 917 111 2222",
            role=CustomUser.Role.RESIDENT,
            is_approved=False,
        )
        self.resident_approved = CustomUser.objects.create_user(
            username="res_approved",
            email="res_approved@sekyu.ph",
            password="SecurePassword123!",
            first_name="Maria",
            last_name="Santos",
            phone_number="+63 917 333 4444",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
            profile_photo=_make_avatar("res.png"),
        )
        self.resident_no_phone = CustomUser.objects.create_user(
            username="res_nophone",
            email="res_nophone@sekyu.ph",
            password="SecurePassword123!",
            first_name="",
            last_name="",
            phone_number="",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
        )
        self.resident_inactive = CustomUser.objects.create_user(
            username="res_inactive",
            email="res_inactive@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
            is_active=False,
        )
        self.guard = CustomUser.objects.create_user(
            username="guard_one",
            email="guard@sekyu.ph",
            password="SecurePassword123!",
            first_name="Ramon",
            last_name="Bautista",
            role=CustomUser.Role.GUARD,
            profile_photo=_make_avatar("guard.png"),
        )
        self.admin = CustomUser.objects.create_user(
            username="hoa_admin",
            email="admin@sekyu.ph",
            password="SecurePassword123!",
            first_name="John",
            last_name="Molina",
            role=CustomUser.Role.ADMIN,
        )

    def test_app_config(self):
        self.assertEqual(DashboardConfig.name, "dashboard")

    def test_anonymous_redirects_to_login_from_all_dashboards(self):
        for name in ("dashboard", "resident_dashboard", "guard_dashboard", "admin_dashboard", "admin_panel"):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse("login"), resp.url)

    def test_role_based_routing_and_strict_403_isolation(self):
        # Resident (pending)
        self.client.force_login(self.resident_pending)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("resident_dashboard"))
        res_dash = self.client.get(reverse("resident_dashboard"))
        self.assertEqual(res_dash.status_code, 200)
        self.assertContains(res_dash, "Household Verification Pending")
        self.assertEqual(self.client.get(reverse("guard_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 403)

        # Resident (approved, with photo, household, and pass)
        hh = Household.objects.create(
            user=self.resident_approved,
            block_number=2,
            lot_number=5,
            street_name="Narra Street",
        )
        now = timezone.now()
        VisitorPass.objects.create(
            household=hh,
            visitor_name="Courier Express",
            valid_from=now - timedelta(minutes=10),
            valid_until=now + timedelta(hours=2),
        )
        Announcement.objects.create(
            admin_user=self.admin,
            title="Urgent Gate Check",
            content="Please display subdivision stickers at the main checkpoint.",
            priority_level=Announcement.PriorityLevel.URGENT,
        )
        Announcement.objects.create(
            admin_user=self.admin,
            title="High Priority Water Advisory",
            content="Scheduled water pressure maintenance tonight at 10 PM.",
            priority_level=Announcement.PriorityLevel.HIGH,
        )
        self.client.force_login(self.resident_approved)
        res_ok_dash = self.client.get(reverse("resident_dashboard"))
        self.assertEqual(res_ok_dash.status_code, 200)
        self.assertContains(res_ok_dash, "Verified Homeowner Standing")
        self.assertContains(res_ok_dash, "Narra Street")
        self.assertContains(res_ok_dash, "Courier Express")
        self.assertContains(res_ok_dash, "Urgent Gate Check")

        # Guard
        self.client.force_login(self.guard)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("guard_dashboard"))
        guard_dash = self.client.get(reverse("guard_dashboard"))
        self.assertEqual(guard_dash.status_code, 200)
        self.assertContains(guard_dash, "Maria Santos")
        self.assertContains(guard_dash, "Not provided")
        self.assertNotContains(guard_dash, "res_pending")
        self.assertNotContains(guard_dash, "res_inactive")
        self.assertEqual(self.client.get(reverse("resident_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 403)

        # Admin
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("admin_dashboard"))
        admin_dash = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(admin_dash.status_code, 200)
        self.assertEqual(self.client.get(reverse("admin_panel")).status_code, 200)
        self.assertEqual(self.client.get(reverse("resident_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("guard_dashboard")).status_code, 403)

    def test_guard_dashboard_empty_directory_state(self):
        CustomUser.objects.filter(role=CustomUser.Role.RESIDENT).delete()
        guard_no_photo = CustomUser.objects.create_user(
            username="guard_plain",
            email="guard.plain@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.GUARD,
        )
        self.client.force_login(guard_no_photo)
        resp = self.client.get(reverse("guard_dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "No verified residents yet")

    def test_manage_resident_status_view_all_actions_and_guards(self):
        url = reverse("manage_user_status", kwargs={"pk": self.resident_pending.pk})
        self_url = reverse("manage_user_status", kwargs={"pk": self.admin.pk})

        # Anonymous & non-admin blocked
        self.assertEqual(self.client.post(url, {"action": "approve"}).status_code, 302)
        self.client.force_login(self.resident_pending)
        self.assertEqual(self.client.post(url, {"action": "approve"}).status_code, 403)
        self.client.force_login(self.guard)
        self.assertEqual(self.client.post(url, {"action": "approve"}).status_code, 403)

        # Admin tests
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(
            self.client.post(
                reverse("manage_user_status", kwargs={"pk": 999999}),
                {"action": "approve"},
            ).status_code,
            404,
        )

        # Approve resident
        resp = self.client.post(url, {"action": "approve"})
        self.assertRedirects(resp, reverse("admin_dashboard"))
        self.resident_pending.refresh_from_db()
        self.assertTrue(self.resident_pending.is_approved)

        # Revoke approval on resident & self warning
        self.client.post(url, {"action": "revoke_approval"})
        self.resident_pending.refresh_from_db()
        self.assertFalse(self.resident_pending.is_approved)

        self_revoke = self.client.post(self_url, {"action": "revoke_approval"}, follow=True)
        self.assertTrue(any("cannot revoke approval" in str(m) for m in get_messages(self_revoke.wsgi_request)))

        # Toggle active on resident & self-deactivation error
        self.client.post(url, {"action": "toggle_active"})
        self.resident_pending.refresh_from_db()
        self.assertFalse(self.resident_pending.is_active)

        self.client.post(url, {"action": "toggle_active"})
        self.resident_pending.refresh_from_db()
        self.assertTrue(self.resident_pending.is_active)

        self_deact = self.client.post(self_url, {"action": "toggle_active"}, follow=True)
        self.assertTrue(any("cannot deactivate your own" in str(m) for m in get_messages(self_deact.wsgi_request)))

        # Change role: promote to GUARD (auto-approves), demote back to RESIDENT, invalid role, self-demotion guard
        self.client.post(url, {"action": "change_role", "role": CustomUser.Role.GUARD})
        self.resident_pending.refresh_from_db()
        self.assertEqual(self.resident_pending.role, CustomUser.Role.GUARD)
        self.assertTrue(self.resident_pending.is_approved)

        self.client.post(url, {"action": "change_role", "role": CustomUser.Role.RESIDENT})
        self.resident_pending.refresh_from_db()
        self.assertEqual(self.resident_pending.role, CustomUser.Role.RESIDENT)

        bad_role = self.client.post(url, {"action": "change_role", "role": "INVALID"}, follow=True)
        self.assertTrue(any("Invalid role" in str(m) for m in get_messages(bad_role.wsgi_request)))

        self_demote = self.client.post(
            self_url, {"action": "change_role", "role": CustomUser.Role.RESIDENT}, follow=True
        )
        self.assertTrue(any("cannot demote your own" in str(m) for m in get_messages(self_demote.wsgi_request)))

        # Unsupported action raises 403 PermissionDenied
        bad_action = self.client.post(url, {"action": "drop_table"})
        self.assertEqual(bad_action.status_code, 403)

    def test_navigation_tutorial_auto_launch_completion_and_role_anchors(self):
        complete_url = reverse("complete_tutorial")
        role_cases = [
            (
                self.resident_pending,
                "resident_dashboard",
                CustomUser.Role.RESIDENT,
                ("skTourNavShell", "skTourNav", "skTourResidentStanding", "skTourResidentWorkspace"),
            ),
            (
                self.resident_approved,
                "resident_dashboard",
                CustomUser.Role.RESIDENT,
                ("skTourNavShell", "skTourNav", "skTourResidentStanding", "skTourResidentWorkspace"),
            ),
            (
                self.guard,
                "guard_dashboard",
                CustomUser.Role.GUARD,
                ("skTourNavShell", "skTourNav", "skTourGuardActions", "skTourGuardDirectory"),
            ),
            (
                self.admin,
                "admin_dashboard",
                CustomUser.Role.ADMIN,
                ("skTourNavShell", "skTourNav", "skTourAdminKpis", "skTourAdminRoster"),
            ),
        ]

        for user, view_name, expected_role, anchor_ids in role_cases:
            self.assertFalse(user.has_completed_tutorial)
            self.client.force_login(user)

            # First visit auto-launches the 3-step spotlight tutorial
            first_resp = self.client.get(reverse(view_name))
            self.assertEqual(first_resp.status_code, 200)
            self.assertContains(first_resp, 'id="skTourRoot"')
            self.assertContains(first_resp, f'data-role="{expected_role}"')
            self.assertContains(first_resp, 'data-auto-start="true"')
            self.assertContains(first_resp, f'data-complete-url="{complete_url}"')
            self.assertContains(first_resp, "Skip Tutorial")
            self.assertContains(first_resp, 'id="skReplayTourBtn"')
            self.assertContains(first_resp, "css/tutorial.css")
            self.assertContains(first_resp, "js/tutorial.js")
            for anchor_id in anchor_ids:
                self.assertContains(first_resp, f'id="{anchor_id}"')

            # Completing or skipping persists the flag so reload will not auto-launch
            done_resp = self.client.post(complete_url)
            self.assertEqual(done_resp.status_code, 200)
            self.assertEqual(done_resp.json(), {"status": "ok", "has_completed_tutorial": True})

            second_resp = self.client.get(reverse(view_name))
            self.assertEqual(second_resp.status_code, 200)
            self.assertContains(second_resp, 'data-auto-start="false"')
            self.assertContains(second_resp, 'id="skReplayTourBtn"')


class LandingPageTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.resident_with_photo = CustomUser.objects.create_user(
            username="landing_res_photo",
            email="landing.photo@sekyu.ph",
            password="SecurePassword123!",
            first_name="Maria",
            last_name="Santos",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
            profile_photo=_make_avatar("landing_res.png"),
        )
        self.guard_no_photo = CustomUser.objects.create_user(
            username="landing_guard",
            email="landing.guard@sekyu.ph",
            password="SecurePassword123!",
            first_name="Ramon",
            last_name="Bautista",
            role=CustomUser.Role.GUARD,
        )

    def test_public_landing_page_at_root_exposes_zero_pii_and_links_to_auth(self):
        # Root route "/" serves the public landing page with zero DB PII queries
        self.assertEqual(reverse("landing"), "/")
        self.assertEqual(reverse("dashboard"), "/dashboard/")

        with self.assertNumQueries(0):
            resp = self.client.get(reverse("landing"))

        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Replace Paper Gate Logbooks with Verified Digital Access.")
        self.assertContains(resp, reverse("login"))
        self.assertContains(resp, reverse("signup"))
        self.assertContains(resp, "Sign In to Portal")
        self.assertNotContains(resp, "Go to My Dashboard")
        # Dedicated 7-slice landing assets and landmarks
        self.assertContains(resp, "css/landing.css")
        self.assertContains(resp, "js/landing.js")
        self.assertContains(resp, "sk-slice-rail")
        for slice_id in (
            'id="top"',
            'id="why-sekyu"',
            'id="features"',
            'id="how-it-works"',
            'id="portals"',
            'id="privacy"',
            'id="get-started"',
        ):
            self.assertContains(resp, slice_id)
        # RA 10173 privacy guarantee: no real user records leaked on public root
        self.assertNotContains(resp, "landing.photo@sekyu.ph")
        self.assertNotContains(resp, "landing_res_photo")

    def test_authenticated_users_on_root_get_dashboard_cta_swap(self):
        # Authenticated user with profile photo
        self.client.force_login(self.resident_with_photo)
        resp_photo = self.client.get(reverse("landing"))
        self.assertEqual(resp_photo.status_code, 200)
        self.assertContains(resp_photo, "Go to My Dashboard")
        self.assertContains(resp_photo, reverse("dashboard"))
        self.assertContains(resp_photo, "My Security Profile")
        self.assertNotContains(resp_photo, "Register as Resident")

        # Authenticated user without profile photo (exercises avatar placeholder branch)
        self.client.force_login(self.guard_no_photo)
        resp_plain = self.client.get(reverse("landing"))
        self.assertEqual(resp_plain.status_code, 200)
        self.assertContains(resp_plain, "Go to My Dashboard")
        self.assertContains(resp_plain, "Security Guard")

    def test_landing_page_integrates_fallback_alert_band(self):
        with self.settings(USING_SQLITE_FALLBACK=True):
            resp = self.client.get(reverse("landing"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "sk-landing-alerts-band")
        self.assertContains(resp, "Offline Fallback Mode Active (SQLite)")

    def test_seed_demo_data_command_is_idempotent(self):
        from django.core.management import call_command
        from passes.models import GateAccessLog
        from vehicles.models import Vehicle

        out1 = io.StringIO()
        call_command("seed_demo_data", stdout=out1)
        self.assertIn("Sekyu demo data ready", out1.getvalue())
        self.assertTrue(CustomUser.objects.filter(username="demo_admin", role=CustomUser.Role.ADMIN).exists())
        self.assertTrue(CustomUser.objects.filter(username="demo_guard", role=CustomUser.Role.GUARD).exists())
        self.assertTrue(CustomUser.objects.filter(username="demo_resident", role=CustomUser.Role.RESIDENT, is_approved=True).exists())
        self.assertTrue(CustomUser.objects.filter(username="demo_pending", is_approved=False).exists())

        counts_after_first = (
            Household.objects.count(),
            Vehicle.objects.count(),
            VisitorPass.objects.count(),
            GateAccessLog.objects.count(),
            Announcement.objects.count(),
        )
        self.assertEqual(counts_after_first, (2, 2, 3, 2, 3))

        # Running a second time creates zero duplicates
        out2 = io.StringIO()
        call_command("seed_demo_data", stdout=out2)
        self.assertEqual(
            (
                Household.objects.count(),
                Vehicle.objects.count(),
                VisitorPass.objects.count(),
                GateAccessLog.objects.count(),
                Announcement.objects.count(),
            ),
            counts_after_first,
        )
