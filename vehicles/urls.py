from django.urls import path
from .views import (
    VehicleCreateView,
    VehicleDeleteView,
    VehicleDirectoryView,
    VehicleListView,
    VehicleUpdateView,
)

urlpatterns = [
    path("", VehicleListView.as_view(), name="vehicle_list"),
    path("create/", VehicleCreateView.as_view(), name="vehicle_create"),
    path("<int:pk>/edit/", VehicleUpdateView.as_view(), name="vehicle_edit"),
    path("<int:pk>/delete/", VehicleDeleteView.as_view(), name="vehicle_delete"),
    path("directory/", VehicleDirectoryView.as_view(), name="vehicle_directory"),
]
