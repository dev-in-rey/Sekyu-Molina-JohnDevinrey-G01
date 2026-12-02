from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone

from passes.models import VisitorPass


class Command(BaseCommand):
    help = (
        "Redact non-resident visitor PII (names and phone numbers) on visitor passes "
        "expired for at least 24 hours and their linked gate access logs (RA 10173 / BR-20)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show how many expired visitor passes would be redacted without modifying records.",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        if options["dry_run"]:
            cutoff = now - timedelta(hours=24)
            count = VisitorPass.objects.filter(
                valid_until__lte=cutoff,
                pii_redacted_at__isnull=True,
            ).count()
            self.stdout.write(
                f"[DRY RUN] {count} visitor pass(es) eligible for 24-hour RA 10173 PII redaction."
            )
            return

        redacted_passes, redacted_logs = VisitorPass.redact_expired_pii(now=now)
        self.stdout.write(
            self.style.SUCCESS(
                f"Redacted PII for {redacted_passes} expired visitor pass(es) and {redacted_logs} linked gate access log(s)."
            )
        )
