from datetime import timedelta
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from households.models import Household
from passes.forms import GuardPinValidationForm
from passes.models import GateAccessLog, VisitorPass


class VisitorPassQrAndScannerTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.resident_a = CustomUser.objects.create_user(
            username="qr_res_a",
            email="qr.a@sekyu.ph",
            password="SecurePassword123!",
            first_name="Maria",
            last_name="Santos",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
        )
        self.resident_b = CustomUser.objects.create_user(
            username="qr_res_b",
            email="qr.b@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
        )
        self.guard = CustomUser.objects.create_user(
            username="qr_guard",
            email="qr.guard@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.GUARD,
        )
        self.hh_a = Household.objects.create(
            user=self.resident_a,
            block_number=3,
            lot_number=4,
            street_name="Narra Street",
        )
        now = timezone.now()
        self.vpass = VisitorPass.objects.create(
            household=self.hh_a,
            visitor_name="QR Guest",
            visitor_type=VisitorPass.VisitorType.GUEST,
            access_pin="7741",
            valid_from=now - timedelta(minutes=10),
            valid_until=now + timedelta(hours=3),
            status=VisitorPass.Status.ACTIVE,
        )

    def test_qr_image_endpoint_permissions_and_png_payload(self):
        qr_url = reverse("pass_qr_image", kwargs={"pk": self.vpass.pk})

        # Anonymous redirected; other resident & guard blocked with 403
        self.assertEqual(self.client.get(qr_url).status_code, 302)
        self.client.force_login(self.resident_b)
        self.assertEqual(self.client.get(qr_url).status_code, 403)
        self.client.force_login(self.guard)
        self.assertEqual(self.client.get(qr_url).status_code, 403)

        # Owner gets valid PNG image (inline & attachment download)
        self.client.force_login(self.resident_a)
        resp = self.client.get(qr_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "image/png")
        self.assertIn("inline", resp["Content-Disposition"])
        self.assertEqual(resp["Cache-Control"], "private, no-store")
        self.assertTrue(resp.content.startswith(b"\x89PNG\r\n\x1a\n"))

        dl_resp = self.client.get(qr_url + "?download=1")
        self.assertEqual(dl_resp.status_code, 200)
        self.assertIn("attachment", dl_resp["Content-Disposition"])

        # Non-existent pass returns 404
        self.assertEqual(
            self.client.get(reverse("pass_qr_image", kwargs={"pk": 999999})).status_code,
            404,
        )

    def test_guard_kiosk_qr_token_validation_and_form_checks(self):
        # Empty submission rejected; invalid QR token format rejected
        empty_form = GuardPinValidationForm(data={"access_pin": "", "qr_token": ""})
        self.assertFalse(empty_form.is_valid())
        self.assertIn("access_pin", empty_form.errors)

        bad_qr_form = GuardPinValidationForm(data={"qr_token": "INVALID-TOKEN"})
        self.assertFalse(bad_qr_form.is_valid())
        self.assertIn("qr_token", bad_qr_form.errors)

        url = reverse("guard_pass_validate")
        self.client.force_login(self.guard)

        # Bad QR token format renders form error
        bad_post = self.client.post(url, {"qr_token": "NOT-A-SEKYU-TOKEN"})
        self.assertEqual(bad_post.status_code, 200)
        self.assertContains(bad_post, "Invalid QR token format")

        # Unknown QR token returns NOT_FOUND via PRG
        unknown_post = self.client.post(
            url,
            {"qr_token": "SKP-unknownTokenValue12345"},
            follow=True,
        )
        self.assertRedirects(unknown_post, url)
        self.assertContains(unknown_post, "Unrecognized QR Token")

        # Valid QR token grants entry, marks single-entry USED, logs QR verification
        ok_post = self.client.post(
            url,
            {"qr_token": self.vpass.qr_token},
            follow=True,
        )
        self.assertRedirects(ok_post, url)
        self.assertContains(ok_post, "GATE CLEARANCE GRANTED")
        self.vpass.refresh_from_db()
        self.assertEqual(self.vpass.status, VisitorPass.Status.USED)
        log = GateAccessLog.objects.get(visitor_pass=self.vpass)
        self.assertIn("QR token verified", log.remarks)

        # Re-scanning used QR token is denied
        reuse_post = self.client.post(
            url,
            {"qr_token": self.vpass.qr_token},
            follow=True,
        )
        self.assertContains(reuse_post, "GATE CLEARANCE DENIED")
