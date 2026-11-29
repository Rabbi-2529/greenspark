"""
The two forms a visitor can send, validated on the server.

The rules match static/js/components/forms.js, so a visitor whose browser
already passed the client-side checks is never rejected here; the server
checks are the ones that count.
"""

import re

from django import forms
from django.core.exceptions import ValidationError

from .models import Enquiry, Feedback

PHONE = re.compile(r"^\+?[\d\s\-()]{7,20}$")


class EnquiryForm(forms.ModelForm):
    # Honeypot: hidden from people, filled in by bots. Never stored.
    website = forms.CharField(required=False)

    class Meta:
        model = Enquiry
        fields = ["name", "email", "phone", "enquiry_type", "subject", "message"]
        error_messages = {
            "name": {"required": "This field is required."},
            "email": {
                "required": "This field is required.",
                "invalid": "Enter a valid email address, for example name@example.com.",
            },
            "subject": {"required": "This field is required."},
            "message": {"required": "This field is required."},
        }

    def clean_name(self):
        # Names go into the email subject line; keep them to one line.
        return " ".join(self.cleaned_data["name"].split())

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        if phone and not PHONE.match(phone):
            raise ValidationError("Enter a valid phone number, including the country code.")
        return phone

    def clean_message(self):
        message = self.cleaned_data["message"].strip()
        if len(message) < 10:
            raise ValidationError("Please write at least 10 characters.")
        return message

    def is_bot(self) -> bool:
        return bool(self.data.get("website", "").strip())


class FeedbackForm(forms.ModelForm):
    """
    The feedback and grievance form.

    Same shape as the enquiry form -- a honeypot, server-side rules that match
    static/js/components/forms.js -- with two differences that come from what
    this form is for. Consent has to be ticked, because the sender is agreeing
    to their words being kept and summarised in a feedback report. And the
    "which event" answer is a choice between the published events and
    "general", rather than a free-text box, so a comment can be filed against
    the consultation it belongs to.
    """

    GENERAL = "general"

    # Honeypot: hidden from people, filled in by bots. Never stored.
    website = forms.CharField(required=False)
    event = forms.CharField(
        required=True,
        error_messages={"required": "Choose an event or project."},
    )
    consent = forms.BooleanField(
        required=True,
        error_messages={"required": "Please agree to this so we can reply."},
    )

    class Meta:
        model = Feedback
        fields = [
            "event", "stakeholder_type", "name", "organisation", "email",
            "phone", "message", "attachment", "consent",
        ]
        error_messages = {
            "stakeholder_type": {"required": "This field is required."},
            "name": {"required": "This field is required."},
            "phone": {"required": "This field is required."},
            "message": {"required": "This field is required."},
            "email": {
                "invalid": "Enter a valid email address, for example name@example.com.",
            },
        }

    def clean_event(self):
        """"general" is a real answer, and it means no event."""
        from apps.content.models import Event

        value = (self.cleaned_data.get("event") or "").strip()
        if value == self.GENERAL:
            return None
        event = Event.objects.published().filter(pk=value).first() if value.isdigit() else None
        if event is None:
            raise ValidationError("Choose an event or project.")
        return event

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        if phone and not PHONE.match(phone):
            raise ValidationError("Enter a valid phone number, including the country code.")
        return phone

    def clean_message(self):
        message = self.cleaned_data["message"].strip()
        if len(message) < 10:
            raise ValidationError("Please write at least 10 characters.")
        return message

    def is_bot(self) -> bool:
        return bool(self.data.get("website", "").strip())
