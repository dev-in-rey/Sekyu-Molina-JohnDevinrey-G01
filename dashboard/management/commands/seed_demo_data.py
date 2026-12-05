from datetime import timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import CustomUser
from announcements.models import Announcement
from households.models import Household
from passes.models import GateAccessLog, VisitorPass
from vehicles.models import Vehicle


class Command(BaseCommand):
    help = (
        "Idempotently seed Sekyu demo accounts (Admin, Guard, Resident, Pending Resident) "
        "and sample households, vehicles, visitor passes, gate access logs, and HOA notices."
    )

    def _ensure_user(self, username, defaults, password):
        user, created = CustomUser.objects.get_or_create(
            username=username,
            defaults=defaults,
        )
        if created:
            user.set_password(password)
            user.save()
        return user, created

    @transaction.atomic
    def handle(self, *args, **options):
        now = timezone.now()

        admin_user, _ = self._ensure_user(
            username="demo_admin",
            defaults={
                "email": "admin.demo@sekyu.ph",
                "first_name": "John",
                "last_name": "Molina",
                "phone_number": "+63 917 100 0001",
                "role": CustomUser.Role.ADMIN,
                "is_approved": True,
                "is_staff": True,
                "is_superuser": True,
            },
            password="SekyuAdmin2026!",
        )

        guard_user, _ = self._ensure_user(
            username="demo_guard",
            defaults={
                "email": "guard.demo@sekyu.ph",
                "first_name": "Ramon",
                "last_name": "Bautista",
                "phone_number": "+63 917 200 0002",
                "role": CustomUser.Role.GUARD,
                "is_approved": True,
            },
            password="SekyuGuard2026!",
        )

        resident_user, _ = self._ensure_user(
            username="demo_resident",
            defaults={
                "email": "resident.demo@sekyu.ph",
                "first_name": "Maria",
                "last_name": "Santos",
                "phone_number": "+63 917 300 0003",
                "role": CustomUser.Role.RESIDENT,
                "is_approved": True,
            },
            password="SekyuResident2026!",
        )

        self._ensure_user(
            username="demo_pending",
            defaults={
                "email": "pending.demo@sekyu.ph",
                "first_name": "Juan",
                "last_name": "Dela Cruz",
                "phone_number": "+63 917 400 0004",
                "role": CustomUser.Role.RESIDENT,
                "is_approved": False,
            },
            password="SekyuPending2026!",
        )

        hh_primary, _ = Household.objects.get_or_create(
            block_number=5,
            lot_number=12,
            street_name="Narra Street",
            defaults={
                "user": resident_user,
                "hoa_status": Household.HoaStatus.GOOD_STANDING,
            },
        )
        hh_secondary, _ = Household.objects.get_or_create(
            block_number=2,
            lot_number=8,
            street_name="Molave Avenue",
            defaults={
                "user": resident_user,
                "hoa_status": Household.HoaStatus.GOOD_STANDING,
            },
        )

        Vehicle.objects.get_or_create(
            plate_number="ABC1234",
            defaults={
                "household": hh_primary,
                "vehicle_type": Vehicle.VehicleType.SEDAN,
                "make_model": "Toyota Vios",
                "color": "Silver Metallic",
            },
        )
        Vehicle.objects.get_or_create(
            plate_number="XYZ9087",
            defaults={
                "household": hh_secondary,
                "vehicle_type": Vehicle.VehicleType.SUV,
                "make_model": "Mitsubishi Montero Sport",
                "color": "Pearl White",
            },
        )

        VisitorPass.objects.get_or_create(
            qr_token="SKP-DEMO-ACTIVE-SINGLE-001",
            defaults={
                "household": hh_primary,
                "visitor_name": "Carlo Mendoza",
                "visitor_phone": "+63 917 555 1010",
                "visitor_type": VisitorPass.VisitorType.GUEST,
                "access_pin": "8056",
                "valid_from": now - timedelta(hours=1),
                "valid_until": now + timedelta(days=7),
                "is_multi_entry": False,
                "status": VisitorPass.Status.ACTIVE,
            },
        )
        VisitorPass.objects.get_or_create(
            qr_token="SKP-DEMO-ACTIVE-MULTI-002",
            defaults={
                "household": hh_primary,
                "visitor_name": "Lalamove Express Rider",
                "visitor_phone": "+63 917 555 2020",
                "visitor_type": VisitorPass.VisitorType.DELIVERY,
                "access_pin": "4412",
                "valid_from": now - timedelta(hours=1),
                "valid_until": now + timedelta(days=7),
                "is_multi_entry": True,
                "status": VisitorPass.Status.ACTIVE,
            },
        )
        used_pass, _ = VisitorPass.objects.get_or_create(
            qr_token="SKP-DEMO-USED-SERVICE-003",
            defaults={
                "household": hh_primary,
                "visitor_name": "Elena Villanueva",
                "visitor_phone": "+63 917 555 3030",
                "visitor_type": VisitorPass.VisitorType.SERVICE,
                "access_pin": "2309",
                "valid_from": now - timedelta(hours=3),
                "valid_until": now + timedelta(hours=5),
                "is_multi_entry": False,
                "status": VisitorPass.Status.USED,
            },
        )

        if not GateAccessLog.objects.filter(visitor_pass=used_pass).exists():
            GateAccessLog.objects.create(
                guard_user=guard_user,
                visitor_pass=used_pass,
                household=hh_primary,
                visitor_name=used_pass.visitor_name,
                visitor_type=GateAccessLog.VisitorType.SERVICE,
                entry_timestamp=now - timedelta(hours=2),
                exit_timestamp=now - timedelta(hours=1, minutes=15),
                verification_status=GateAccessLog.VerificationStatus.GRANTED,
                sync_status=GateAccessLog.SyncStatus.SYNCED,
                remarks="Verified via 4-digit PIN at main subdivision gate.",
            )

        if not GateAccessLog.objects.filter(
            visitor_pass__isnull=True,
            visitor_name="PLDT Fiber Technician",
            household=hh_secondary,
        ).exists():
            GateAccessLog.objects.create(
                guard_user=guard_user,
                visitor_pass=None,
                household=hh_secondary,
                visitor_name="PLDT Fiber Technician",
                visitor_type=GateAccessLog.VisitorType.WALK_IN,
                entry_timestamp=now - timedelta(minutes=35),
                exit_timestamp=None,
                verification_status=GateAccessLog.VerificationStatus.MANUAL_OVERRIDE,
                sync_status=GateAccessLog.SyncStatus.SYNCED,
                remarks="Walk-in utility dispatch confirmed with homeowner by phone.",
            )

        announcements = [
            (
                "Main Gate QR & 4-Digit PIN Verification Now Live",
                "Homeowners in Good Standing can now issue digital QR and 4-digit PIN visitor passes "
                "prior to guest or courier arrival for faster sub-15-second guardhouse clearance.",
                Announcement.PriorityLevel.URGENT,
            ),
            (
                "Subdivision Water Pressure Maintenance — Saturday 10:00 PM",
                "Scheduled cistern inspection will run from 10:00 PM to 2:00 AM. "
                "Please store reserve household water ahead of time.",
                Announcement.PriorityLevel.HIGH,
            ),
            (
                "Updated Resident Vehicle Registry & Delivery Guidelines",
                "Please register all family cars and motorcycles in the Vehicles portal so on-duty "
                "security guards can verify authorized plates swiftly during peak hours.",
                Announcement.PriorityLevel.NORMAL,
            ),
        ]
        for title, content, priority in announcements:
            Announcement.objects.get_or_create(
                title=title,
                defaults={
                    "admin_user": admin_user,
                    "content": content,
                    "priority_level": priority,
                },
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Sekyu demo data ready: users=demo_admin, demo_guard, demo_resident, demo_pending."
            )
        )
