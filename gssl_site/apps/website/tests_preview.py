"""
Draft, preview and scheduled publishing.

Two things an editor needs before a console is safe to write a real article
in. One: see the page before anybody else can, without publishing it to find
out what it looks like. Two: say when it should appear, and not have to be at
a keyboard at that hour.

Both are built so that nothing is stored and nothing runs on a timer. A
preview link is a signature over a model and a primary key; a schedule is a
time compared against the clock inside the query. So these tests are about
what the signature permits and what the clock decides -- there is no job here
to test.
"""

from datetime import date, timedelta

from django.core import signing
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.content.models import Album, Page, Post
from apps.content.models.pages import LIVE
from apps.content.tests_news import a_post, open_the_section

from . import preview


def an_album(**kwargs):
    values = dict(
        title="A field visit in Khulna",
        slug="a-field-visit-in-khulna",
        cover_photo="ics-phase-2",
        sort_order=80,
        published=True,
    )
    values.update(kwargs)
    return Album.objects.create(**values)


def at(url, token):
    return f"{url}?{preview.PARAM}={token}"


class PreviewLinkTests(TestCase):
    """What a signed preview link opens, and what it does not."""

    def test_a_draft_article_is_404_to_anybody_without_a_link(self):
        post = a_post(published=False)
        open_the_section()
        self.assertEqual(self.client.get(post.get_absolute_url()).status_code, 404)

    def test_the_link_opens_the_draft_on_its_own_page(self):
        post = a_post(published=False)
        response = self.client.get(preview.url_for(post))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, post.title)

    def test_it_works_while_the_whole_section_is_still_offline(self):
        """
        Which is the case that matters. News is offline until the first real
        article is published, so without this there is no way at all to look
        at the first one before publishing it.
        """
        post = a_post(published=False)
        self.assertFalse(Page.objects.get(name="news_article").is_published)
        self.assertEqual(self.client.get(preview.url_for(post)).status_code, 200)

    def test_a_previewed_page_says_so(self):
        post = a_post(published=False)
        response = self.client.get(preview.url_for(post))
        self.assertContains(response, "gs-preview")
        self.assertContains(response, "not on the website yet")

    def test_a_previewed_page_is_kept_out_of_indexes_and_caches(self):
        post = a_post(published=False)
        response = self.client.get(preview.url_for(post))
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("private", response["Cache-Control"])

    def test_the_published_page_is_untouched_by_any_of_it(self):
        post = a_post(published=True)
        open_the_section()
        response = self.client.get(post.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "gs-preview")
        self.assertNotIn("X-Robots-Tag", response)

    def test_a_link_to_one_article_does_not_open_another(self):
        first = a_post(published=False)
        second = a_post(
            title="A second draft", slug="a-second-draft", published=False,
        )
        open_the_section()
        token = preview.token_for(first)
        self.assertEqual(
            self.client.get(at(second.get_absolute_url(), token)).status_code,
            404,
        )

    def test_an_edited_token_opens_nothing(self):
        post = a_post(published=False)
        open_the_section()
        token = preview.token_for(post)
        for broken in (token[:-2], token + "x", "", "nonsense"):
            with self.subTest(token=broken):
                self.assertEqual(
                    self.client.get(at(post.get_absolute_url(), broken)).status_code,
                    404,
                )

    def test_a_token_minted_for_something_else_opens_nothing(self):
        """The salt keeps a signed value from elsewhere in the project out."""
        post = a_post(published=False)
        open_the_section()
        elsewhere = signing.dumps(
            [post._meta.label_lower, post.pk], salt="somewhere.else",
        )
        self.assertEqual(
            self.client.get(at(post.get_absolute_url(), elsewhere)).status_code,
            404,
        )

    def test_a_token_for_another_model_opens_nothing(self):
        post = a_post(published=False)
        album = an_album(published=False)
        open_the_section()
        token = signing.dumps(
            [album._meta.label_lower, post.pk], salt=preview.SALT,
        )
        self.assertEqual(
            self.client.get(at(post.get_absolute_url(), token)).status_code,
            404,
        )

    def test_a_link_goes_cold(self):
        post = a_post(published=False)
        open_the_section()
        token = preview.token_for(post)
        self.assertEqual(
            self.client.get(at(post.get_absolute_url(), token)).status_code, 200,
        )
        original = preview.MAX_AGE
        preview.MAX_AGE = -1
        try:
            self.assertEqual(
                self.client.get(at(post.get_absolute_url(), token)).status_code,
                404,
            )
        finally:
            preview.MAX_AGE = original

    def test_an_unpublished_album_previews_the_same_way(self):
        album = an_album(published=False)
        Page.objects.filter(name="gallery_album").update(status=LIVE)
        self.assertEqual(
            self.client.get(album.get_absolute_url()).status_code, 404,
        )
        response = self.client.get(preview.url_for(album))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, album.title)
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")

    def test_a_preview_link_writes_nothing_and_signs_nobody_in(self):
        post = a_post(published=False)
        self.client.get(preview.url_for(post))
        self.assertFalse(Post.objects.get(pk=post.pk).published)
        # Nothing about looking at a draft gives access to the console.
        self.assertEqual(
            self.client.get(reverse("console:dashboard")).status_code, 302,
        )


class ScheduledPublishingTests(TestCase):
    """An article cleared for Tuesday is not on the site on Monday."""

    def setUp(self):
        open_the_section()
        self.soon = timezone.now() + timedelta(hours=2)
        self.past = timezone.now() - timedelta(hours=2)

    def test_a_scheduled_article_is_not_live_yet(self):
        post = a_post(published=True, publish_at=self.soon)
        self.assertFalse(post.is_live)
        self.assertTrue(post.is_scheduled)
        self.assertEqual(list(Post.objects.live()), [])
        self.assertEqual(self.client.get(post.get_absolute_url()).status_code, 404)

    def test_its_hour_arriving_is_the_whole_mechanism(self):
        post = a_post(published=True, publish_at=self.past)
        self.assertTrue(post.is_live)
        self.assertFalse(post.is_scheduled)
        self.assertEqual(list(Post.objects.live()), [post])
        self.assertEqual(self.client.get(post.get_absolute_url()).status_code, 200)

    def test_no_time_at_all_behaves_exactly_as_before(self):
        post = a_post(published=True)
        self.assertTrue(post.is_live)
        self.assertFalse(post.is_scheduled)
        self.assertEqual(list(Post.objects.live()), [post])

    def test_the_switch_still_wins(self):
        """A time on a record that is switched off publishes nothing."""
        post = a_post(published=False, publish_at=self.past)
        self.assertFalse(post.is_live)
        self.assertFalse(post.is_scheduled)
        self.assertEqual(list(Post.objects.live()), [])

    def test_the_console_calls_it_scheduled_and_says_when(self):
        post = a_post(published=True, publish_at=self.soon)
        self.assertIn("Scheduled", post.state)
        self.assertIn(timezone.localtime(self.soon).strftime("%H:%M"), post.state)

    def test_a_scheduled_article_can_still_be_previewed(self):
        post = a_post(published=True, publish_at=self.soon)
        response = self.client.get(preview.url_for(post))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "gs-preview")

    def test_the_scheduled_query_finds_what_is_waiting(self):
        waiting = a_post(published=True, publish_at=self.soon)
        a_post(title="Already out", slug="already-out", published=True)
        self.assertEqual(list(Post.objects.scheduled()), [waiting])

    def test_an_event_schedules_the_same_way(self):
        from apps.content.models import Event

        event = Event.objects.create(
            kind="Local Stakeholder Consultation",
            title="A consultation announced in advance",
            starts_on=date(2027, 3, 1),
            published=True, publish_at=self.soon,
        )
        self.assertFalse(event.is_live)
        self.assertTrue(event.is_scheduled)
        self.assertNotIn(event, Event.objects.published())
        event.publish_at = self.past
        event.save(update_fields=["publish_at"])
        self.assertIn(event, Event.objects.published())
