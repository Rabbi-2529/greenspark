"""
Tests for the feedback and grievance channel.

The page is offline — Green Spark asked for no feedback page, and the design
build's form was never wired to anything: it had ``action="#"``, an attribute
that faked success and an invented reference number in the thank-you message.
These tests hold it shut, and prove what it does when it is switched on.

Two things here are not ordinary form-handling and are worth the length:

* **An attachment is not public.** A grievance may carry a photograph of
  somebody. The file is written outside MEDIA_ROOT, where nginx has no
  location for it, and handed over by a console view to a signed-in member of
  staff, which is recorded.
* **What came in is never rewritten.** There is no form anywhere in the
  console that can change a sender's words — the reply, the status and the
  note are a separate form over separate fields.
"""

import io
import shutil
import tempfile
from datetime import date

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.console import roles
from apps.content.models import Event, MailSettings, Page
from apps.content.models.pages import LIVE, OFFLINE

from .mail import from_email, recipients
from .models import Feedback

User = get_user_model()


def open_the_page():
    """
    Make sure the page is on and the throttle is not holding a grudge.

    It ships live now. This stays because the status is read per request and
    any test may take it offline, and because of the cache below.
    """
    Page.objects.filter(name="feedback").update(status=LIVE)
    # The throttle counts posts per visitor and every test here is the same
    # visitor, so one test's submissions must not be held against the next.
    cache.clear()


def a_submission(**kwargs):
    values = {
        "event": "general",
        "stakeholder_type": "household",
        "name": "  Ayesha   Rahman ",
        "organisation": "",
        "email": "ayesha@example.test",
        "phone": "+880 1711 000000",
        "message": "The stove smokes less but the chimney needs cleaning often.",
        "consent": "on",
    }
    values.update(kwargs)
    return {k: v for k, v in values.items() if v is not None}


class OpenTests(TestCase):
    """
    The page is on the site, and the switch that put it there still works.

    It used to be OFFLINE, and this class used to hold it shut. The reason it
    was shut stopped being true: the design build's form posted to "#" and
    thanked the visitor without sending anything, so a page that looked like
    a grievance channel and swallowed grievances was worse than none, and
    every "give feedback" button pointed at the contact form instead. Phase 8
    built the real one, and Green Spark asked for it to be switched on.
    """

    def setUp(self):
        # The throttle counts posts per visitor and every test here is the
        # same visitor, so one test's submissions must not be held against
        # the next.
        cache.clear()

    def test_the_page_answers(self):
        self.assertEqual(self.client.get(reverse("website:feedback")).status_code, 200)

    def test_posting_to_it_records_the_feedback(self):
        response = self.client.post(reverse("website:feedback"), a_submission())
        self.assertIn(response.status_code, (200, 302))
        self.assertEqual(Feedback.objects.count(), 1)

    def test_taking_it_offline_in_the_console_still_shuts_it(self):
        """The status is read per request, so this is one click, not a deploy."""
        Page.objects.filter(name="feedback").update(status=OFFLINE)
        self.assertEqual(self.client.get(reverse("website:feedback")).status_code, 404)
        response = self.client.post(reverse("website:feedback"), a_submission())
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Feedback.objects.count(), 0)

    def test_it_is_still_out_of_the_navigation(self):
        """
        GSSL asked for "Give feedback" to come out of the header, the mobile
        menu and the events hero, keeping events and consultation rounds.
        Switching the page on did not undo that: it is reached from an
        event's own page.
        """
        for url in (reverse("website:home"), reverse("website:events")):
            with self.subTest(url=url):
                body = self.client.get(url).content.decode()
                header = body[body.index("<header"):body.index("</header>")]
                self.assertNotIn('href="/feedback/"', header)


class FormTests(TestCase):
    def setUp(self):
        open_the_page()
        self.url = reverse("website:feedback")

    def test_the_page_renders_with_a_real_form(self):
        body = self.client.get(self.url).content.decode()
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertIn("csrfmiddlewaretoken", body)
        self.assertIn('action="/feedback/"', body)
        # The design build's fake success and invented reference are gone.
        self.assertNotIn("data-demo", body)
        self.assertNotIn("GS-FB-1042", body)

    def test_a_good_submission_is_stored_and_acknowledged(self):
        response = self.client.post(self.url, a_submission())
        self.assertEqual(response.status_code, 302)
        self.assertIn("sent=1", response["Location"])

        feedback = Feedback.objects.get()
        self.assertEqual(feedback.name, "Ayesha Rahman")       # tidied
        self.assertEqual(feedback.reference, f"GS-FB-{feedback.pk:04d}")
        self.assertIsNone(feedback.event)
        self.assertTrue(feedback.consent)
        self.assertEqual(feedback.status, Feedback.NEW)

        shown = self.client.get(response["Location"]).content.decode()
        self.assertIn(feedback.reference, shown)
        self.assertIn('data-state="success"', shown)

    def test_the_reference_is_shown_once_and_not_left_in_the_url(self):
        response = self.client.post(self.url, a_submission())
        self.assertNotIn("GS-FB", response["Location"])
        first = self.client.get(response["Location"]).content.decode()
        second = self.client.get(response["Location"]).content.decode()
        self.assertIn("GS-FB-0001", first)
        self.assertNotIn("GS-FB-0001", second)

    def test_feedback_can_be_filed_against_a_published_event(self):
        event = Event.objects.filter(published=True).first()
        self.client.post(self.url, a_submission(event=str(event.pk)))
        self.assertEqual(Feedback.objects.get().event, event)

    def test_an_event_that_is_not_published_is_not_a_choice(self):
        event = Event.objects.filter(published=True).first()
        Event.objects.update(published=False)
        response = self.client.post(self.url, a_submission(event=str(event.pk)))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Feedback.objects.count(), 0)

    def test_consent_is_required(self):
        response = self.client.post(self.url, a_submission(consent=None))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Feedback.objects.count(), 0)
        self.assertIn("Please agree to this", response.content.decode())

    def test_a_short_message_is_refused_and_the_rest_comes_back(self):
        response = self.client.post(self.url, a_submission(message="No."))
        body = response.content.decode()
        self.assertEqual(response.status_code, 400)
        self.assertIn("Please write at least 10 characters.", body)
        self.assertIn("ayesha@example.test", body)        # not retyped
        self.assertIn('value="+880 1711 000000"', body)

    def test_a_bot_is_told_it_worked_and_nothing_is_stored(self):
        response = self.client.post(self.url, a_submission(website="http://spam"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Feedback.objects.count(), 0)

    def test_too_many_in_a_row_are_throttled(self):
        for _ in range(settings.ENQUIRY_THROTTLE_COUNT):
            self.client.post(self.url, a_submission())
        response = self.client.post(self.url, a_submission())
        self.assertEqual(response.status_code, 429)
        cache.clear()


class AttachmentTests(TestCase):
    def setUp(self):
        open_the_page()
        self.url = reverse("website:feedback")
        self.private = tempfile.mkdtemp(prefix="gssl-private-")
        self.addCleanup(shutil.rmtree, self.private, True)

    def a_pdf(self, name="complaint.pdf"):
        return SimpleUploadedFile(name, b"%PDF-1.4 a complaint", content_type="application/pdf")

    def test_an_attachment_is_stored_outside_the_public_directory(self):
        with override_settings(PRIVATE_ROOT=self.private):
            self.client.post(self.url, a_submission(attachment=self.a_pdf()))
            feedback = Feedback.objects.get()
            path = feedback.attachment.path
        self.assertTrue(path.startswith(self.private))
        self.assertNotIn(str(settings.MEDIA_ROOT), path)

    def test_an_attachment_has_no_public_address_at_all(self):
        with override_settings(PRIVATE_ROOT=self.private):
            self.client.post(self.url, a_submission(attachment=self.a_pdf()))
            feedback = Feedback.objects.get()
            with self.assertRaises(ValueError):
                feedback.attachment.url

    def test_a_file_that_is_not_allowed_is_refused(self):
        bad = SimpleUploadedFile("script.exe", b"MZ", content_type="application/x-msdownload")
        with override_settings(PRIVATE_ROOT=self.private):
            response = self.client.post(self.url, a_submission(attachment=bad))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Feedback.objects.count(), 0)

    def test_only_signed_in_staff_can_open_one_and_it_is_recorded(self):
        from apps.console.models import AuditEntry

        with override_settings(PRIVATE_ROOT=self.private):
            self.client.post(self.url, a_submission(attachment=self.a_pdf()))
            feedback = Feedback.objects.get()
            url = reverse("console:file", args=["feedback", feedback.pk, "attachment"])

            # A visitor is sent to the sign-in page, not the file.
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn("sign-in", response["Location"])

            staff = User.objects.create_user(
                username="reader", password="Pw-console-7781", is_staff=True,
            )
            staff.groups.add(__import__(
                "django.contrib.auth.models", fromlist=["Group"]
            ).Group.objects.get_or_create(name=roles.EDITOR_GROUP)[0])
            self.client.force_login(staff)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn("attachment;", response["Content-Disposition"])
            self.assertEqual(b"".join(response.streaming_content), b"%PDF-1.4 a complaint")

        self.assertTrue(
            AuditEntry.objects.filter(action="download", module="feedback").exists()
        )


class ConsoleTests(TestCase):
    """What Green Spark can and cannot do with what came in."""

    def setUp(self):
        open_the_page()
        self.client.post(reverse("website:feedback"), a_submission())
        self.feedback = Feedback.objects.get()
        staff = User.objects.create_user(
            username="answerer", password="Pw-console-7781", is_staff=True,
        )
        from django.contrib.auth.models import Group

        staff.groups.add(Group.objects.get_or_create(name=roles.EDITOR_GROUP)[0])
        self.client.force_login(staff)

    def test_the_senders_words_cannot_be_edited_anywhere(self):
        """
        There is no form over them. Asking for the edit address gives the
        record read-only, which is what Phase 9 did for every module whose
        edit rank is above its view rank -- a refusal read as a fault.
        """
        from apps.console.registry import registry

        module = registry.get("feedback")
        response = self.client.get(
            reverse("console:edit", args=["feedback", self.feedback.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], module.view_url(self.feedback.pk))

        detail = self.client.get(module.view_url(self.feedback.pk))
        self.assertEqual(detail.status_code, 200)
        body = detail.content.decode()
        # The only form on that screen is the one for what Green Spark write.
        self.assertIn("What we did about it", body)
        self.assertNotIn('name="message"', body)

    def test_the_reply_and_the_note_are_written_on_the_detail_screen(self):
        detail = self.client.get(
            reverse("console:detail", args=["feedback", self.feedback.pk])
        ).content.decode()
        self.assertIn("What we did about it", detail)
        self.assertIn("The stove smokes less", detail)

        response = self.client.post(
            reverse("console:note", args=["feedback", self.feedback.pk]),
            {"status": Feedback.ANSWERED, "reply": "We will send someone to clean it.",
             "notes": "Phoned 2 December."},
        )
        self.assertEqual(response.status_code, 302)
        after = Feedback.objects.get(pk=self.feedback.pk)
        self.assertEqual(after.status, Feedback.ANSWERED)
        self.assertEqual(after.reply, "We will send someone to clean it.")
        # And the message is exactly as it arrived.
        self.assertEqual(after.message, self.feedback.message)

    def test_writing_the_reply_is_logged(self):
        from apps.console.models import AuditEntry

        self.client.post(
            reverse("console:note", args=["feedback", self.feedback.pk]),
            {"status": Feedback.NEW, "reply": "Noted.", "notes": ""},
        )
        entry = AuditEntry.objects.filter(module="feedback", action="update").first()
        self.assertIsNotNone(entry)
        self.assertIn("reply", entry.changes)

    def test_the_list_exports_what_is_on_screen(self):
        response = self.client.get(reverse("console:export", args=["feedback"]))
        self.assertEqual(response.status_code, 200)
        body = response.content.decode("utf-8-sig")
        self.assertIn("Reference", body)
        self.assertIn(self.feedback.reference, body)
        self.assertIn("The stove smokes less", body)

    def test_an_export_honours_the_filter_that_is_on_screen(self):
        response = self.client.get(reverse("console:export", args=["feedback"]), {"handled": "1"})
        self.assertNotIn(self.feedback.reference, response.content.decode("utf-8-sig"))

    def test_an_export_is_logged_because_it_takes_personal_data_out(self):
        from apps.console.models import AuditEntry

        self.client.get(reverse("console:export", args=["feedback"]))
        self.assertTrue(
            AuditEntry.objects.filter(action="export", module="feedback").exists()
        )

    def test_a_list_that_does_not_offer_an_export_refuses_one(self):
        self.assertEqual(
            self.client.get(reverse("console:export", args=["albums"])).status_code, 404,
        )


class MailTests(TestCase):
    def setUp(self):
        open_the_page()

    @override_settings(ENQUIRY_EMAIL_ENABLED=True)
    def test_feedback_is_emailed_and_the_delivery_recorded(self):
        self.client.post(reverse("website:feedback"), a_submission())
        feedback = Feedback.objects.get()
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(feedback.reference, mail.outbox[0].subject)
        self.assertIsNotNone(feedback.emailed_at)

    @override_settings(ENQUIRY_EMAIL_ENABLED=False)
    def test_with_no_mail_server_it_is_still_kept(self):
        self.client.post(reverse("website:feedback"), a_submission())
        feedback = Feedback.objects.get()
        self.assertEqual(len(mail.outbox), 0)
        self.assertIn("Email not configured", feedback.email_error)

    @override_settings(ENQUIRY_EMAIL_ENABLED=True, PRIVATE_ROOT=tempfile.gettempdir())
    def test_the_attachment_itself_is_not_emailed_anywhere(self):
        self.client.post(reverse("website:feedback"), a_submission(
            attachment=SimpleUploadedFile("photo.jpg", b"not really a jpeg",
                                          content_type="image/jpeg"),
        ))
        self.assertEqual(mail.outbox[0].attachments, [])
        self.assertIn("A file was attached", mail.outbox[0].body)


class MailSettingsTests(TestCase):
    """Editable in the console, unless the server says otherwise."""

    @override_settings(ENQUIRY_RECIPIENTS_FROM_ENV=False, FROM_EMAIL_FROM_ENV=False)
    def test_what_is_typed_in_the_console_is_used(self):
        MailSettings.objects.create(
            pk=1, recipients="one@example.test\ntwo@example.test",
            from_email="Green Spark <hello@example.test>",
        )
        self.assertEqual(recipients(), ["one@example.test", "two@example.test"])
        self.assertEqual(from_email(), "Green Spark <hello@example.test>")

    @override_settings(
        ENQUIRY_RECIPIENTS_FROM_ENV=True, FROM_EMAIL_FROM_ENV=True,
        ENQUIRY_RECIPIENTS=["server@example.test"],
        DEFAULT_FROM_EMAIL="Server <server@example.test>",
    )
    def test_a_value_set_on_the_server_wins(self):
        MailSettings.objects.create(
            pk=1, recipients="typed@example.test", from_email="Typed <typed@example.test>",
        )
        self.assertEqual(recipients(), ["server@example.test"])
        self.assertEqual(from_email(), "Server <server@example.test>")

    @override_settings(ENQUIRY_RECIPIENTS_FROM_ENV=False,
                       ENQUIRY_RECIPIENTS=["fallback@example.test"])
    def test_with_nothing_typed_the_servers_own_address_is_used(self):
        self.assertEqual(recipients(), ["fallback@example.test"])

    @override_settings(ENQUIRY_RECIPIENTS_FROM_ENV=False, ENQUIRY_EMAIL_ENABLED=True)
    def test_an_enquiry_follows_the_same_rule(self):
        MailSettings.objects.create(pk=1, recipients="team@example.test")
        self.client.post(reverse("website:enquire"), {
            "name": "A Person", "email": "a@example.test", "subject": "general",
            "message": "Tell me about the cookstove programme please.",
        })
        self.assertEqual(mail.outbox[-1].to, ["team@example.test"])
