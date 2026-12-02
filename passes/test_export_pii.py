from datetime import timedelta
import io
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from households.models import Household
from passes.exports import _csv_safe
from passes.models import GateAccessLog, VisitorPass


class AuditExportAndPiiRedactionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            username="exp_admin",
            email="exp.admin@sekyu.ph",
            password="SecurePassword123!",
            first_name="John",
            last_name="Molina",
            role=CustomUser.Role.ADMIN,
        )
        self.guard = CustomUser.objects.create_user(
            username="exp_guard",
            email="exp.guard@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.GUARD,
        )
        self.resident = CustomUser.objects.create_user(
            username="exp_res",
            email="exp.res@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
        )
        self.hh = Household.objects.create(
            user=self.resident,
            block_number=1,
            lot_number=4,
            street_name="Narra Street",
        )
        now = timezone.now()
        self.old_expired_pass = VisitorPass.objects.create(
            household=self.hh,
            visitor_name="Old Expired Guest",
            visitor_phone="+63 917 000 1111",
            visitor_type=VisitorPass.VisitorType.GUEST,
            access_pin="5123",
            valid_from=now - timedelta(hours=36),
            valid_until=now - timedelta(hours=25),
            status=VisitorPass.Status.ACTIVE,
        )
        self.recent_pass = VisitorPass.objects.create(
            household=self.hh,
            visitor_name="=SUM(A1:A2) Guest",
            visitor_phone="+63 917 222 3333",
            visitor_type=VisitorPass.VisitorType.DELIVERY,
            access_pin="6789",
            valid_from=now - timedelta(hours=2),
            valid_until=now - timedelta(hours=1),
            status=VisitorPass.Status.EXPIRED,
        )
        self.old_log = GateAccessLog.objects.create(
            guard_user=self.guard,
            visitor_pass=self.old_expired_pass,
            household=self.hh,
            visitor_name=self.old_expired_pass.visitor_name,
            visitor_type=GateAccessLog.VisitorType.GUEST,
            entry_timestamp=now - timedelta(hours=30),
            exit_timestamp=now - timedelta(hours=28),
            verification_status=GateAccessLog.VerificationStatus.GRANTED,
            remarks="Old visit",
        )
        self.recent_log = GateAccessLog.objects.create(
            guard_user=self.guard,
            visitor_pass=self.recent_pass,
            household=self.hh,
            visitor_name=self.recent_pass.visitor_name,
            visitor_type=GateAccessLog.VisitorType.DELIVERY,
            entry_timestamp=now - timedelta(hours=1),
            verification_status=GateAccessLog.VerificationStatus.GRANTED,
            remarks="+Formula test",
        )

    def test_csv_formula_injection_neutralization_and_exports_rbac(self):
        self.assertEqual(_csv_safe("=1+1"), "'=1+1")
        self.assertEqual(_csv_safe("+cmd"), "'+cmd")
        self.assertEqual(_csv_safe("Normal"), "Normal")
        self.assertEqual(_csv_safe(None), "")

        csv_url = reverse("gate_log_export_csv")
        pdf_url = reverse("gate_log_export_pdf")
        redact_url = reverse("gate_log_redact_pii")

        # Anonymous redirected; Resident & Guard receive 403
        for url in (csv_url, pdf_url):
            self.assertEqual(self.client.get(url).status_code, 302)
        for non_admin in (self.resident, self.guard):
            self.client.force_login(non_admin)
            self.assertEqual(self.client.get(csv_url).status_code, 403)
            self.assertEqual(self.client.get(pdf_url).status_code, 403)
            self.assertEqual(self.client.post(redact_url).status_code, 403)

        # Admin exports CSV with date range & formula neutralization
        self.client.force_login(self.admin)
        today = timezone.localdate().isoformat()
        csv_resp = self.client.get(f"{csv_url}?date_from={today}&date_to={today}")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp["Content-Type"])
        body = csv_resp.content.decode("utf-8")
        self.assertIn("'=SUM(A1:A2) Guest", body)
        self.assertIn("'+Formula test", body)

        # Admin exports PDF (both populated and empty filtered set)
        pdf_resp = self.client.get(pdf_url)
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
        self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))

        empty_pdf = self.client.get(pdf_url + "?q=NoMatchingLogXYZ")
        self.assertEqual(empty_pdf.status_code, 200)
        self.assertTrue(empty_pdf.content.startswith(b"%PDF-"))

        # GET on redact-pii returns 405 Method Not Allowed
        self.assertEqual(self.client.get(redact_url).status_code, 405)

    def test_br20_24hour_pii_redaction_command_and_admin_ui(self):
        # Dry run reports 1 eligible pass without modifying DB
        out = io.StringIO()
        call_command("redact_expired_pii", "--dry-run", stdout=out)
        self.assertIn("[DRY RUN] 1 visitor pass(es) eligible", out.getvalue())
        self.old_expired_pass.refresh_from_db()
        self.assertEqual(self.old_expired_pass.visitor_name, "Old Expired Guest")

        # Live admin POST triggers redaction on >24h expired pass & linked log only
        self.client.force_login(self.admin)
        resp = self.client.post(reverse("gate_log_redact_pii"), follow=True)
        self.assertRedirects(resp, reverse("gate_log_list"))
        self.assertContains(resp, "masked 1 expired visitor pass(es) and 1 linked gate access log(s)")

        self.old_expired_pass.refresh_from_db()
        self.old_log.refresh_from_db()
        self.recent_pass.refresh_from_db()
        self.recent_log.refresh_from_db()

        self.assertEqual(self.old_expired_pass.visitor_name, VisitorPass.REDACTED_NAME)
        self.assertIsNone(self.old_expired_pass.visitor_phone)
        self.assertEqual(self.old_expired_pass.status, VisitorPass.Status.EXPIRED)
        self.assertIsNotNone(self.old_expired_pass.pii_redacted_at)
        self.assertEqual(self.old_log.visitor_name, VisitorPass.REDACTED_NAME)

        # Pass expired <24h ago must NOT be redacted yet
        self.assertEqual(self.recent_pass.visitor_name, "=SUM(A1:A2) Guest")
        self.assertEqual(self.recent_pass.visitor_phone, "+63 917 222 3333")
        self.assertIsNone(self.recent_pass.pii_redacted_at)

        # Idempotent second run via UI and management command
        second_resp = self.client.post(reverse("gate_log_redact_pii"), follow=True)
        self.assertContains(second_resp, "no visitor passes expired more than 24 hours ago")

        out_live = io.StringIO()
        call_command("redact_expired_pii", stdout=out_live)
        self.assertIn("Redacted PII for 0 expired visitor pass(es)", out_live.getvalue())
