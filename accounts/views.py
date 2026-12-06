from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, UpdateView, TemplateView

from .forms import (
    CustomerUserCreationForm,
    CustomAuthenticationForm,
    ProfileUpdateForm,
)
from .models import CustomUser


class CustomLoginView(LoginView):
    form_class = CustomAuthenticationForm
    template_name = "registration/login.html"

    def form_invalid(self, form):
        messages.error(
            self.request,
            "Sign-in failed. Please check your username/email and password.",
        )
        return super().form_invalid(form)


class CustomLogoutView(LogoutView):
    next_page = reverse_lazy("login")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            messages.info(request, "You have been safely signed out of Sekyu.")
        return super().dispatch(request, *args, **kwargs)


class SignUpView(SuccessMessageMixin, CreateView):
    form_class = CustomerUserCreationForm
    template_name = "registration/signup.html"
    success_url = reverse_lazy("login")
    success_message = (
        "Account created successfully! Please log in. Your resident profile is pending HOA approval."
    )

    def form_invalid(self, form):
        messages.error(
            self.request,
            "Registration could not be completed. Please correct the highlighted errors below.",
        )
        return super().form_invalid(form)


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/profile.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        pk = kwargs.get("pk")
        if pk is not None and pk != request.user.pk:
            raise PermissionDenied("You cannot view another user's profile.")
        return super().dispatch(request, *args, **kwargs)


class ProfileUpdateView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = CustomUser
    form_class = ProfileUpdateForm
    template_name = "accounts/profile_edit.html"
    success_url = reverse_lazy("profile")
    success_message = "Your profile has been updated successfully!"

    def get_object(self, queryset=None):
        pk = self.kwargs.get("pk")
        if pk is not None and pk != self.request.user.pk:
            raise PermissionDenied("You cannot edit another user's profile.")
        return self.request.user

    def form_invalid(self, form):
        messages.error(
            self.request,
            "Unable to update profile. Please review and correct the highlighted errors.",
        )
        return super().form_invalid(form)


class CompleteTutorialView(LoginRequiredMixin, View):
    """
    POST-only CSRF-protected endpoint marking the authenticated user's
    first-time dashboard navigation tutorial as completed or skipped.
    """

    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        if not request.user.has_completed_tutorial:
            request.user.has_completed_tutorial = True
            request.user.save(update_fields=["has_completed_tutorial"])
        return JsonResponse({"status": "ok", "has_completed_tutorial": True})
