from django.urls import path
from .views import (
    GateAccessLogListView,
    GuardPassValidateView,
    RecordGateExitView,
    VisitorPassCreateView,
    VisitorPassDeleteView,
    VisitorPassDetailView,
    VisitorPassListView,
    VisitorPassRevokeView,
    VisitorPassUpdateView,
)

urlpatterns = [
    path("", VisitorPassListView.as_view(), name="pass_list"),
    path("create/", VisitorPassCreateView.as_view(), name="pass_create"),
    path("<int:pk>/", VisitorPassDetailView.as_view(), name="pass_detail"),
    path("<int:pk>/edit/", VisitorPassUpdateView.as_view(), name="pass_edit"),
    path("<int:pk>/revoke/", VisitorPassRevokeView.as_view(), name="pass_revoke"),
    path("<int:pk>/delete/", VisitorPassDeleteView.as_view(), name="pass_delete"),
    path("validate/", GuardPassValidateView.as_view(), name="guard_pass_validate"),
    path("logs/", GateAccessLogListView.as_view(), name="gate_log_list"),
    path("logs/<int:pk>/exit/", RecordGateExitView.as_view(), name="record_gate_exit"),
]

try:
    from .qr import VisitorPassQrImageView

    urlpatterns.append(
        path("<int:pk>/qr/", VisitorPassQrImageView.as_view(), name="pass_qr_image")
    )
except ImportError:  # pragma: no cover
    pass

try:
    from .walkin import GuardWalkInLogView

    urlpatterns.append(
        path("walk-in/", GuardWalkInLogView.as_view(), name="guard_walkin_log")
    )
except ImportError:  # pragma: no cover
    pass

try:
    from .exports import (
        GateAccessLogCsvExportView,
        GateAccessLogPdfExportView,
        RunPiiRedactionView,
    )

    urlpatterns.extend(
        [
            path(
                "logs/export/csv/",
                GateAccessLogCsvExportView.as_view(),
                name="gate_log_export_csv",
            ),
            path(
                "logs/export/pdf/",
                GateAccessLogPdfExportView.as_view(),
                name="gate_log_export_pdf",
            ),
            path(
                "logs/redact-pii/",
                RunPiiRedactionView.as_view(),
                name="gate_log_redact_pii",
            ),
        ]
    )
except ImportError:  # pragma: no cover
    pass
