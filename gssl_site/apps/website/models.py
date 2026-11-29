"""
Website models.

The site's content is still static (see pages.py and content.py). The one
thing that must be stored is what visitors send us: every enquiry and every
piece of feedback is saved here first, then emailed, so a message is never
lost because mail failed or is not configured yet. Both are read and marked
handled in the console.
"""

from django.db import models

from .storage import private_storage

ENQUIRY_TYPES = [
    ("community", "Community / household"),
    ("government", "Government or NGO"),
    ("partner", "Partner"),
    ("finance", "Buyer or investor"),
    ("other", "Other"),
]

ENQUIRY_SUBJECTS = [
    ("general", "General enquiry"),
    ("partnership", "Partnership"),
    ("carbon", "Carbon credits and climate finance"),
    ("rooftop", "Rooftop solar owners"),
    ("community", "Bringing the Green ICS to my community"),
    ("press", "Media and press"),
    ("careers", "Careers"),
]


class Enquiry(models.Model):
    created_at = models.DateTimeField("received", auto_now_add=True, db_index=True)

    name = models.CharField(max_length=200)
    email = models.EmailField()
    phone = models.CharField("phone or WhatsApp", max_length=40, blank=True)
    enquiry_type = models.CharField("I am a", max_length=20, choices=ENQUIRY_TYPES, blank=True)
    subject = models.CharField(max_length=20, choices=ENQUIRY_SUBJECTS)
    message = models.TextField(max_length=2000)

    # Delivery: set when the notification email went out, or why it did not.
    emailed_at = models.DateTimeField(null=True, blank=True)
    email_error = models.TextField(blank=True)

    # Follow-up, for whoever answers enquiries.
    handled = models.BooleanField(default=False, db_index=True)
    notes = models.TextField("internal notes", blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "enquiries"

    def __str__(self) -> str:
        return f"{self.name} — {self.get_subject_display()}"


STAKEHOLDER_TYPES = [
    ("household", "Household"),
    ("local-government", "Local government"),
    ("ngo", "NGO"),
    ("partner", "Partner or distributor"),
    ("other", "Other"),
]


def validate_attachment(uploaded) -> None:
    """What a visitor may attach to a grievance, by name and by size."""
    from django.conf import settings
    from django.core.exceptions import ValidationError

    name = getattr(uploaded, "name", "") or ""
    suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if suffix not in settings.ATTACHMENT_EXTENSIONS:
        allowed = ", ".join(settings.ATTACHMENT_EXTENSIONS).upper()
        raise ValidationError(f"Attach a {allowed} file.")
    size = getattr(uploaded, "size", 0) or 0
    if size > settings.ATTACHMENT_MAX_BYTES:
        limit = settings.ATTACHMENT_MAX_BYTES / 1024 / 1024
        raise ValidationError(f"That file is larger than {limit:.0f} MB.")


class Feedback(models.Model):
    """
    One comment, question or grievance about a project or a consultation.

    Gold Standard requires a project to keep a channel open for comment and to
    answer what comes in. That makes this a compliance record rather than a
    contact form: it is kept, it is given a reference the sender can quote,
    and the reply is kept with it.

    The page it is sent from is offline -- Green Spark asked for no feedback
    page, and the design build's form was never wired to anything -- so this
    model waits for the switch in the console. See CMS-PLAN.md §6 Phase 8.
    """

    NEW = "new"
    ACKNOWLEDGED = "acknowledged"
    ANSWERED = "answered"
    CLOSED = "closed"
    STATUSES = [
        (NEW, "New"),
        (ACKNOWLEDGED, "Acknowledged"),
        (ANSWERED, "Answered"),
        (CLOSED, "Closed"),
    ]

    created_at = models.DateTimeField("received", auto_now_add=True, db_index=True)
    reference = models.CharField(
        max_length=20, unique=True, blank=True,
        help_text="Quoted back to the sender. Worked out when it is saved.",
    )

    event = models.ForeignKey(
        "content.Event", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="feedback",
        help_text="Empty for general feedback that is not about one event.",
    )
    stakeholder_type = models.CharField(
        "giving feedback as", max_length=20, choices=STAKEHOLDER_TYPES,
    )

    name = models.CharField(max_length=200)
    organisation = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField("phone or WhatsApp", max_length=40)
    message = models.TextField(max_length=2000)
    attachment = models.FileField(
        upload_to="feedback/%Y/%m", blank=True,
        storage=private_storage, validators=[validate_attachment],
        help_text="Kept out of the public directory: a grievance may carry a "
                  "photograph of somebody. Staff open it from here.",
    )
    consent = models.BooleanField(
        default=False,
        help_text="The sender agreed that Green Spark may store this and reply.",
    )

    # Delivery, the same way an enquiry records it.
    emailed_at = models.DateTimeField(null=True, blank=True)
    email_error = models.TextField(blank=True)

    # Handling.
    status = models.CharField(max_length=20, choices=STATUSES, default=NEW, db_index=True)
    reply = models.TextField(
        blank=True, help_text="What Green Spark answered. Kept with the feedback "
                              "because the feedback report has to show both.",
    )
    notes = models.TextField("internal notes", blank=True)
    handled = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "feedback"
        verbose_name_plural = "feedback"

    def __str__(self) -> str:
        return f"{self.reference or 'GS-FB-?'} — {self.name}"

    def save(self, *args, **kwargs):
        """
        The reference is derived from the row's own id, so two people sending
        feedback at the same moment cannot be given the same one.
        """
        super().save(*args, **kwargs)
        if not self.reference:
            self.reference = f"GS-FB-{self.pk:04d}"
            super().save(update_fields=["reference"])

    @property
    def about(self) -> str:
        return str(self.event) if self.event else "General feedback or grievance"
