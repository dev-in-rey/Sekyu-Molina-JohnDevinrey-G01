import re
from datetime import timedelta
from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.forms import BootstrapFormMixin
from households.models import Household
from .models import VisitorPass


class VisitorPassForm(BootstrapFormMixin, forms.ModelForm):
    visitor_name = forms.CharField(
        max_length=100,
        min_length=2,
        required=True,
        label="Visitor Full Name",
        widget=forms.TextInput(
            attrs={
                "placeholder": "e.g. Carlo Mendoza (GrabExpress)",
            }
        ),
    )
    visitor_phone = forms.CharField(
        max_length=20,
        required=False,
        label="Visitor Contact Number (Optional)",
        widget=forms.TextInput(
            attrs={
                "placeholder": "e.g. +63 917 555 0199",
            }
        ),
    )
    valid_from = forms.DateTimeField(
        required=True,
        label="Valid From",
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )
    valid_until = forms.DateTimeField(
        required=True,
        label="Valid Until (Expiration)",
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )

    class Meta:
        model = VisitorPass
        fields = (
            "household",
            "visitor_name",
            "visitor_phone",
            "visitor_type",
            "valid_from",
            "valid_until",
            "is_multi_entry",
        )
        labels = {
            "household": "Destination Household Unit",
            "visitor_type": "Visitor Category",
            "is_multi_entry": "Allow multiple entries within validity window",
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if self.user is not None:
            self.fields["household"].queryset = Household.objects.filter(
                user=self.user
            ).order_by("block_number", "lot_number")
        if not self.is_bound and not self.instance.pk:
            now_local = timezone.localtime(timezone.now()).replace(second=0, microsecond=0)
            self.initial.setdefault("valid_from", now_local.strftime("%Y-%m-%dT%H:%M"))
            self.initial.setdefault(
                "valid_until",
                (now_local + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M"),
            )
        self._apply_bootstrap_classes()
        for field_name in ("household", "visitor_type"):
            css = self.fields[field_name].widget.attrs.get("class", "")
            if "form-select" not in css:
                self.fields[field_name].widget.attrs["class"] = f"{css} form-select".strip()

    def clean_visitor_name(self):
        name = " ".join(self.cleaned_data.get("visitor_name", "").strip().split())
        if not name:
            raise ValidationError("Visitor full name is required.")
        if len(name) < 2:
            raise ValidationError("Visitor full name must be at least 2 characters long.")
        return name

    def clean_visitor_phone(self):
        phone = (self.cleaned_data.get("visitor_phone") or "").strip()
        if phone and not re.fullmatch(r"^[0-9+\-\s()]{7,20}$", phone):
            raise ValidationError(
                "Enter a valid contact phone number (7 to 20 digits, +, -, spaces, or parentheses)."
            )
        return phone or None

    def clean_household(self):
        household = self.cleaned_data.get("household")
        if self.user is not None and not self.user.is_approved:
            raise ValidationError(
                "Your resident account must be approved by an HOA Administrator before generating visitor passes (BR-13)."
            )
        if self.user is not None and household and household.user_id != self.user.id:
            raise ValidationError(
                "You can only generate visitor passes for your own registered household units."
            )
        if household and not household.is_verified_for_passes:
            raise ValidationError(
                "Visitor passes cannot be generated for a household unit that is not verified or not in Good Standing with the HOA (BR-13)."
            )
        return household

    def clean(self):
        cleaned_data = super().clean()
        valid_from = cleaned_data.get("valid_from")
        valid_until = cleaned_data.get("valid_until")
        now = timezone.now()
        if valid_from and valid_until and valid_until <= valid_from:
            self.add_error(
                None,
                "Scheduled expiration time (Valid Until) must be later than the start time (Valid From) (BR-09).",
            )
        if valid_until and valid_until <= now:
            self.add_error(
                "valid_until",
                "Scheduled expiration time (Valid Until) must be in the future.",
            )
        if not self.instance.pk and valid_from and valid_from < now - timedelta(minutes=15):
            self.add_error(
                "valid_from",
                "Start time (Valid From) cannot be set in the past.",
            )
        return cleaned_data

    def _post_clean(self):
        # Prevent Django from appending raw DB check constraint names when
        # form validation has already flagged an invalid window or field.
        if self.errors:
            return
        super()._post_clean()


class GuardPinValidationForm(BootstrapFormMixin, forms.Form):
    access_pin = forms.CharField(
        max_length=4,
        required=False,
        label="4-Digit Visitor Access PIN",
        widget=forms.TextInput(
            attrs={
                "placeholder": "0000",
                "inputmode": "numeric",
                "maxlength": "4",
                "autocomplete": "off",
                "autofocus": True,
                "class": "form-control font-mono-code text-center fs-4 fw-bold",
            }
        ),
    )
    qr_token = forms.CharField(
        max_length=255,
        required=False,
        label="Scanned / Pasted QR Security Token",
        widget=forms.TextInput(
            attrs={
                "placeholder": "SKP-...",
                "autocomplete": "off",
                "class": "form-control font-mono-code",
            }
        ),
    )
    remarks = forms.CharField(
        max_length=255,
        required=False,
        label="Checkpoint Remarks (Optional)",
        widget=forms.TextInput(
            attrs={
                "placeholder": "e.g. Plate ABC-1234, courier ID verified at gatehouse",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()

    def clean_access_pin(self):
        pin = (self.cleaned_data.get("access_pin") or "").strip()
        if pin and not re.fullmatch(r"^[0-9]{4}$", pin):
            raise ValidationError(
                "Access PIN must consist of an exact 4-digit numeric string (BR-10)."
            )
        return pin

    def clean_qr_token(self):
        token = (self.cleaned_data.get("qr_token") or "").strip()
        if token and not re.fullmatch(r"^SKP-[A-Za-z0-9_\-]{8,250}$", token):
            raise ValidationError(
                "Invalid QR token format. Expected a Sekyu cryptographic pass token starting with 'SKP-' (BR-11)."
            )
        return token

    def clean(self):
        cleaned_data = super().clean()
        pin = cleaned_data.get("access_pin")
        token = cleaned_data.get("qr_token")
        if not pin and not token and not self.errors:
            self.add_error(
                "access_pin",
                "Enter an exact 4-digit security PIN or scan/paste a visitor QR token (BR-10 / BR-11).",
            )
        return cleaned_data
