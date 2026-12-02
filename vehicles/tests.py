from unittest.mock import patch
from django.contrib import admin
from django.contrib.messages import get_messages
from django.db import IntegrityError, connection, transaction
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import CustomUser
from households.models import Household
from vehicles.admin import VehicleAdmin
from vehicles.apps import VehiclesConfig
from vehicles.forms import VehicleForm
from vehicles.models import Vehicle


class VehicleModelAndFormTests(TestCase):
    def setUp(self):
        self.resident_approved = CustomUser.objects.create_user(
            username="veh_res_ok",
            email="veh.ok@sekyu.ph",
            password="SecurePassword123!",
            first_name="Maria",
            last_name="Santos",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
        )
        self.resident_pending = CustomUser.objects.create_user(
            username="veh_res_pending",
            email="veh.pending@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.RESIDENT,
            is_approved=False,
        )
        self.hh_good = Household.objects.create(
            user=self.resident_approved,
            block_number=5,
            lot_number=12,
            street_name="Narra Street",
            hoa_status=Household.HoaStatus.GOOD_STANDING,
        )
        self.hh_delinquent = Household.objects.create(
            user=self.resident_approved,
            block_number=5,
            lot_number=13,
            street_name="Narra Street",
            hoa_status=Household.HoaStatus.DELINQUENT,
        )
        self.hh_pending = Household.objects.create(
            user=self.resident_pending,
            block_number=6,
            lot_number=1,
            street_name="Molave Street",
        )
        self.vehicle = Vehicle.objects.create(
            household=self.hh_good,
            plate_number="abc-1234",
            vehicle_type=Vehicle.VehicleType.SEDAN,
            make_model="  Toyota   Vios  ",
            color="  Pearl   White ",
        )

    def test_app_config_admin_and_normalization(self):
        self.assertEqual(VehiclesConfig.name, "vehicles")
        self.assertIn(Vehicle, admin.site._registry)
        self.assertIsInstance(admin.site._registry[Vehicle], VehicleAdmin)
        self.assertEqual(self.vehicle.plate_number, "ABC1234")
        self.assertEqual(self.vehicle.make_model, "Toyota Vios")
        self.assertEqual(self.vehicle.color, "Pearl White")
        self.assertIn("ABC1234", str(self.vehicle))

        # Duplicate plate violates DB unique constraint (BR-07)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Vehicle.objects.create(
                    household=self.hh_good,
                    plate_number="ABC 1234",
                    vehicle_type=Vehicle.VehicleType.SUV,
                    make_model="Honda CR-V",
                    color="Silver",
                )

        # Invalid vehicle_type violates DB CheckConstraint (BR-08)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO vehicles (
                            household_id, plate_number, vehicle_type, make_model, color, created_at
                        ) VALUES (%s, 'XYZ9999', 'SPACESHIP', 'Test', 'Red', CURRENT_TIMESTAMP)
                        """,
                        [self.hh_good.pk],
                    )

        # ON DELETE CASCADE removes vehicles when household is deleted (SDD 4.4)
        temp_hh = Household.objects.create(
            user=self.resident_approved,
            block_number=8,
            lot_number=8,
            street_name="Acacia Lane",
        )
        temp_veh = Vehicle.objects.create(
            household=temp_hh,
            plate_number="CAS1001",
            vehicle_type=Vehicle.VehicleType.MOTORCYCLE,
            make_model="Honda Click",
            color="Black",
        )
        temp_hh.delete()
        self.assertFalse(Vehicle.objects.filter(pk=temp_veh.pk).exists())

    def test_vehicle_form_validation_and_business_rules(self):
        # Unbound form without user still applies form-select
        no_user = VehicleForm()
        self.assertIn("form-select", no_user.fields["vehicle_type"].widget.attrs["class"])

        # Pre-existing form-select class branch
        pre_form = VehicleForm(user=self.resident_approved)
        pre_form.fields["household"].widget.attrs["class"] = "form-select"
        pre_form.__init__(user=self.resident_approved)

        # Unapproved resident blocked (F-03 / BR-13)
        unapp_form = VehicleForm(
            user=self.resident_pending,
            data={
                "household": self.hh_pending.pk,
                "plate_number": "DEF 5678",
                "vehicle_type": Vehicle.VehicleType.SEDAN,
                "make_model": "Honda City",
                "color": "White",
            },
        )
        self.assertFalse(unapp_form.is_valid())
        self.assertIn("household", unapp_form.errors)

        # Delinquent household, invalid plate chars, duplicate plate, short make/color
        bad_form = VehicleForm(
            user=self.resident_approved,
            data={
                "household": self.hh_delinquent.pk,
                "plate_number": "AB@123",
                "vehicle_type": Vehicle.VehicleType.SEDAN,
                "make_model": "A",
                "color": "B",
            },
        )
        self.assertFalse(bad_form.is_valid())
        self.assertIn("household", bad_form.errors)
        self.assertIn("plate_number", bad_form.errors)
        self.assertIn("make_model", bad_form.errors)
        self.assertIn("color", bad_form.errors)

        # Too-short normalized plate & duplicate plate (BR-07)
        short_plate = VehicleForm(
            user=self.resident_approved,
            data={
                "household": self.hh_good.pk,
                "plate_number": "A-1",
                "vehicle_type": Vehicle.VehicleType.SEDAN,
                "make_model": "Toyota Wigo",
                "color": "Red",
            },
        )
        self.assertFalse(short_plate.is_valid())
        self.assertIn("plate_number", short_plate.errors)

        dup_plate = VehicleForm(
            user=self.resident_approved,
            data={
                "household": self.hh_good.pk,
                "plate_number": "abc 1234",
                "vehicle_type": Vehicle.VehicleType.SUV,
                "make_model": "Mitsubishi Montero",
                "color": "Black",
            },
        )
        self.assertFalse(dup_plate.is_valid())
        self.assertIn("plate_number", dup_plate.errors)
        self.assertNotIn("vehicles_plate_number_upper_uniq", str(dup_plate.errors))

        # Direct clean method edge cases
        dup_plate.cleaned_data = {
            "plate_number": "   ",
            "make_model": "x",
            "color": "y",
            "household": self.hh_pending,
        }
        with self.assertRaises(Exception):
            dup_plate.clean_plate_number()
        with self.assertRaises(Exception):
            dup_plate.clean_make_model()
        with self.assertRaises(Exception):
            dup_plate.clean_color()
        with self.assertRaises(Exception):
            dup_plate.clean_household()

        # Editing own vehicle keeping same plate succeeds
        edit_form = VehicleForm(
            instance=self.vehicle,
            user=self.resident_approved,
            data={
                "household": self.hh_good.pk,
                "plate_number": "ABC-1234",
                "vehicle_type": Vehicle.VehicleType.SEDAN,
                "make_model": "Toyota Vios G",
                "color": "Silver",
            },
        )
        self.assertTrue(edit_form.is_valid(), edit_form.errors)
        self.assertEqual(edit_form.cleaned_data["plate_number"], "ABC1234")


class VehicleViewsAndAccessTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.resident_a = CustomUser.objects.create_user(
            username="veh_res_a",
            email="veh.a@sekyu.ph",
            password="SecurePassword123!",
            first_name="Maria",
            last_name="Santos",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
        )
        self.resident_b = CustomUser.objects.create_user(
            username="veh_res_b",
            email="veh.b@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.RESIDENT,
            is_approved=False,
        )
        self.guard = CustomUser.objects.create_user(
            username="veh_guard",
            email="veh.guard@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.GUARD,
        )
        self.admin = CustomUser.objects.create_user(
            username="veh_admin",
            email="veh.admin@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.ADMIN,
        )
        self.hh_a = Household.objects.create(
            user=self.resident_a,
            block_number=4,
            lot_number=7,
            street_name="Narra Street",
        )
        self.veh_a = Vehicle.objects.create(
            household=self.hh_a,
            plate_number="NAA4567",
            vehicle_type=Vehicle.VehicleType.SUV,
            make_model="Toyota Fortuner",
            color="Black",
        )

    def test_role_isolation_and_anonymous_redirects(self):
        for url in (
            reverse("vehicle_list"),
            reverse("vehicle_create"),
            reverse("vehicle_edit", kwargs={"pk": self.veh_a.pk}),
            reverse("vehicle_delete", kwargs={"pk": self.veh_a.pk}),
            reverse("vehicle_directory"),
        ):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse("login"), resp.url)

        # Resident blocked from Guard/Admin directory (403)
        self.client.force_login(self.resident_a)
        self.assertEqual(self.client.get(reverse("vehicle_directory")).status_code, 403)

        # Guard & Admin blocked from resident vehicle CRUD (403)
        for non_res in (self.guard, self.admin):
            self.client.force_login(non_res)
            self.assertEqual(self.client.get(reverse("vehicle_list")).status_code, 403)
            self.assertEqual(self.client.get(reverse("vehicle_create")).status_code, 403)
            self.assertEqual(self.client.get(reverse("vehicle_directory")).status_code, 200)

        # Resident B blocked from Resident A's vehicle edit/delete (IDOR 403)
        self.client.force_login(self.resident_b)
        self.assertEqual(self.client.get(reverse("vehicle_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("vehicle_create")).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("vehicle_edit", kwargs={"pk": self.veh_a.pk})).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("vehicle_delete", kwargs={"pk": self.veh_a.pk})).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(reverse("vehicle_delete", kwargs={"pk": self.veh_a.pk})).status_code,
            403,
        )
        # Non-existent ID returns 404
        self.assertEqual(
            self.client.get(reverse("vehicle_edit", kwargs={"pk": 999999})).status_code,
            404,
        )

    def test_resident_vehicle_crud_and_integrity_error_handling(self):
        self.client.force_login(self.resident_a)

        # List view query check (no N+1)
        with self.assertNumQueries(4):
            list_resp = self.client.get(reverse("vehicle_list"))
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, "NAA4567")

        # Invalid create
        bad_create = self.client.post(
            reverse("vehicle_create"),
            {
                "household": self.hh_a.pk,
                "plate_number": "NAA-4567",
                "vehicle_type": Vehicle.VehicleType.SEDAN,
                "make_model": "Honda Civic",
                "color": "White",
            },
        )
        self.assertEqual(bad_create.status_code, 200)
        self.assertContains(bad_create, "already registered")

        # Concurrent IntegrityError handled gracefully on create
        with patch.object(Vehicle, "save", side_effect=IntegrityError("duplicate")):
            race_create = self.client.post(
                reverse("vehicle_create"),
                {
                    "household": self.hh_a.pk,
                    "plate_number": "NEW 8888",
                    "vehicle_type": Vehicle.VehicleType.VAN,
                    "make_model": "Toyota Hiace",
                    "color": "White",
                },
            )
            self.assertEqual(race_create.status_code, 200)
            self.assertContains(race_create, "BR-07")

        # Valid create
        ok_create = self.client.post(
            reverse("vehicle_create"),
            {
                "household": self.hh_a.pk,
                "plate_number": "nbp-9012",
                "vehicle_type": Vehicle.VehicleType.MOTORCYCLE,
                "make_model": "Honda Click 125i",
                "color": "Matte Black",
            },
            follow=True,
        )
        self.assertRedirects(ok_create, reverse("vehicle_list"))
        created = Vehicle.objects.get(plate_number="NBP9012")

        # Edit (GET, invalid POST, race IntegrityError, valid POST)
        self.assertEqual(
            self.client.get(reverse("vehicle_edit", kwargs={"pk": created.pk})).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                reverse("vehicle_edit", kwargs={"pk": created.pk}),
                {
                    "household": self.hh_a.pk,
                    "plate_number": "!!",
                    "vehicle_type": Vehicle.VehicleType.MOTORCYCLE,
                    "make_model": "X",
                    "color": "Y",
                },
            ).status_code,
            200,
        )
        with patch.object(Vehicle, "save", side_effect=IntegrityError("duplicate")):
            race_edit = self.client.post(
                reverse("vehicle_edit", kwargs={"pk": created.pk}),
                {
                    "household": self.hh_a.pk,
                    "plate_number": "NBP9013",
                    "vehicle_type": Vehicle.VehicleType.MOTORCYCLE,
                    "make_model": "Honda Click 160",
                    "color": "Red",
                },
            )
            self.assertEqual(race_edit.status_code, 200)

        ok_edit = self.client.post(
            reverse("vehicle_edit", kwargs={"pk": created.pk}),
            {
                "household": self.hh_a.pk,
                "plate_number": "nbp 9013",
                "vehicle_type": Vehicle.VehicleType.MOTORCYCLE,
                "make_model": "Honda Click 160",
                "color": "Red",
            },
            follow=True,
        )
        self.assertRedirects(ok_edit, reverse("vehicle_list"))
        created.refresh_from_db()
        self.assertEqual(created.plate_number, "NBP9013")

        # Delete confirm GET + POST delete
        self.assertEqual(
            self.client.get(reverse("vehicle_delete", kwargs={"pk": created.pk})).status_code,
            200,
        )
        del_resp = self.client.post(
            reverse("vehicle_delete", kwargs={"pk": created.pk}),
            follow=True,
        )
        self.assertRedirects(del_resp, reverse("vehicle_list"))
        self.assertFalse(Vehicle.objects.filter(pk=created.pk).exists())
        self.assertTrue(
            any("removed from your household registry" in str(m) for m in get_messages(del_resp.wsgi_request))
        )

    def test_guard_and_admin_vehicle_directory_lookup(self):
        # Add restricted household vehicle to cover Restricted badge branch
        hh_rest = Household.objects.create(
            user=self.resident_b,
            block_number=9,
            lot_number=3,
            street_name="Yakal Road",
        )
        Vehicle.objects.create(
            household=hh_rest,
            plate_number="RES0001",
            vehicle_type=Vehicle.VehicleType.TRUCK,
            make_model="Isuzu Elf",
            color="Blue",
        )

        self.client.force_login(self.guard)
        resp = self.client.get(reverse("vehicle_directory") + "?q=naa-4567&type=SUV")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "NAA4567")
        self.assertNotContains(resp, "RES0001")

        # Non-alphanumeric query (normalized_q empty) & empty result state
        empty_resp = self.client.get(reverse("vehicle_directory") + "?q=---")
        self.assertEqual(empty_resp.status_code, 200)
        self.assertContains(empty_resp, "No registered vehicles match your lookup")

        # Admin sees full directory including restricted vehicle
        self.client.force_login(self.admin)
        admin_resp = self.client.get(reverse("vehicle_directory"))
        self.assertEqual(admin_resp.status_code, 200)
        self.assertContains(admin_resp, "RES0001")
        self.assertContains(admin_resp, "Restricted")
