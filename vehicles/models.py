import re
from django.core.validators import MinLengthValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper


class Vehicle(models.Model):
    class VehicleType(models.TextChoices):
        SEDAN = "SEDAN", "Sedan"
        SUV = "SUV", "SUV"
        VAN = "VAN", "Van"
        MOTORCYCLE = "MOTORCYCLE", "Motorcycle"
        TRUCK = "TRUCK", "Truck"
        OTHER = "OTHER", "Other"

    household = models.ForeignKey(
        "households.Household",
        on_delete=models.CASCADE,
        db_column="household_id",
        related_name="vehicles",
        help_text="Household unit that owns and garages the registered vehicle.",
    )
    plate_number = models.CharField(
        max_length=15,
        unique=True,
        validators=[
            RegexValidator(
                regex=r"^[A-Z0-9]{4,15}$",
                message="License plate must be 4 to 15 uppercase alphanumeric characters (BR-07).",
            )
        ],
        help_text="Official vehicular license plate or conduction sticker number in uppercase alphanumeric format (BR-07).",
    )
    vehicle_type = models.CharField(
        max_length=20,
        choices=VehicleType.choices,
        default=VehicleType.SEDAN,
        help_text="Classification category of the vehicular asset (BR-08).",
    )
    make_model = models.CharField(
        max_length=100,
        validators=[MinLengthValidator(2)],
        help_text="Brand manufacturer and vehicle model (e.g., Toyota Vios, Honda Click).",
    )
    color = models.CharField(
        max_length=30,
        validators=[MinLengthValidator(2)],
        help_text="Predominant exterior vehicle paint color.",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Timestamp recording when the vehicle was registered.",
    )

    class Meta:
        db_table = "vehicles"
        ordering = ["plate_number"]
        indexes = [
            models.Index(
                fields=["plate_number"],
                name="vehicles_plate_number_idx",
            ),
            models.Index(
                fields=["vehicle_type"],
                name="vehicles_vehicle_type_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                Upper("plate_number"),
                name="vehicles_plate_number_upper_uniq",
                violation_error_message=(
                    "A vehicle with this license plate number is already registered in the subdivision (BR-07)."
                ),
            ),
            models.CheckConstraint(
                condition=Q(plate_number__regex=r"^[A-Z0-9]{4,15}$"),
                name="vehicles_plate_alphanumeric_check",
                violation_error_message=(
                    "License plate must be 4 to 15 uppercase alphanumeric characters (BR-07)."
                ),
            ),
            models.CheckConstraint(
                condition=Q(
                    vehicle_type__in=["SEDAN", "SUV", "VAN", "MOTORCYCLE", "TRUCK", "OTHER"]
                ),
                name="vehicles_type_valid_check",
                violation_error_message="Invalid vehicle category selected (BR-08).",
            ),
            models.CheckConstraint(
                condition=~Q(make_model=""),
                name="vehicles_make_model_nonempty_check",
                violation_error_message="Vehicle make and model cannot be blank.",
            ),
            models.CheckConstraint(
                condition=~Q(color=""),
                name="vehicles_color_nonempty_check",
                violation_error_message="Vehicle color cannot be blank.",
            ),
        ]

    @staticmethod
    def normalize_plate(raw_plate):
        return re.sub(r"[^A-Za-z0-9]", "", (raw_plate or "").strip()).upper()

    def save(self, *args, **kwargs):
        if self.plate_number:
            self.plate_number = self.normalize_plate(self.plate_number)
        if self.make_model:
            self.make_model = " ".join(self.make_model.strip().split())
        if self.color:
            self.color = " ".join(self.color.strip().split())
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.plate_number} — {self.make_model} ({self.get_vehicle_type_display()})"
