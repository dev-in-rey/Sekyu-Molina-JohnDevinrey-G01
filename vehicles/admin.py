from django.contrib import admin
from .models import Vehicle


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "plate_number",
        "vehicle_type",
        "make_model",
        "color",
        "household",
        "created_at",
    ]
    list_filter = ["vehicle_type", "color"]
    search_fields = [
        "plate_number",
        "make_model",
        "color",
        "household__street_name",
        "household__user__username",
    ]
    ordering = ["plate_number"]
