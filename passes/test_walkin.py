from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import CustomUser
from households.models import Household
from passes.models import GateAccessLog
from passes.walkin import WalkInVisitorLogForm


class WalkInVisitorFallbackTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.resident = CustomUser.objects.create_user(
            username="walkin_res",
            email="walkin.res@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
        )
        self.guard = CustomUser.objects.create_user(
            username="walkin_guard",
            email="walkin.guard@sekyu.ph",
            password="SecurePassword123!",
            first_name="Ramon",
            last_name="Bautista",
            role=CustomUser.Role.GUARD,
        )
        self.admin = CustomUser.objects.create_user(
            username="walkin_admin",
            email="walkin.admin@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.ADMIN,
        )
        self.hh_active = Household.objects.create(
            user=self.resident,
            block_number=2,
            lot_number=6,
            street_name="Narra Street",
            hoa_status=Household.HoaStatus.GOOD_STANDING,
        )
        self.hh_inactive = Household.objects.create(
            user=self.resident,
            block_number=2,
            lot_number=7,
            street_name="Narra Street",
            hoa_status=Household.HoaStatus.INACTIVE,
        )

    def test_walkin_form_validation(self):
        # Pre-existing form-select class branch
        form = WalkInVisitorLogForm()
        form.fields["household"].widget.attrs["class"] = "form-select"
        form.__init__()

        # Short name / short remarks / inactive household granted blocked
        bad_form = WalkInVisitorLogForm(
            data={
                "household": self.hh_inactive.pk,
                "visitor_name": "A",
                "visitor_type": GateAccessLog.VisitorType.WALK_IN,
                "verification_status": GateAccessLog.VerificationStatus.MANUAL_OVERRIDE,
                "remarks": "ok",
            }
        )
        self.assertFalse(bad_form.is_valid())
        self.assertIn("visitor_name", bad_form.errors)
        self.assertIn("remarks", bad_form.errors)
        self.assertIn("household", bad_form.errors)

        # Direct clean_visitor_name / clean_remarks edge checks
        bad_form.cleaned_data = {"visitor_name": "  ", "remarks": "  hi "}
        with self.assertRaises(Exception):
            bad_form.clean_visitor_name()
        with self.assertRaises(Exception):
            bad_form.clean_remarks()

        # Denied attempt on inactive household IS allowed for audit trail
        denied_form = WalkInVisitorLogForm(
            data={
                "household": self.hh_inactive.pk,
                "visitor_name": "Unannounced Solicitor",
                "visitor_type": GateAccessLog.VisitorType.WALK_IN,
                "verification_status": GateAccessLog.VerificationStatus.DENIED,
                "remarks": "Property inactive; visitor turned away at gate.",
            }
        )
        self.assertTrue(denied_form.is_valid(), denied_form.errors)

    def test_walkin_access_control_prg_and_exit_tracking(self):
        url = reverse("guard_walkin_log")

        # Anonymous redirected, Resident & Admin receive 403
        self.assertEqual(self.client.get(url).status_code, 302)
        for non_guard in (self.resident, self.admin):
            self.client.force_login(non_guard)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url, {}).status_code, 403)

        # Guard GET & invalid POST
        self.client.force_login(self.guard)
        self.assertEqual(self.client.get(url).status_code, 200)
        bad_post = self.client.post(url, {"visitor_name": "", "remarks": ""})
        self.assertEqual(bad_post.status_code, 200)

        # Valid MANUAL_OVERRIDE walk-in uses PRG and avoids duplicates on refresh
        post_resp = self.client.post(
            url,
            {
                "household": self.hh_active.pk,
                "visitor_name": "Roberto Lim",
                "visitor_type": GateAccessLog.VisitorType.SERVICE,
                "verification_status": GateAccessLog.VerificationStatus.MANUAL_OVERRIDE,
                "remarks": "Meralco technician; confirmed by resident via intercom.",
            },
        )
        self.assertRedirects(post_resp, url, fetch_redirect_response=False)
        self.assertEqual(GateAccessLog.objects.count(), 1)
        walkin_log = GateAccessLog.objects.first()
        self.assertIsNone(walkin_log.visitor_pass)
        self.assertEqual(walkin_log.guard_user, self.guard)
        self.assertEqual(
            walkin_log.verification_status,
            GateAccessLog.VerificationStatus.MANUAL_OVERRIDE,
        )

        # First GET displays flash banner; second GET clears it without extra logs
        first_get = self.client.get(url)
        self.assertContains(first_get, "WALK-IN LOGGED")
        self.assertContains(first_get, "Roberto Lim")
        second_get = self.client.get(url)
        self.assertNotContains(second_get, "WALK-IN LOGGED")
        self.assertEqual(GateAccessLog.objects.count(), 1)

        # Guard can record exit timestamp on MANUAL_OVERRIDE walk-in log (BR-18)
        exit_resp = self.client.post(
            reverse("record_gate_exit", kwargs={"pk": walkin_log.pk})
        )
        self.assertRedirects(exit_resp, reverse("gate_log_list"))
        walkin_log.refresh_from_db()
        self.assertIsNotNone(walkin_log.exit_timestamp)

        # Denied walk-in log & fallback PENDING_SYNC tagging when SQLite fallback active
        with override_settings(USING_SQLITE_FALLBACK=True):
            denied_resp = self.client.post(
                url,
                {
                    "household": self.hh_inactive.pk,
                    "visitor_name": "Unknown Person",
                    "visitor_type": GateAccessLog.VisitorType.WALK_IN,
                    "verification_status": GateAccessLog.VerificationStatus.DENIED,
                    "remarks": "Could not verify homeowner authorization.",
                },
                follow=True,
            )
            self.assertContains(denied_resp, "WALK-IN ENTRY DENIED")
            denied_log = GateAccessLog.objects.get(visitor_name="Unknown Person")
            self.assertEqual(denied_log.sync_status, GateAccessLog.SyncStatus.PENDING_SYNC)
