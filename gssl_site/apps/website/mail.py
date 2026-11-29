"""
Email notifications for the two things a visitor can send.

Neither function raises. The message is already in the database by the time
one of these is called, so a mail failure is recorded on the row and logged,
and the visitor is still told their message arrived -- because it did.

Where the mail goes is editable in the console (Settings › Email), with one
rule: a value set in the environment wins. A server configured deliberately
is not overridden from a web form.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import timezone

from .models import Enquiry, Feedback

log = logging.getLogger(__name__)


def _mail_settings():
    # filter().first() rather than load(): sending mail must not write a row.
    from apps.content.models import MailSettings

    return MailSettings.objects.filter(pk=1).first()


def recipients() -> list[str]:
    """Who a message from the site goes to."""
    if settings.ENQUIRY_RECIPIENTS_FROM_ENV:
        return settings.ENQUIRY_RECIPIENTS
    row = _mail_settings()
    return (row.recipient_list if row else []) or settings.ENQUIRY_RECIPIENTS


def from_email() -> str:
    """Who it comes from."""
    if settings.FROM_EMAIL_FROM_ENV:
        return settings.DEFAULT_FROM_EMAIL
    row = _mail_settings()
    return (row.from_email if row else "") or settings.DEFAULT_FROM_EMAIL


def notify_enquiry(enquiry: Enquiry) -> bool:
    """
    Email a saved enquiry to ENQUIRY_RECIPIENTS. Never raises: the enquiry is
    already stored, so a mail failure is recorded on it and logged, and the
    visitor still sees that their message arrived.
    """
    if not settings.ENQUIRY_EMAIL_ENABLED:
        enquiry.email_error = "Email not configured (DJANGO_EMAIL_HOST is unset)."
        enquiry.save(update_fields=["email_error"])
        return False

    lines = [
        f"Name:     {enquiry.name}",
        f"Email:    {enquiry.email}",
        f"Phone:    {enquiry.phone or '-'}",
        f"I am a:   {enquiry.get_enquiry_type_display() or '-'}",
        f"Subject:  {enquiry.get_subject_display()}",
        f"Received: {timezone.localtime(enquiry.created_at):%d %b %Y, %H:%M %Z}",
        "",
        enquiry.message,
        "",
        "-- ",
        f"Sent from the contact form at {settings.SITE_URL}. Reply to this email to answer.",
    ]
    message = EmailMessage(
        subject=f"Website enquiry: {enquiry.get_subject_display()} — {enquiry.name}",
        body="\n".join(lines),
        from_email=from_email(),
        to=recipients(),
        reply_to=[enquiry.email],
    )
    try:
        message.send(fail_silently=False)
    except Exception as exc:  # noqa: BLE001 - any mail failure is recorded, not raised
        log.exception("Enquiry %s saved but not emailed", enquiry.pk)
        enquiry.email_error = f"{type(exc).__name__}: {exc}"[:1000]
        enquiry.save(update_fields=["email_error"])
        return False

    enquiry.emailed_at = timezone.now()
    enquiry.email_error = ""
    enquiry.save(update_fields=["emailed_at", "email_error"])
    return True


def notify_feedback(feedback: Feedback) -> bool:
    """
    Email a saved piece of feedback. Never raises, for the same reason.

    The attachment is **not** attached: it is kept out of the public directory
    on purpose, and putting it in an email would send it somewhere nobody here
    controls. The message says there is one and where to open it.
    """
    if not settings.ENQUIRY_EMAIL_ENABLED:
        feedback.email_error = "Email not configured (DJANGO_EMAIL_HOST is unset)."
        feedback.save(update_fields=["email_error"])
        return False

    lines = [
        f"Reference: {feedback.reference}",
        f"About:     {feedback.about}",
        f"From:      {feedback.name}"
        + (f" ({feedback.organisation})" if feedback.organisation else ""),
        f"They are:  {feedback.get_stakeholder_type_display()}",
        f"Phone:     {feedback.phone}",
        f"Email:     {feedback.email or '-'}",
        f"Received:  {timezone.localtime(feedback.created_at):%d %b %Y, %H:%M %Z}",
        "",
        feedback.message,
        "",
    ]
    if feedback.attachment:
        lines += [
            "A file was attached. It is kept off the public web; open it from the "
            "console under Messages › Feedback.",
            "",
        ]
    lines += [
        "-- ",
        f"Sent from the feedback form at {settings.SITE_URL}.",
    ]
    message = EmailMessage(
        subject=f"Feedback {feedback.reference}: {feedback.about}",
        body="\n".join(lines),
        from_email=from_email(),
        to=recipients(),
        reply_to=[feedback.email] if feedback.email else None,
    )
    try:
        message.send(fail_silently=False)
    except Exception as exc:  # noqa: BLE001 - any mail failure is recorded, not raised
        log.exception("Feedback %s saved but not emailed", feedback.pk)
        feedback.email_error = f"{type(exc).__name__}: {exc}"[:1000]
        feedback.save(update_fields=["email_error"])
        return False

    feedback.emailed_at = timezone.now()
    feedback.email_error = ""
    feedback.save(update_fields=["emailed_at", "email_error"])
    return True
