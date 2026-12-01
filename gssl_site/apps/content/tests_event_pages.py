"""
Every event has a page of its own.

The listing used to link out to wherever the notice was published elsewhere,
so an event with no such address had no link at all and nothing on this site
said any more about it than the card did. Now each one has an address here,
made from its title, and a page that shows what the record holds.

What the page must **not** do is fill its own gaps. The design build's event
pages carry an agenda, a venue, a phone number and an organiser for a
consultation in Manikganj in January 2027 that never happened, and a
consultation notice is a compliance record. So the sections an event has no
rows for are left out of the page entirely, and these tests hold that.
"""

from datetime import date, time

from django.test import TestCase
from django.urls import reverse

from .models import Event, EventAgendaItem, EventStep
from .models.events import LONGEST, address_from
from .models.pages import LIVE, Page


def an_event(**kwargs):
    values = dict(
        kind="Local Stakeholder Consultation",
        title="A consultation in Mongla",
        starts_on=date(2027, 4, 2),
        published=True,
    )
    values.update(kwargs)
    return Event.objects.create(**values)


class AddressTests(TestCase):
    """The address is made from the title, once, and then it is a fact."""

    def test_it_is_made_from_the_title(self):
        event = an_event(title="A consultation in Mongla")
        self.assertEqual(event.slug, "a-consultation-in-mongla")
        self.assertEqual(event.get_absolute_url(), "/events/a-consultation-in-mongla/")

    def test_a_compliance_heading_is_cut_at_a_whole_word(self):
        """
        These titles run to 140 characters of registry boilerplate. Slugified
        whole, the address is unreadable and unquotable; cut mid-word it is
        worse. It keeps the part that says which consultation this is.
        """
        from django.utils.text import slugify

        # The rule itself, not a saved row: three events are already here
        # with addresses of their own, and a fourth with this title would be
        # given a "-2" by the part of this that keeps them unique, which the
        # test below covers.
        title = ("Local Stakeholder Consultations (online & physical) for "
                 "Bagerhat, Bangladesh — Gold Standard Project Activity "
                 "“GREEN ICS BANGLADESH PART 3”")
        address = address_from(title)

        self.assertLessEqual(len(address), LONGEST)
        # The district is what says which consultation this is, so it has to
        # survive the cut.
        self.assertIn("bagerhat", address)
        self.assertFalse(address.endswith("-"))
        # Cut at a word: the address is the start of the full slug, and what
        # follows it there is a hyphen, not the rest of a chopped word.
        full = slugify(title)
        self.assertTrue(full.startswith(address))
        self.assertEqual(full[len(address)], "-")

    def test_two_events_whose_titles_cut_the_same_get_different_addresses(self):
        first = an_event(title="A consultation in Mongla")
        second = an_event(title="A consultation in Mongla")
        self.assertNotEqual(first.slug, second.slug)
        self.assertEqual(second.slug, "a-consultation-in-mongla-2")

    def test_editing_the_title_does_not_move_the_page(self):
        """
        An address that followed the title would break every shared link the
        moment somebody fixed a typo in a heading, and these are exactly the
        links that get shared and cited.
        """
        event = an_event(title="A consultation in Mongla")
        was = event.slug
        event.title = "A consultation in Mongla (revised)"
        event.save()
        self.assertEqual(Event.objects.get(pk=event.pk).slug, was)

    def test_a_title_with_nothing_sluggable_in_it_still_gets_one(self):
        self.assertEqual(address_from("——"), "event")


class TheEventPageTests(TestCase):

    def setUp(self):
        Page.objects.filter(name="event_detail").update(status=LIVE)
        self.event = an_event(
            summary="Everyone affected by the programme is welcome.",
            location="Mongla Upazila Parishad Auditorium",
            start_time=time(14, 0),
        )

    def test_the_listing_links_to_it(self):
        body = self.client.get(reverse("website:events")).content.decode()
        self.assertIn(f'href="{self.event.get_absolute_url()}"', body)

    def test_the_page_renders_the_record(self):
        response = self.client.get(self.event.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn(self.event.title, body)
        self.assertIn(self.event.summary, body)
        self.assertIn(self.event.location, body)
        self.assertIn("Local Stakeholder Consultation", body)

    def test_it_carries_the_site_menu(self):
        """It is a page of the website, not a leaflet."""
        body = self.client.get(self.event.get_absolute_url()).content.decode()
        self.assertIn("site-nav__link", body)
        self.assertIn(reverse("website:events"), body)

    def test_an_unpublished_event_has_no_page(self):
        self.event.published = False
        self.event.save()
        self.assertEqual(
            self.client.get(self.event.get_absolute_url()).status_code, 404,
        )

    def test_a_draft_can_still_be_previewed(self):
        from apps.website import preview

        self.event.published = False
        self.event.save()
        response = self.client.get(preview.url_for(self.event))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "gs-preview")

    def test_an_address_that_belongs_to_nothing_is_404(self):
        self.assertEqual(self.client.get("/events/no-such-event/").status_code, 404)

    def test_the_three_published_notice_paths_still_redirect(self):
        """
        Those three addresses were published to the world as compliance
        records. An event route that shadowed them would turn a published
        notice into a 404.
        """
        for slug in ("green-ics-bangladesh", "green-ics-bangladesh-part-two",
                     "green-ics-bangladesh-part-three"):
            with self.subTest(slug=slug):
                response = self.client.get(f"/events/{slug}/")
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response["Location"], reverse("website:events"))


class WhatThePageLeavesOutTests(TestCase):
    """
    The sections an event has nothing for do not render.

    Not tidiness: a consultation notice that lists an agenda nobody agreed,
    or a venue nobody booked, is a fabricated compliance record.
    """

    def setUp(self):
        Page.objects.filter(name="event_detail").update(status=LIVE)
        self.event = an_event()

    def body(self):
        return self.client.get(self.event.get_absolute_url()).content.decode()

    def test_no_agenda_rows_means_no_agenda_band(self):
        self.assertNotIn(">Agenda<", self.body())

    def test_agenda_rows_bring_the_band(self):
        EventAgendaItem.objects.create(
            event=self.event, at=time(10, 0),
            title="Welcome and introductions",
            detail="Upazila Nirbahi Officer and the Green Spark team",
        )
        body = self.body()
        self.assertIn(">Agenda<", body)
        self.assertIn("Welcome and introductions", body)
        self.assertIn("10:00", body)

    def test_no_ways_to_take_part_means_no_such_band(self):
        self.assertNotIn("How to take part", self.body())

    def test_a_way_to_take_part_brings_the_band(self):
        EventStep.objects.create(
            event=self.event, title="In person",
            text="Come to the venue on the day.",
        )
        body = self.body()
        self.assertIn("How to take part", body)
        self.assertIn("Come to the venue on the day.", body)

    def test_no_wording_means_no_about_band(self):
        self.assertNotIn("About this", self.body())

    def test_wording_is_rendered_as_markup(self):
        self.event.about = "<p>Gold Standard projects hold a <strong>consultation</strong>.</p>"
        self.event.save()
        self.assertIn("<strong>consultation</strong>", self.body())

    def test_no_map_search_means_no_directions_button(self):
        self.assertNotIn("Get directions", self.body())

    def test_a_map_search_makes_the_button_a_search_for_this_venue(self):
        self.event.map_query = "Mongla Upazila Parishad, Bagerhat"
        self.event.save()
        body = self.body()
        self.assertIn("Get directions", body)
        self.assertIn("Mongla+Upazila+Parishad", body)

    def test_nothing_of_the_design_build_s_invented_event_survives(self):
        """
        The template came from a design page whose every word was invented.
        None of it may be left hard-coded where a reader would take it for
        this event's own.
        """
        body = self.body()
        # Only strings that could have come from nowhere but that page. The
        # footer legitimately carries Green Spark's own operations base --
        # which is in Manikganj, and whose map link the design build reused
        # as the event's venue -- their WhatsApp number and the company's
        # full name, so none of those is evidence of anything.
        for invented in (
            "2027-01-14",
            "Upazila Parishad Auditorium, Manikganj Sadar",
            "Bangla, with English summary",
            "Partners’ briefing",
            "Welcome and introductions",
            "stove demonstration",
        ):
            with self.subTest(invented=invented):
                self.assertNotIn(invented, body)


class RelatedEventsTests(TestCase):

    def setUp(self):
        Page.objects.filter(name="event_detail").update(status=LIVE)

    def test_the_band_goes_when_there_is_nothing_else_on(self):
        Event.objects.all().delete()
        event = an_event()
        self.assertNotIn("Other consultations and events",
                         self.client.get(event.get_absolute_url()).content.decode())

    def test_other_events_are_listed_and_link_to_their_own_pages(self):
        event = an_event(title="The one being read")
        other = an_event(title="Another one entirely")
        body = self.client.get(event.get_absolute_url()).content.decode()
        self.assertIn(other.title, body)
        self.assertIn(other.get_absolute_url(), body)

    def test_an_unpublished_event_is_not_listed_as_related(self):
        event = an_event(title="The one being read")
        hidden = an_event(title="Not ready yet", published=False)
        body = self.client.get(event.get_absolute_url()).content.decode()
        self.assertNotIn(hidden.title, body)


class TwoPagesTests(TestCase):
    """
    The design has two event pages and so does this.

    They are not a long and a short version of one another. A consultation
    notice leads with an agenda and a venue; a feedback round leads with how
    long is left to comment and how to do it, in a dark panel that counts
    down to the closing date. Which one an event gets is its own field.
    """

    def setUp(self):
        Page.objects.filter(name="event_detail").update(status=LIVE)

    def body(self, event):
        return self.client.get(event.get_absolute_url()).content.decode()

    def test_a_consultation_gets_the_notice_page(self):
        event = an_event(layout="consultation", location="A hall in Mongla")
        body = self.body(event)
        self.assertIn("key-details", body)
        # The dark sticky panel is the feedback page's. "theme-dark" alone
        # is not evidence: the CTA band at the foot of every page uses it.
        self.assertNotIn("panel--sticky stack-lg theme-dark", body)
        # Both designs count down -- this one to the start, the feedback
        # page to the close -- so a countdown is not what tells them apart.
        self.assertIn(f'data-countdown="{event.starts_on:%Y-%m-%d}"', body)

    def test_a_feedback_round_gets_the_dark_panel_that_counts_down(self):
        event = an_event(
            layout="feedback_round",
            feedback_starts_on=date(2027, 4, 2),
            feedback_ends_on=date(2027, 6, 1),
        )
        body = self.body(event)
        self.assertIn("panel--sticky stack-lg theme-dark", body)
        self.assertIn('data-countdown="2027-06-01"', body)
        self.assertIn("Window", body)

    def test_the_countdown_goes_when_there_is_no_closing_date(self):
        event = an_event(layout="feedback_round")
        self.assertNotIn("data-countdown", self.body(event))

    def test_the_ways_to_take_part_are_a_numbered_strip_on_a_feedback_round(self):
        """
        The same rows, drawn the way each design draws them: cards on a
        consultation notice, a numbered process on a feedback round.
        """
        event = an_event(layout="feedback_round")
        EventStep.objects.create(
            event=event, title="Share your views",
            text="Send us a WhatsApp message, use the form, call or visit.",
        )
        body = self.body(event)
        self.assertIn('class="process process--3"', body)
        self.assertIn("process__title", body)
        self.assertNotIn("attr-card", body)

        other = an_event(title="A consultation instead", layout="consultation")
        EventStep.objects.create(
            event=other, title="In person", text="Come to the venue.",
        )
        cards = self.body(other)
        self.assertIn("attr-card", cards)
        self.assertNotIn('class="process process--3"', cards)

    def test_the_layout_is_set_from_the_type_for_the_notices_already_here(self):
        """
        Green Spark's own wording says which each one is, so nobody had to
        go through them by hand.
        """
        for event in Event.objects.exclude(title__startswith="A "):
            with self.subTest(kind=event.kind):
                expected = ("feedback_round" if "feedback" in event.kind.lower()
                            else "consultation")
                self.assertEqual(event.layout, expected)

    def test_the_feedback_page_reaches_the_settings_for_its_contact_buttons(self):
        """Changing the number in the console changes it on the page."""
        from apps.content.models import ContactDetails, SocialLinks

        ContactDetails.objects.update_or_create(
            pk=1, defaults={"email": "someone@example.test"},
        )
        SocialLinks.objects.update_or_create(
            pk=1, defaults={"whatsapp": "https://wa.me/0000000000"},
        )
        body = self.body(an_event(layout="feedback_round"))
        self.assertIn("mailto:someone@example.test", body)
        self.assertIn("https://wa.me/0000000000", body)

    def test_neither_page_claims_to_be_sample_data(self):
        """The design build badged its own invented event. Nothing here is."""
        for layout in ("consultation", "feedback_round"):
            with self.subTest(layout=layout):
                event = an_event(title=f"An event drawn as {layout}", layout=layout)
                self.assertNotIn("badge--sample", self.body(event))


class SitemapTests(TestCase):
    """A published consultation notice is a public compliance record."""

    def test_events_are_listed_while_the_row_they_share_is_live(self):
        Page.objects.filter(name="event_detail").update(status=LIVE)
        event = an_event()
        body = self.client.get(reverse("website:sitemap")).content.decode()
        self.assertIn(event.get_absolute_url(), body)

    def test_they_are_not_while_it_is_unlisted(self):
        """
        Which is how it ships, because the two design pages still share that
        row and every word on them is invented.
        """
        Page.objects.filter(name="event_detail").update(status="unlisted")
        event = an_event()
        body = self.client.get(reverse("website:sitemap")).content.decode()
        self.assertNotIn(event.get_absolute_url(), body)

    def test_an_unpublished_event_is_never_listed(self):
        Page.objects.filter(name="event_detail").update(status=LIVE)
        event = an_event(published=False)
        body = self.client.get(reverse("website:sitemap")).content.decode()
        self.assertNotIn(event.get_absolute_url(), body)



class TheDesignPagesAreGoneTests(TestCase):
    """
    The design build's two event pages were deleted, not hidden.

    Every word on them was invented -- a consultation in Manikganj on
    14 January 2027, a feedback round, a partners' briefing -- and holding
    them UNLISTED had a cost that was easy to miss: they shared the
    ``event_detail`` row with the real per-event pages, so that row could not
    go live, and Green Spark's own consultation notices carried ``noindex``
    and stayed out of sitemap.xml with the fiction.
    """

    OLD = ("/events/lsc-manikganj-2027/", "/events/feedback-round-ics-2026/")

    def test_their_addresses_answer_404(self):
        for path in self.OLD:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_they_are_out_of_the_site_map(self):
        from apps.website.pages import PAGES

        names = {page.name for page in PAGES}
        self.assertNotIn("event_detail", names)
        self.assertNotIn("event_feedback_round", names)

    def test_their_templates_are_deleted(self):
        from django.conf import settings

        for name in ("event_detail.html", "event_feedback_round.html"):
            with self.subTest(template=name):
                self.assertFalse(
                    (settings.BASE_DIR / "templates" / "pages" / name).exists(),
                )

    def test_the_feedback_round_row_went_with_its_page(self):
        """There is nothing left for it to switch."""
        self.assertFalse(Page.objects.filter(name="event_feedback_round").exists())

    def test_event_detail_is_now_the_switch_for_the_real_pages_and_is_live(self):
        row = Page.objects.get(name="event_detail")
        self.assertEqual(row.status, LIVE)

    def test_a_real_notice_is_indexed_and_in_the_sitemap(self):
        event = an_event()
        page = self.client.get(event.get_absolute_url()).content.decode()
        self.assertNotIn('name="robots" content="noindex', page)
        self.assertIn(
            event.get_absolute_url(),
            self.client.get(reverse("website:sitemap")).content.decode(),
        )

    def test_the_home_page_band_no_longer_names_an_invented_event(self):
        """
        It is hidden, and it used to hold those three events in the template,
        each linking to a page that no longer exists. Switching it on in the
        console would have published fiction and raised NoReverseMatch.
        """
        from django.conf import settings

        home = (settings.BASE_DIR / "templates" / "pages" / "home.html").read_text(
            encoding="utf-8",
        )
        self.assertNotIn("website:event_detail", home)
        self.assertIn("{% for event in events", home)
        # The invented three, by what only they said. Manikganj itself is a
        # district the programme really runs in and is named elsewhere on
        # this page.
        for invented in ("Partner briefing", "2027-01-14", "2027-02-18"):
            with self.subTest(invented=invented):
                self.assertNotIn(invented, home)

    def test_the_home_band_renders_real_events_when_it_is_switched_on(self):
        from apps.content.models import Section

        event = an_event()
        Section.objects.filter(page__name="home", key="events").update(visible=True)
        body = self.client.get(reverse("website:home")).content.decode()
        self.assertIn(event.title, body)
        self.assertIn(event.get_absolute_url(), body)


class WhereTheButtonsGoTests(TestCase):
    """
    "Give feedback" lands on the feedback page.

    It used to land on the contact page, and the reason was sound at the
    time: the feedback page was offline because its form posted nowhere, so
    sending a grievance there would have swallowed it. Phase 8 built the real
    form -- a record with a reference the sender can quote, attachments kept
    off the public web, a throttle and a reply screen in the console -- and
    Green Spark asked for the page to be switched on. So the buttons go to
    the thing that was built for them.
    """

    def setUp(self):
        Page.objects.filter(name="event_detail").update(status=LIVE)

    def body(self, event):
        return self.client.get(event.get_absolute_url()).content.decode()

    def test_give_feedback_goes_to_the_feedback_page_on_both_layouts(self):
        for layout in ("consultation", "feedback_round"):
            with self.subTest(layout=layout):
                event = an_event(title=f"An event drawn as {layout}", layout=layout)
                body = self.body(event)
                self.assertIn("Give feedback", body)
                self.assertIn(f'href="{reverse("website:feedback")}"', body)

    def test_it_falls_back_to_the_contact_page_if_feedback_is_taken_down(self):
        """
        A grievance must never be sent at a page answering 404. If somebody
        switches the feedback page off in the console, the buttons have to
        lead somewhere that still receives what is typed into it.
        """
        Page.objects.filter(name="feedback").update(status="offline")
        event = an_event(title="An event while feedback is off")
        body = self.body(event)
        self.assertIn(f'href="{reverse("website:enquire")}"', body)
        self.assertNotIn('href="/feedback/"', body)

    def test_neither_page_has_the_number_typed_into_it(self):
        """
        It was baked into the markup in two places on the notice page.
        Changing it in the console has to change it here.
        """
        from django.conf import settings

        for name in ("event_page.html", "event_feedback_page.html"):
            with self.subTest(template=name):
                text = (settings.BASE_DIR / "templates" / "pages" / name).read_text(
                    encoding="utf-8",
                )
                self.assertNotIn("wa.me/61402832972", text)
                self.assertNotIn("+61 402 832 972", text)
                self.assertNotIn("info@greensparksolutions.com", text)

    def test_the_whatsapp_button_follows_the_settings(self):
        from apps.content.models import ContactDetails, SocialLinks

        SocialLinks.objects.update_or_create(
            pk=1, defaults={"whatsapp": "https://wa.me/123456"},
        )
        ContactDetails.objects.update_or_create(
            pk=1, defaults={"phone_display": "+00 000 000"},
        )
        for layout in ("consultation", "feedback_round"):
            with self.subTest(layout=layout):
                event = an_event(title=f"A {layout} with buttons", layout=layout)
                body = self.body(event)
                self.assertIn("https://wa.me/123456", body)
