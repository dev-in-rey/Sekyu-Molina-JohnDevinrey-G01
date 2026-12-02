from django.conf import settings
from django.core.validators import MinLengthValidator
from django.db import models
from django.db.models import Q


class Announcement(models.Model):
    class PriorityLevel(models.TextChoices):
        LOW = "LOW", "Low"
        NORMAL = "NORMAL", "Normal"
        HIGH = "HIGH", "High"
        URGENT = "URGENT", "Urgent"

    admin_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="admin_user_id",
        related_name="announcements",
        help_text="HOA Administrator who authored this community advisory (SDD 4.4).",
    )
    title = models.CharField(
        max_length=150,
        validators=[MinLengthValidator(3)],
        help_text="Descriptive headline or title of the community advisory.",
    )
    content = models.TextField(
        validators=[MinLengthValidator(10)],
        help_text="Body text detailing the security notice, maintenance schedule, or advisory.",
    )
    priority_level = models.CharField(
        max_length=10,
        choices=PriorityLevel.choices,
        default=PriorityLevel.NORMAL,
        help_text="Severity indicator determining visual emphasis on the resident and guard portals.",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Timestamp recording when the announcement was broadcast.",
    )

    class Meta:
        db_table = "announcements"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["-created_at"],
                name="announcements_created_at_idx",
            ),
            models.Index(
                fields=["priority_level"],
                name="announcements_priority_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(priority_level__in=["LOW", "NORMAL", "HIGH", "URGENT"]),
                name="announcements_priority_valid_check",
                violation_error_message="Invalid announcement priority level.",
            ),
            models.CheckConstraint(
                condition=~Q(title=""),
                name="announcements_title_nonempty_check",
                violation_error_message="Announcement title cannot be blank.",
            ),
            models.CheckConstraint(
                condition=~Q(content=""),
                name="announcements_content_nonempty_check",
                violation_error_message="Announcement content cannot be blank.",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.title:
            self.title = " ".join(self.title.strip().split())
        if self.content:
            self.content = self.content.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"[{self.priority_level}] {self.title}"
