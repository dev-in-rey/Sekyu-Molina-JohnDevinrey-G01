import io
import qrcode
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.views import View

from accounts.models import CustomUser
from dashboard.views import RoleRequiredMixin
from .models import VisitorPass


def build_qr_png_bytes(payload):
    """
    Generate a high-contrast PNG QR code in memory for a visitor pass qr_token (SDD F-04 / BR-11).
    """
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class VisitorPassQrImageView(RoleRequiredMixin, View):
    """
    Serves the visitor pass QR code as a private PNG image (no |safe SVG in templates).
    Enforces strict owner-only access (HTTP 403 for other residents or non-residents).
    """

    required_role = CustomUser.Role.RESIDENT

    def get(self, request, pk, *args, **kwargs):
        visitor_pass = get_object_or_404(
            VisitorPass.objects.select_related("household"),
            pk=pk,
        )
        if visitor_pass.household.user_id != request.user.id:
            raise PermissionDenied("You can only access QR codes for your own visitor passes.")

        png_bytes = build_qr_png_bytes(visitor_pass.qr_token)
        response = HttpResponse(png_bytes, content_type="image/png")
        disposition = "attachment" if request.GET.get("download") == "1" else "inline"
        response["Content-Disposition"] = (
            f'{disposition}; filename="sekyu-pass-{visitor_pass.pk}.png"'
        )
        response["Cache-Control"] = "private, no-store"
        return response
