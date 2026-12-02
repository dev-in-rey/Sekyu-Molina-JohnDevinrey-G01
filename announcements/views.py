from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from accounts.models import CustomUser
from dashboard.views import RoleRequiredMixin
from .forms import AnnouncementForm
from .models import Announcement


class AnnouncementFeedView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = Announcement
    template_name = "announcements/announcement_list.html"
    context_object_name = "announcements"

    def test_func(self):
        return bool(self.request.user.is_authenticated and self.request.user.is_active)

    def get_queryset(self):
        qs = Announcement.objects.select_related("admin_user")
        priority = self.request.GET.get("priority", "").strip().upper()
        valid_priorities = {choice[0] for choice in Announcement.PriorityLevel.choices}
        if priority in valid_priorities:
            qs = qs.filter(priority_level=priority)

        search_q = self.request.GET.get("q", "").strip()
        if search_q:
            qs = qs.filter(Q(title__icontains=search_q) | Q(content__icontains=search_q))
        return qs.order_by("-created_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        counts = Announcement.objects.aggregate(
            total_announcements=Count("id"),
            urgent_count=Count(
                "id", filter=Q(priority_level=Announcement.PriorityLevel.URGENT)
            ),
            high_count=Count(
                "id", filter=Q(priority_level=Announcement.PriorityLevel.HIGH)
            ),
        )
        context.update(counts)
        context["selected_priority"] = self.request.GET.get("priority", "ALL").strip().upper()
        context["search_query"] = self.request.GET.get("q", "").strip()
        context["priority_choices"] = Announcement.PriorityLevel.choices
        return context


class AnnouncementCreateView(RoleRequiredMixin, SuccessMessageMixin, CreateView):
    model = Announcement
    form_class = AnnouncementForm
    template_name = "announcements/announcement_form.html"
    success_url = reverse_lazy("announcement_list")
    success_message = "Community announcement published successfully!"
    required_role = CustomUser.Role.ADMIN

    def form_valid(self, form):
        form.instance.admin_user = self.request.user
        with transaction.atomic():
            return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(
            self.request,
            "Unable to publish announcement. Please fix the highlighted errors.",
        )
        return super().form_invalid(form)


class AnnouncementUpdateView(RoleRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Announcement
    form_class = AnnouncementForm
    template_name = "announcements/announcement_form.html"
    success_url = reverse_lazy("announcement_list")
    success_message = "Community announcement updated successfully!"
    required_role = CustomUser.Role.ADMIN

    def get_object(self, queryset=None):
        return get_object_or_404(Announcement, pk=self.kwargs["pk"])

    def form_valid(self, form):
        with transaction.atomic():
            return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(
            self.request,
            "Unable to save announcement changes. Please fix the highlighted errors.",
        )
        return super().form_invalid(form)


class AnnouncementDeleteView(RoleRequiredMixin, DeleteView):
    model = Announcement
    template_name = "announcements/announcement_confirm_delete.html"
    context_object_name = "announcement"
    success_url = reverse_lazy("announcement_list")
    required_role = CustomUser.Role.ADMIN

    def get_object(self, queryset=None):
        return get_object_or_404(Announcement, pk=self.kwargs["pk"])

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        title = self.object.title
        with transaction.atomic():
            self.object.delete()
        messages.success(request, f"Announcement '{title}' has been deleted.")
        return redirect(self.success_url)
