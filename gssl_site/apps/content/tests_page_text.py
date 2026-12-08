"""
The website's words in the console: Page text, and the contact record the
top bar, the footer and the Enquire page now read.
"""

from __future__ import annotations

import re
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.console import roles
from apps.console.models import Role
from apps.console.tests import make_user
from apps.website.parity import allow_testserver

from .models import ContactDetails, PageText
from .page_text import Words, render
from .page_text_seed import DEFAULTS

TEMPLATES = Path(settings.BASE_DIR) / "templates"

# Templates whose words belong to another page's row.
SCOPE_OF_TEMPLATE = {"event_page": "event_detail", "event_feedback_page": "event_detail"}


def asked_for() -> dict[str, set[str]]:
    """Every key the templates ask for, by the page it belongs to."""
    out: dict[str, set[str]] = {}
    for path in (TEMPLATES / "pages").glob("*.html"):
        scope = SCOPE_OF_TEMPLATE.get(path.stem, path.stem)
        for key in re.findall(r"\{\{ words\.(\w+) \}\}", path.read_text(encoding="utf-8")):
            out.setdefault(scope, set()).add(key)
    for path in list((TEMPLATES / "partials").glob("*.html")) + list((TEMPLATES / "pages").glob("*.html")):
        for key in re.findall(r"\{\{ site_words\.(\w+) \}\}", path.read_text(encoding="utf-8")):
            out.setdefault("site", set()).add(key)
    return out


class TheWordsAreAllThereTests(TestCase):
    def test_every_key_a_template_asks_for_has_its_words(self):
        seeded = {scope: {row[0] for row in rows} for scope, rows in DEFAULTS.items()}
        for scope, keys in asked_for().items():
            with self.subTest(page=scope):
                self.assertEqual(keys - seeded.get(scope, set()), set())

    def test_every_piece_of_text_is_on_a_page(self):
        asked = asked_for()
        for scope, rows in DEFAULTS.items():
            with self.subTest(page=scope):
                self.assertEqual({row[0] for row in rows} - asked.get(scope, set()), set())

    def test_the_console_starts_with_every_piece(self):
        self.assertEqual(
            PageText.objects.count(), sum(len(rows) for rows in DEFAULTS.values()),
        )


class OnThePageTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        allow_testserver()

    def test_a_change_shows_on_the_page(self):
        PageText.objects.filter(page="home", key="intro_small_heading").update(text="Our impact")
        body = self.client.get(reverse("website:home")).content.decode()
        self.assertIn(">Our impact<", body)
        self.assertNotIn(">Making an impact<", body)

    def test_a_change_to_the_footer_shows_on_every_page(self):
        PageText.objects.filter(page="site", key="cta_band_button").update(text="Talk to us")
        for name in ("home", "projects"):
            self.assertIn("Talk to us", self.client.get(reverse(f"website:{name}")).content.decode())

    def test_a_missing_row_keeps_the_words_it_started_with(self):
        PageText.objects.filter(page="home", key="intro_small_heading").delete()
        body = self.client.get(reverse("website:home")).content.decode()
        self.assertIn(">Making an impact<", body)

    def test_the_contact_record_is_what_the_site_shows(self):
        contact = ContactDetails.load()
        contact.phone_display = "+61 400 000 000"
        contact.email = "hello@example.test"
        contact.save()
        body = self.client.get(reverse("website:enquire")).content.decode()
        # The page's search description is its own record, in Settings › Pages.
        page = body.split("</head>", 1)[1]
        self.assertIn("+61 400 000 000", page)
        self.assertIn("mailto:hello@example.test", page)
        self.assertNotIn("+61 402 832 972", page)


class EscapingTests(TestCase):
    def test_plain_words_are_escaped_but_an_apostrophe_is_left_alone(self):
        self.assertEqual(render('Tom\'s "A" & <b>', False), "Tom's &quot;A&quot; &amp; &lt;b&gt;")

    def test_rich_words_keep_their_whitelisted_tags_only(self):
        self.assertEqual(render("<strong>Meet</strong> us", True), "<strong>Meet</strong> us")
        self.assertNotIn("<script", render("<script>x</script>hi", True))

    def test_plain_words_refuse_tags(self):
        row = PageText(page="home", key="x", text="<b>bold</b>", rich=False)
        with self.assertRaises(ValidationError):
            row.clean()
        PageText(page="home", key="x", text="<30% of homes", rich=False).clean()

    def test_an_unknown_key_is_empty_rather_than_an_error(self):
        self.assertEqual(Words("home")["no_such_key"], "")


class ConsoleScreenTests(TestCase):
    def test_an_editor_changes_a_page_s_words(self):
        self.client.force_login(make_user("words-editor", rank=roles.EDITOR))
        rows = PageText.objects.filter(page="enquire")
        data = {f"w{row.pk}": row.text for row in rows}
        heading = rows.get(key="page_hero_heading")
        data[f"w{heading.pk}"] = "Talk to us"
        response = self.client.post(reverse("console:page_text_edit", args=["enquire"]), data)
        self.assertEqual(response.status_code, 302)
        heading.refresh_from_db()
        self.assertEqual(heading.text, "Talk to us")
        body = self.client.get(reverse("console:page_text_edit", args=["enquire"])).content.decode()
        self.assertIn("First written as: “Let’s talk”", body)

    def test_the_list_is_in_the_website_s_order(self):
        self.client.force_login(make_user("words-reader", rank=roles.EDITOR))
        body = self.client.get(reverse("console:page_text")).content.decode()
        body = body.split("data-cns-results", 1)[1]
        self.assertLess(body.index("Header, menus and footer"), body.index("Improved Cookstove"))
        self.assertLess(body.index("Improved Cookstove"), body.index("Contact us"))

    def test_a_field_officer_cannot_open_it(self):
        user = make_user("words-officer", rank=roles.VIEWER)
        user.groups.add(Role.objects.get(name="Field officer").group)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("console:page_text")).status_code, 403)
