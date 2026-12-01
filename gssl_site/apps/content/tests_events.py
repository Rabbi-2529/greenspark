"""
Tests for events.

The status is the thing worth testing here. It is a function of the event's
dates and today's date, computed twice -- once in Python for the page the
server sends, once in ``static/js/components/events.js`` for the page a visitor
may be looking at out of a cache. If the two ever disagree the badge changes
under the reader, which is why the labels are compared against the JavaScript
itself rather than against a copy of them written down here.
"""

import re
from datetime import date, time
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from .models import Event
from .models.events import CLOSED, FEEDBACK, LABELS, TODAY, UPCOMING

EVENTS_JS = Path(settings.BASE_DIR) / "static" / "js" / "components" / "events.js"


class SeedTests(TestCase):
    def test_the_three_notices_are_green_sparks_own_and_published(self):
        """
        The design build carried six events, all invented (README §11). The
        production pass replaced them with the three notices Green Spark
        actually put out, and those are what the seed carries.
        """
        events = list(Event.objects.all())
        self.assertEqual(len(events), 3)
        self.assertTrue(all(event.published for event in events))
        self.assertEqual(
            [event.notice_url.rsplit("/", 1)[-1] for event in events],
            ["green-ics-bangladesh-part-two",
             "green-ics-bangladesh-part-three",
             "green-ics-bangladesh"],
        )

    def test_none_of_the_design_builds_invented_events_was_seeded(self):
        invented = [
            "Manikganj",            # the 2027 local stakeholder consultation
            "Partners",             # the partners' briefing in Dhaka
            "Shibalaya",            # the community cooking demonstration
            "Monitoring training",  # for field officers
        ]
        for word in invented:
            with self.subTest(word=word):
                self.assertFalse(Event.objects.filter(title__icontains=word).exists())

    def test_the_dates_are_the_order_and_the_published_date_settles_a_tie(self):
        """Two notices went out for 25 June 2025; the one announced later is
        the one the page shows first."""
        self.assertEqual(
            [(e.starts_on, e.published_on) for e in Event.objects.all()],
            [(date(2025, 6, 25), date(2025, 6, 24)),
             (date(2025, 6, 25), date(2025, 5, 24)),
             (date(2025, 6, 18), date(2025, 5, 17))],
        )

    def test_the_seeded_notices_will_still_read_closed_in_a_decade(self):
        """All three are in the past, so the page's HTML does not change with
        the clock -- which is what lets the golden harness hold it."""
        for event in Event.objects.all():
            with self.subTest(event=event.notice_url):
                self.assertEqual(event.status_key(date(2035, 1, 1)), CLOSED)
                self.assertEqual(event.status_key(date(2025, 12, 31)), CLOSED)


class StatusTests(TestCase):
    """The four states, at dates chosen either side of every boundary."""

    def event(self, **kwargs):
        defaults = dict(
            kind="Local Stakeholder Consultation", title="A consultation",
            starts_on=date(2026, 6, 10),
        )
        return Event(**{**defaults, **kwargs})

    def test_before_the_day_it_is_upcoming(self):
        event = self.event()
        self.assertEqual(event.status_key(date(2026, 6, 9)), UPCOMING)

    def test_on_the_day_it_is_happening_today(self):
        event = self.event()
        self.assertEqual(event.status_key(date(2026, 6, 10)), TODAY)

    def test_after_the_last_day_it_is_closed(self):
        event = self.event(ends_on=date(2026, 6, 12))
        self.assertEqual(event.status_key(date(2026, 6, 12)), TODAY)
        self.assertEqual(event.status_key(date(2026, 6, 13)), CLOSED)

    def test_inside_the_feedback_window_it_is_open_for_feedback(self):
        event = self.event(
            feedback_starts_on=date(2026, 6, 10), feedback_ends_on=date(2026, 8, 9),
        )
        self.assertEqual(event.status_key(date(2026, 6, 9)), UPCOMING)
        self.assertEqual(event.status_key(date(2026, 6, 10)), FEEDBACK)
        self.assertEqual(event.status_key(date(2026, 8, 9)), FEEDBACK)
        self.assertEqual(event.status_key(date(2026, 8, 10)), CLOSED)

    def test_the_feedback_window_wins_over_the_day_itself(self):
        """The JavaScript tests the window first, and a consultation's window
        usually opens on the day of the meeting."""
        event = self.event(
            feedback_starts_on=date(2026, 6, 10), feedback_ends_on=date(2026, 8, 9),
        )
        self.assertEqual(event.status_key(date(2026, 6, 10)), FEEDBACK)

    def test_a_half_filled_window_is_ignored_rather_than_half_applied(self):
        event = self.event(feedback_starts_on=date(2026, 6, 10))
        self.assertEqual(event.status_key(date(2026, 7, 1)), CLOSED)

    def test_happening_today_draws_in_the_upcoming_colour(self):
        """The one place the key and the CSS class differ. The JS does the
        same; the stylesheet has no badge--today."""
        event = self.event(starts_on=date(2026, 6, 10))
        self.assertEqual(event.status_key(date(2026, 6, 10)), TODAY)
        css = (Path(settings.BASE_DIR) / "static" / "css").rglob("*.css")
        self.assertFalse(
            any("badge--today" in path.read_text(encoding="utf-8") for path in css)
        )


class JavaScriptAgreementTests(TestCase):
    """
    The server renders the badge and the browser re-renders it. The two have to
    say the same words, or the page changes under the reader.
    """

    def test_the_labels_match_the_ones_in_events_js(self):
        source = EVENTS_JS.read_text(encoding="utf-8")
        declared = re.search(r"var LABEL = \{([^}]*)\}", source).group(1)
        pairs = dict(re.findall(r'(\w+):\s*"([^"]*)"', declared))
        self.assertEqual(pairs, LABELS)

    def test_the_four_states_are_the_ones_the_filter_chips_offer(self):
        """The chips filter by all / upcoming / feedback / closed. "today" is
        matched by the upcoming chip, through the class, not by a chip of its
        own."""
        page = (
            Path(settings.BASE_DIR) / "templates" / "pages" / "events.html"
        ).read_text(encoding="utf-8")
        chips = set(re.findall(r'data-filter="([a-z]+)"', page))
        self.assertEqual(chips, {"all", UPCOMING, FEEDBACK, CLOSED})


class PageTests(TestCase):
    def body(self, url=None) -> str:
        response = self.client.get(url or reverse("website:events"))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_the_page_says_how_many_cards_it_is_showing(self):
        self.assertIn("3 items shown", self.body())
        Event.objects.exclude(pk=Event.objects.first().pk).update(published=False)
        self.assertIn("1 item shown", self.body())

    def test_an_unpublished_event_is_not_listed(self):
        Event.objects.update(published=False)
        body = self.body()
        self.assertNotIn("event-card__title", body)
        # And the band says so rather than leaving an empty grid behind.
        self.assertIn('data-filter-empty>', body)
        self.assertIn("No events here right now", body)

    def test_an_event_with_no_notice_published_elsewhere_still_links(self):
        """
        It used to have no link at all: the card pointed at wherever the
        notice happened to be published, so an event with no such address
        was a dead card. Every event has a page here now, so the card always
        has somewhere to go, and what the site itself says about an event no
        longer depends on somebody else having published it.
        """
        Event.objects.update(published=False)
        event = Event.objects.create(
            kind="Partner briefing", title="A briefing with no notice yet",
            starts_on=date(2026, 12, 1), published=True,
        )
        body = self.body()
        self.assertIn("A briefing with no notice yet", body)
        self.assertIn(f'href="{event.get_absolute_url()}"', body)
        self.assertIn('class="stretched"', body)
        # And it is this site's own page, so it does not open in a new tab.
        self.assertNotIn(
            f'href="{event.get_absolute_url()}" target="_blank"', body,
        )

    def test_the_date_reads_as_a_range_a_time_or_neither(self):
        Event.objects.update(published=False)
        event = Event.objects.create(
            kind="Stakeholder Feedback Round", title="A round",
            starts_on=date(2026, 12, 1), ends_on=date(2027, 1, 30), published=True,
        )
        self.assertIn("1 December 2026 &ndash; 30 January 2027", self.body())

        Event.objects.filter(pk=event.pk).update(
            ends_on=date(2026, 12, 1), start_time=time(14, 0),
        )
        self.assertIn("1 December 2026, 2:00 PM", self.body())

        Event.objects.filter(pk=event.pk).update(ends_on=None, start_time=None)
        body = self.body()
        self.assertIn(">1 December 2026</time>", body)
        self.assertNotIn("2:00 PM", body)

    def test_a_card_carries_the_dates_the_browser_recomputes_the_badge_from(self):
        body = self.body()
        self.assertIn('data-start="2025-06-25" data-end="2025-07-24" '
                      'data-feedback-start="2025-06-25" data-feedback-end="2025-07-24"', body)

    def test_an_event_with_no_feedback_window_leaves_those_attributes_out(self):
        Event.objects.update(published=False)
        Event.objects.create(
            kind="Partner briefing", title="A briefing", starts_on=date(2026, 12, 1),
            published=True,
        )
        body = self.body()
        self.assertNotIn('data-feedback-start=""', body)
        self.assertNotIn('data-end=""', body)
