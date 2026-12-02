from django.contrib import admin
from .models import Announcement


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "priority_level", "admin_user", "created_at"]
    list_filter = ["priority_level", "created_at"]
    search_fields = ["title", "content", "admin_user__username"]
    ordering = ["-created_at"]
