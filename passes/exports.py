import csv
import io
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.views import View
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from accounts.models import CustomUser
from dashboard.views import RoleRequiredMixin
from .models import VisitorPass
from .views import filter_gate_logs


def _csv_safe(value):
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


class GateAccessLogCsvExportView(RoleRequiredMixin, View):
    """
    HOA Administrator CSV audit export of filtered gate access logs (SDD F-09).
    Neutralizes spreadsheet formula prefixes to prevent CSV injection.
    """

    required_role = CustomUser.Role.ADMIN

    def get(self, request, *args, **kwargs):
        logs = filter_gate_logs(request)
        timestamp_slug = timezone.localtime(timezone.now()).strftime("%Y%m%d-%H%M")
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="sekyu-gate-audit-{timestamp_slug}.csv"'
        )

        writer = csv.writer(response)
        writer.writerow(
            [
                "Log ID",
                "Visitor Name",
                "Visitor Type",
                "Destination Household",
                "Homeowner",
                "Pass PIN",
                "Guard Officer",
                "Verification Status",
                "Entry Timestamp (Asia/Manila)",
                "Exit Timestamp (Asia/Manila)",
                "Sync Status",
                "Remarks",
            ]
        )

        for log in logs:
            entry_local = timezone.localtime(log.entry_timestamp).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            exit_local = (
                timezone.localtime(log.exit_timestamp).strftime("%Y-%m-%d %H:%M:%S")
                if log.exit_timestamp
                else ""
            )
            writer.writerow(
                [
                    log.id,
                    _csv_safe(log.visitor_name),
                    _csv_safe(log.get_visitor_type_display()),
                    _csv_safe(log.household.unit_label),
                    _csv_safe(log.household.user.username),
                    _csv_safe(log.visitor_pass.access_pin if log.visitor_pass else "Walk-in"),
                    _csv_safe(log.guard_user.full_name),
                    _csv_safe(log.get_verification_status_display()),
                    entry_local,
                    exit_local,
                    _csv_safe(log.get_sync_status_display()),
                    _csv_safe(log.remarks or ""),
                ]
            )
        return response


class GateAccessLogPdfExportView(RoleRequiredMixin, View):
    """
    HOA Administrator PDF audit summary export of filtered gate access logs (SDD F-09).
    """

    required_role = CustomUser.Role.ADMIN

    def get(self, request, *args, **kwargs):
        logs = list(filter_gate_logs(request))
        generated_at = timezone.localtime(timezone.now())
        timestamp_slug = generated_at.strftime("%Y%m%d-%H%M")

        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=landscape(letter),
            leftMargin=28,
            rightMargin=28,
            topMargin=28,
            bottomMargin=28,
            title="Sekyu HOA Gate Access Audit Report",
        )
        styles = getSampleStyleSheet()
        elements = [
            Paragraph(
                "<b>Sekyu — Subdivision Gate Access Security Audit Report</b>",
                styles["Title"],
            ),
            Paragraph(
                f"Generated: {generated_at.strftime('%B %d, %Y %I:%M %p')} (Asia/Manila) "
                f"| Exported By: {request.user.full_name} (@{request.user.username}) "
                f"| Records: {len(logs)} | RA 10173 Compliance",
                styles["Normal"],
            ),
            Spacer(1, 12),
        ]

        table_data = [
            [
                "ID",
                "Visitor",
                "Type",
                "Destination Unit",
                "PIN",
                "Guard",
                "Verdict",
                "Entry",
                "Exit",
            ]
        ]
        for log in logs:
            entry_str = timezone.localtime(log.entry_timestamp).strftime("%Y-%m-%d %H:%M")
            exit_str = (
                timezone.localtime(log.exit_timestamp).strftime("%Y-%m-%d %H:%M")
                if log.exit_timestamp
                else "—"
            )
            table_data.append(
                [
                    str(log.id),
                    log.visitor_name[:28],
                    log.get_visitor_type_display()[:16],
                    log.household.unit_label[:28],
                    log.visitor_pass.access_pin if log.visitor_pass else "Walk-in",
                    log.guard_user.username[:16],
                    log.verification_status,
                    entry_str,
                    exit_str,
                ]
            )

        if len(table_data) == 1:
            table_data.append(["—", "No gate access logs match the active filter.", "", "", "", "", "", "", ""])

        table = Table(table_data, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(table)
        doc.build(elements)

        response = HttpResponse(buf.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = (
            f'attachment; filename="sekyu-gate-audit-{timestamp_slug}.pdf"'
        )
        return response


class RunPiiRedactionView(RoleRequiredMixin, View):
    """
    HOA Administrator POST-only action to trigger BR-20 24-hour visitor PII redaction.
    """

    required_role = CustomUser.Role.ADMIN

    def post(self, request, *args, **kwargs):
        redacted_passes, redacted_logs = VisitorPass.redact_expired_pii()
        if redacted_passes:
            messages.success(
                request,
                f"RA 10173 PII Redaction (BR-20) complete: masked {redacted_passes} expired visitor pass(es) and {redacted_logs} linked gate access log(s).",
            )
        else:
            messages.info(
                request,
                "RA 10173 PII Redaction (BR-20): no visitor passes expired more than 24 hours ago required masking.",
            )
        return redirect("gate_log_list")
