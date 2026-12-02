from django import forms
from django.core.exceptions import ValidationError

from accounts.forms import BootstrapFormMixin
from .models import Announcement


class AnnouncementForm(BootstrapFormMixin, forms.ModelForm):
    title = forms.CharField(
        max_length=150,
        min_length=3,
        required=True,
        label="Announcement Headline",
        widget=forms.TextInput(
            attrs={
                "placeholder": "e.g. Scheduled Gatehouse Maintenance on Saturday 8:00 AM",
            }
        ),
    )
    content = forms.CharField(
        min_length=10,
        required=True,
        label="Advisory Details",
        widget=forms.Textarea(
            attrs={
                "rows": 5,
                "placeholder": "Provide clear instructions, dates, and security reminders for homeowners and guards...",
            }
        ),
    )

    class Meta:
        model = Announcement
        fields = ("title", "priority_level", "content")
        labels = {
            "priority_level": "Priority Level",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()
        css = self.fields["priority_level"].widget.attrs.get("class", "")
        if "form-select" not in css:
            self.fields["priority_level"].widget.attrs["class"] = f"{css} form-select".strip()

    def clean_title(self):
        title = " ".join(self.cleaned_data.get("title", "").strip().split())
        if len(title) < 3:
            raise ValidationError("Announcement headline must be at least 3 characters long.")
        return title

    def clean_content(self):
        content = (self.cleaned_data.get("content") or "").strip()
        if len(content) < 10:
            raise ValidationError("Announcement details must be at least 10 characters long.")
        return content

    def _post_clean(self):
        if self.errors:
            return
        super()._post_clean()
