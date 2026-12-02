from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views import View

from accounts.forms import BootstrapFormMixin
from accounts.models import CustomUser
from dashboard.views import RoleRequiredMixin
from households.models import Household
from .models import GateAccessLog


class WalkInVisitorLogForm(BootstrapFormMixin, forms.ModelForm):
    visitor_name = forms.CharField(
        max_length=100,
        min_length=2,
        required=True,
        label="Visitor / Courier Full Name",
        widget=forms.TextInput(
            attrs={
                "placeholder": "e.g. Roberto Lim (Meralco Technician)",
                "autofocus": True,
            }
        ),
    )
    remarks = forms.CharField(
        max_length=500,
        min_length=5,
        required=True,
        label="Purpose of Entry & ID Verification Notes",
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "e.g. Presented driver's license (last 4 digits 4821); confirmed by homeowner via intercom for AC repair.",
            }
        ),
    )

    class Meta:
        model = GateAccessLog
        fields = (
            "household",
            "visitor_name",
            "visitor_type",
            "verification_status",
            "remarks",
        )
        labels = {
            "household": "Destination Household Unit",
            "visitor_type": "Visitor Category",
            "verification_status": "Gate Clearance Verdict (BR-17)",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["household"].queryset = Household.objects.select_related(
            "user"
        ).order_by("block_number", "lot_number", "street_name")
        if not self.is_bound:
            self.initial.setdefault("visitor_type", GateAccessLog.VisitorType.WALK_IN)
            self.initial.setdefault(
                "verification_status",
                GateAccessLog.VerificationStatus.MANUAL_OVERRIDE,
            )
        self._apply_bootstrap_classes()
        for field_name in ("household", "visitor_type", "verification_status"):
            css = self.fields[field_name].widget.attrs.get("class", "")
            if "form-select" not in css:
                self.fields[field_name].widget.attrs["class"] = f"{css} form-select".strip()

    def clean_visitor_name(self):
        name = " ".join(self.cleaned_data.get("visitor_name", "").strip().split())
        if len(name) < 2:
            raise ValidationError("Visitor full name must be at least 2 characters long.")
        return name

    def clean_remarks(self):
        remarks = " ".join(self.cleaned_data.get("remarks", "").strip().split())
        if len(remarks) < 5:
            raise ValidationError(
                "Please record at least 5 characters explaining the purpose of entry, ID check, or denial reason."
            )
        return remarks

    def clean(self):
        cleaned_data = super().clean()
        household = cleaned_data.get("household")
        verdict = cleaned_data.get("verification_status")
        if (
            household
            and verdict
            in (
                GateAccessLog.VerificationStatus.GRANTED,
                GateAccessLog.VerificationStatus.MANUAL_OVERRIDE,
            )
            and (
                household.hoa_status == Household.HoaStatus.INACTIVE
                or not household.user.is_active
            )
        ):
            self.add_error(
                "household",
                "Cannot grant entry to an INACTIVE household or deactivated homeowner account. Select 'Denied' to log a blocked attempt.",
            )
        return cleaned_data

    def _post_clean(self):
        if self.errors:
            return
        super()._post_clean()


class GuardWalkInLogView(RoleRequiredMixin, View):
    """
    Manual gatehouse fallback logging for unannounced walk-ins, couriers, or
    utility personnel arriving without a digital visitor pass (SDD F-06).
    Uses Post-Redirect-Get (PRG) to prevent duplicate audit logs on refresh.
    """

    template_name = "passes/guard_walkin.html"
    required_role = CustomUser.Role.GUARD
    SESSION_RESULT_KEY = "last_walkin_log_result"

    def _hydrate_session_result(self, log_id):
        if not log_id:
            return None
        return (
            GateAccessLog.objects.select_related("household", "household__user", "guard_user")
            .filter(pk=log_id)
            .first()
        )

    def _get_context(self, form=None, last_log=None):
        return {
            "form": form or WalkInVisitorLogForm(),
            "last_log": last_log,
            "recent_walkins": GateAccessLog.objects.select_related(
                "household", "guard_user"
            )
            .filter(visitor_pass__isnull=True)
            .order_by("-entry_timestamp")[:10],
        }

    def get(self, request, *args, **kwargs):
        last_log_id = request.session.pop(self.SESSION_RESULT_KEY, None)
        return render(
            request,
            self.template_name,
            self._get_context(last_log=self._hydrate_session_result(last_log_id)),
        )

    def post(self, request, *args, **kwargs):
        form = WalkInVisitorLogForm(request.POST)
        if not form.is_valid():
            messages.error(
                request,
                "Unable to record walk-in entry. Please review the highlighted fields.",
            )
            return render(request, self.template_name, self._get_context(form=form))

        now = timezone.now()
        sync_status = (
            GateAccessLog.SyncStatus.PENDING_SYNC
            if getattr(settings, "USING_SQLITE_FALLBACK", False)
            else GateAccessLog.SyncStatus.SYNCED
        )
        with transaction.atomic():
            log = form.save(commit=False)
            log.guard_user = request.user
            log.visitor_pass = None
            log.entry_timestamp = now
            log.sync_status = sync_status
            log.save()

        if log.verification_status == GateAccessLog.VerificationStatus.DENIED:
            messages.warning(
                request,
                f"Walk-in entry DENIED and logged for {log.visitor_name} ({log.household.unit_label}).",
            )
        else:
            messages.success(
                request,
                f"Walk-in entry logged ({log.get_verification_status_display()}) for {log.visitor_name} visiting {log.household.unit_label}.",
            )

        request.session[self.SESSION_RESULT_KEY] = log.pk
        return redirect("guard_walkin_log")
