from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import CustomUser
from households.models import Household
from passes.models import GateAccessLog, VisitorPass


def _copy_queryset_to_alias(model_cls, source_alias, target_alias):
    """
    Mirror model instances from source_alias into target_alias preserving primary keys.
    """
    concrete_fields = [
        f.attname for f in model_cls._meta.concrete_fields
    ]
    count = 0
    for obj in model_cls.objects.using(source_alias).all().order_by("pk"):
        defaults = {field: getattr(obj, field) for field in concrete_fields if field != "id"}
        model_cls.objects.using(target_alias).update_or_create(
            pk=obj.pk,
            defaults=defaults,
        )
        count += 1
    return count


class Command(BaseCommand):
    help = (
        "Migrate and synchronize the local SQLite fallback database with PostgreSQL, "
        "and optionally push PENDING_SYNC gate access logs recorded during an outage back to PostgreSQL."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--push-logs",
            action="store_true",
            help="Push PENDING_SYNC gate access logs from sqlite_fallback back into PostgreSQL.",
        )
        parser.add_argument(
            "--skip-migrate",
            action="store_true",
            help="Skip running migrations on sqlite_fallback (useful when already migrated).",
        )

    def handle(self, *args, **options):
        if getattr(settings, "USING_SQLITE_FALLBACK", False):
            raise CommandError(
                "PostgreSQL is currently unreachable (Sekyu is running in SQLite fallback mode). "
                "Restore PostgreSQL connectivity before running sync_sqlite_fallback."
            )

        if not options["skip_migrate"]:
            call_command("migrate", database="sqlite_fallback", verbosity=0)

        pushed_logs = 0
        if options["push_logs"]:
            pending_logs = list(
                GateAccessLog.objects.using("sqlite_fallback")
                .filter(sync_status=GateAccessLog.SyncStatus.PENDING_SYNC)
                .order_by("entry_timestamp")
            )
            with transaction.atomic(using="default"):
                for log in pending_logs:
                    GateAccessLog.objects.using("default").create(
                        guard_user_id=log.guard_user_id,
                        visitor_pass_id=log.visitor_pass_id,
                        household_id=log.household_id,
                        visitor_name=log.visitor_name,
                        visitor_type=log.visitor_type,
                        entry_timestamp=log.entry_timestamp,
                        exit_timestamp=log.exit_timestamp,
                        verification_status=log.verification_status,
                        sync_status=GateAccessLog.SyncStatus.SYNCED,
                        remarks=log.remarks,
                    )
                    log.sync_status = GateAccessLog.SyncStatus.SYNCED
                    log.save(using="sqlite_fallback", update_fields=["sync_status"])
                    pushed_logs += 1

        models_to_mirror = [CustomUser, Household]
        if "vehicles" in settings.INSTALLED_APPS:  # pragma: no branch
            from vehicles.models import Vehicle

            models_to_mirror.append(Vehicle)
        models_to_mirror.extend([VisitorPass, GateAccessLog])
        if "announcements" in settings.INSTALLED_APPS:  # pragma: no branch
            from announcements.models import Announcement

            models_to_mirror.append(Announcement)

        mirrored = {}
        with transaction.atomic(using="sqlite_fallback"):
            for model_cls in models_to_mirror:
                mirrored[model_cls._meta.db_table] = _copy_queryset_to_alias(
                    model_cls, "default", "sqlite_fallback"
                )

        summary = ", ".join(f"{table}={cnt}" for table, cnt in mirrored.items())
        self.stdout.write(
            self.style.SUCCESS(
                f"SQLite fallback synchronized (pushed_pending_logs={pushed_logs}; mirrored: {summary})."
            )
        )
