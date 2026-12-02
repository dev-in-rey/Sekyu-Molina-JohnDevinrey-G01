from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from accounts.models import CustomUser
from dashboard.views import RoleRequiredMixin
from households.models import Household
from .forms import VehicleForm
from .models import Vehicle


class VehicleListView(RoleRequiredMixin, ListView):
    model = Vehicle
    template_name = "vehicles/vehicle_list.html"
    context_object_name = "vehicles"
    required_role = CustomUser.Role.RESIDENT

    def get_queryset(self):
        return (
            Vehicle.objects.select_related("household", "household__user")
            .filter(household__user=self.request.user)
            .order_by("plate_number")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        hh_stats = Household.objects.filter(user=self.request.user).aggregate(
            total=Count("id"),
            good=Count("id", filter=Q(hoa_status=Household.HoaStatus.GOOD_STANDING)),
        )
        context["user_households_count"] = hh_stats["total"]
        context["can_register_vehicle"] = bool(
            self.request.user.is_approved and hh_stats["good"] > 0
        )
        return context


class VehicleCreateView(RoleRequiredMixin, SuccessMessageMixin, CreateView):
    model = Vehicle
    form_class = VehicleForm
    template_name = "vehicles/vehicle_form.html"
    success_url = reverse_lazy("vehicle_list")
    success_message = "Vehicle registered successfully in the subdivision directory!"
    required_role = CustomUser.Role.RESIDENT

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["has_households"] = Household.objects.filter(
            user=self.request.user
        ).exists()
        return context

    def form_valid(self, form):
        try:
            with transaction.atomic():
                return super().form_valid(form)
        except IntegrityError:
            form.add_error(
                "plate_number",
                "A vehicle with this license plate number is already registered in the subdivision (BR-07).",
            )
            return self.form_invalid(form)

    def form_invalid(self, form):
        messages.error(
            self.request,
            "Unable to register vehicle. Please review the highlighted validation errors.",
        )
        return super().form_invalid(form)


class VehicleUpdateView(RoleRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Vehicle
    form_class = VehicleForm
    template_name = "vehicles/vehicle_form.html"
    success_url = reverse_lazy("vehicle_list")
    success_message = "Vehicle details updated successfully!"
    required_role = CustomUser.Role.RESIDENT

    def get_object(self, queryset=None):
        vehicle = get_object_or_404(
            Vehicle.objects.select_related("household", "household__user"),
            pk=self.kwargs["pk"],
        )
        if vehicle.household.user_id != self.request.user.id:
            raise PermissionDenied("You can only modify vehicles belonging to your own household.")
        return vehicle

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["has_households"] = True
        return context

    def form_valid(self, form):
        try:
            with transaction.atomic():
                return super().form_valid(form)
        except IntegrityError:
            form.add_error(
                "plate_number",
                "A vehicle with this license plate number is already registered in the subdivision (BR-07).",
            )
            return self.form_invalid(form)

    def form_invalid(self, form):
        messages.error(
            self.request,
            "Please correct the highlighted errors before saving changes to this vehicle.",
        )
        return super().form_invalid(form)


class VehicleDeleteView(RoleRequiredMixin, DeleteView):
    model = Vehicle
    template_name = "vehicles/vehicle_confirm_delete.html"
    context_object_name = "vehicle"
    success_url = reverse_lazy("vehicle_list")
    required_role = CustomUser.Role.RESIDENT

    def get_object(self, queryset=None):
        vehicle = get_object_or_404(
            Vehicle.objects.select_related("household"),
            pk=self.kwargs["pk"],
        )
        if vehicle.household.user_id != self.request.user.id:
            raise PermissionDenied("You can only remove vehicles belonging to your own household.")
        return vehicle

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        plate = self.object.plate_number
        with transaction.atomic():
            self.object.delete()
        messages.success(
            request,
            f"Vehicle '{plate}' has been removed from your household registry.",
        )
        return redirect(self.success_url)


class VehicleDirectoryView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    """
    Guardhouse & HOA Admin read-only authorized resident vehicle quick-lookup (F-03 / Could Have #3).
    """

    model = Vehicle
    template_name = "vehicles/vehicle_directory.html"
    context_object_name = "vehicles"

    def test_func(self):
        return bool(
            self.request.user.is_authenticated
            and self.request.user.is_active
            and self.request.user.role in (CustomUser.Role.GUARD, CustomUser.Role.ADMIN)
        )

    def get_queryset(self):
        qs = Vehicle.objects.select_related("household", "household__user")
        type_filter = self.request.GET.get("type", "").strip().upper()
        valid_types = {choice[0] for choice in Vehicle.VehicleType.choices}
        if type_filter in valid_types:
            qs = qs.filter(vehicle_type=type_filter)

        search_q = self.request.GET.get("q", "").strip()
        if search_q:
            normalized_q = Vehicle.normalize_plate(search_q)
            query = (
                Q(plate_number__icontains=search_q)
                | Q(make_model__icontains=search_q)
                | Q(color__icontains=search_q)
                | Q(household__street_name__icontains=search_q)
                | Q(household__user__username__icontains=search_q)
                | Q(household__user__first_name__icontains=search_q)
                | Q(household__user__last_name__icontains=search_q)
            )
            if normalized_q:
                query |= Q(plate_number__icontains=normalized_q)
            qs = qs.filter(query)
        return qs.order_by("plate_number")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        counts = Vehicle.objects.aggregate(
            total_vehicles=Count("id"),
            cleared_vehicles=Count(
                "id",
                filter=Q(
                    household__hoa_status=Household.HoaStatus.GOOD_STANDING,
                    household__user__is_approved=True,
                    household__user__is_active=True,
                ),
            ),
            motorcycle_count=Count(
                "id", filter=Q(vehicle_type=Vehicle.VehicleType.MOTORCYCLE)
            ),
        )
        context.update(counts)
        context["selected_type"] = self.request.GET.get("type", "").strip().upper()
        context["search_query"] = self.request.GET.get("q", "").strip()
        context["vehicle_type_choices"] = Vehicle.VehicleType.choices
        return context
