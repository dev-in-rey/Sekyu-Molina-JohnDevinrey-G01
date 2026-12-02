import re
from django import forms
from django.core.exceptions import ValidationError

from accounts.forms import BootstrapFormMixin
from households.models import Household
from .models import Vehicle


class VehicleForm(BootstrapFormMixin, forms.ModelForm):
    plate_number = forms.CharField(
        max_length=20,
        required=True,
        label="License Plate / Conduction Sticker",
        widget=forms.TextInput(
            attrs={
                "placeholder": "e.g. ABC 1234 or ABC-1234",
                "style": "text-transform: uppercase;",
            }
        ),
    )
    make_model = forms.CharField(
        max_length=100,
        min_length=2,
        required=True,
        label="Make & Model",
        widget=forms.TextInput(
            attrs={
                "placeholder": "e.g. Toyota Vios, Honda Click 125i",
            }
        ),
    )
    color = forms.CharField(
        max_length=30,
        min_length=2,
        required=True,
        label="Exterior Color",
        widget=forms.TextInput(
            attrs={
                "placeholder": "e.g. Pearl White, Matte Black",
            }
        ),
    )

    class Meta:
        model = Vehicle
        fields = ("household", "plate_number", "vehicle_type", "make_model", "color")
        labels = {
            "household": "Registered Household Unit",
            "vehicle_type": "Vehicle Category",
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if self.user is not None:
            self.fields["household"].queryset = Household.objects.filter(
                user=self.user
            ).order_by("block_number", "lot_number")
        self._apply_bootstrap_classes()
        for field_name in ("household", "vehicle_type"):
            css = self.fields[field_name].widget.attrs.get("class", "")
            if "form-select" not in css:
                self.fields[field_name].widget.attrs["class"] = f"{css} form-select".strip()

    def clean_household(self):
        household = self.cleaned_data.get("household")
        if self.user is not None and not self.user.is_approved:
            raise ValidationError(
                "Your resident account must be approved by an HOA Administrator before registering vehicles (F-03 / BR-13)."
            )
        if self.user is not None and household and household.user_id != self.user.id:
            raise ValidationError(
                "You can only register vehicles under your own household units."
            )
        if household and not household.is_verified_for_passes:
            raise ValidationError(
                "Vehicles can only be registered for verified households in Good Standing with the HOA (F-03 / BR-13)."
            )
        return household

    def clean_plate_number(self):
        raw = (self.cleaned_data.get("plate_number") or "").strip()
        if not raw:
            raise ValidationError("License plate number is required.")
        if not re.fullmatch(r"^[A-Za-z0-9\s\-]+$", raw):
            raise ValidationError(
                "License plate may only contain letters, numbers, spaces, or hyphens (BR-07)."
            )
        normalized = Vehicle.normalize_plate(raw)
        if not re.fullmatch(r"^[A-Z0-9]{4,15}$", normalized):
            raise ValidationError(
                "Normalized license plate must be 4 to 15 uppercase alphanumeric characters (BR-07)."
            )
        qs = Vehicle.objects.filter(plate_number__iexact=normalized)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(
                f"License plate '{normalized}' is already registered in the subdivision directory (BR-07)."
            )
        return normalized

    def clean_make_model(self):
        value = " ".join(self.cleaned_data.get("make_model", "").strip().split())
        if len(value) < 2:
            raise ValidationError("Vehicle make and model must be at least 2 characters long.")
        return value

    def clean_color(self):
        value = " ".join(self.cleaned_data.get("color", "").strip().split())
        if len(value) < 2:
            raise ValidationError("Vehicle exterior color must be at least 2 characters long.")
        return value

    def _post_clean(self):
        if self.errors:
            return
        super()._post_clean()
