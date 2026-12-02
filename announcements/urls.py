from django.urls import path
from .views import (
    AnnouncementCreateView,
    AnnouncementDeleteView,
    AnnouncementFeedView,
    AnnouncementUpdateView,
)

urlpatterns = [
    path("", AnnouncementFeedView.as_view(), name="announcement_list"),
    path("create/", AnnouncementCreateView.as_view(), name="announcement_create"),
    path("<int:pk>/edit/", AnnouncementUpdateView.as_view(), name="announcement_edit"),
    path("<int:pk>/delete/", AnnouncementDeleteView.as_view(), name="announcement_delete"),
]
