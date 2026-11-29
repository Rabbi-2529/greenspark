"""
Tests for News & Insights.

The section answers 404 and ships with nothing in it, which is the point: every
post the design build carried was invented. So these tests do two jobs. They
hold the section shut — nothing published, both pages offline, no article
reachable — and they prove that when Green Spark does publish something, the
pages render the design build's markup from it.

The pages are not in the golden harness, because an offline page serves 404 and
there is nothing of theirs for a visitor to see. The markup is held here
instead, one class per page.
"""

from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .models import Page, Post, PostCategory, PostSection
from .models.pages import LIVE, OFFLINE


def a_post(**kwargs):
    values = dict(
        title="How MRV works for rooftop solar",
        slug="how-mrv-works-for-rooftop-solar",
        category=PostCategory.objects.get(key="insights"),
        excerpt="Measure, report, verify: how generation from many rooftops can "
                "become one carbon programme that buyers can check.",
        published_on=date(2026, 11, 12),
        photo="rooftop-solar",
        hero_illustration="rooftop-city",
        published=True,
    )
    values.update(kwargs)
    return Post.objects.create(**values)


def open_the_section():
    """What Green Spark will do in the console on the day there is a post."""
    Page.objects.filter(name__in=("news", "news_article")).update(status=LIVE)


class ShutTests(TestCase):
    """Nothing invented was seeded, and the section is shut."""

    def test_the_four_categories_are_there_and_no_posts_are(self):
        self.assertEqual(
            list(PostCategory.objects.values_list("key", flat=True)),
            ["news", "insights", "updates", "field"],
        )
        self.assertEqual(Post.objects.count(), 0)

    def test_both_pages_answer_404(self):
        self.assertEqual(self.client.get(reverse("website:news")).status_code, 404)
        self.assertEqual(
            self.client.get("/news-insights/how-mrv-works-for-rooftop-solar/").status_code,
            404,
        )

    def test_an_article_is_404_while_the_section_is_offline_even_if_published(self):
        """The row every article page shares is the switch for all of them."""
        post = a_post()
        self.assertEqual(self.client.get(post.get_absolute_url()).status_code, 404)

    def test_the_home_pages_news_band_stays_empty(self):
        a_post()
        body = self.client.get(reverse("website:home")).content.decode()
        self.assertNotIn("How MRV works", body)


class ListingTests(TestCase):
    def setUp(self):
        open_the_section()

    def body(self):
        response = self.client.get(reverse("website:news"))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_with_nothing_published_it_says_so(self):
        body = self.body()
        self.assertIn("0 posts shown", body)
        self.assertIn("No posts in this category yet", body)
        self.assertNotIn('data-filter-empty hidden', body)

    def test_a_published_post_is_a_card(self):
        a_post()
        body = self.body()
        self.assertIn("1 post shown", body)
        self.assertIn('class="post-card__cat">Insights</span>', body)
        self.assertIn("How MRV works for rooftop solar", body)
        self.assertIn('data-filter-item="insights"', body)
        self.assertIn("/static/img/photos/rooftop-solar-960.jpg", body)
        self.assertIn('href="/news-insights/how-mrv-works-for-rooftop-solar/"', body)

    def test_an_unpublished_post_is_not_listed(self):
        a_post(published=False)
        self.assertIn("0 posts shown", self.body())

    def test_the_chips_are_the_categories_something_is_published_in(self):
        a_post()
        body = self.body()
        self.assertIn('data-filter="insights"', body)
        for empty in ("news", "updates", "field"):
            with self.subTest(chip=empty):
                self.assertNotIn(f'data-filter="{empty}"', body)

    def test_the_featured_band_appears_only_when_a_post_is_featured(self):
        a_post()
        self.assertNotIn("post-feature", self.body())
        Post.objects.update(featured=True)
        body = self.body()
        self.assertIn("post-feature", body)
        self.assertIn("Featured", body)


class ArticleTests(TestCase):
    def setUp(self):
        open_the_section()
        self.post = a_post()
        PostSection.objects.create(
            post=self.post, sort_order=1,
            body="<p>Rooftop solar systems are small on their own.</p>",
        )
        PostSection.objects.create(
            post=self.post, heading="Measure", sort_order=2,
            body="<p>Each system's generation is recorded from its inverter.</p>",
        )

    def body(self):
        response = self.client.get(self.post.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_it_renders_the_article(self):
        body = self.body()
        self.assertIn("<h1>How MRV works for rooftop solar</h1>", body)
        self.assertIn("<h2>Measure</h2>", body)
        self.assertIn("<p>Rooftop solar systems are small on their own.</p>", body)
        self.assertIn("By the GSSL team", body)
        self.assertIn("/static/img/illustrations/rooftop-city-1280.jpg", body)

    def test_the_share_buttons_point_at_this_site(self):
        """They named gssl.thingbd.com, the domain the design build was on."""
        body = self.body()
        # (The footer's "Site by ThingBD" credit is a different thing.)
        self.assertNotIn("gssl.thingbd.com", body)
        encoded = (
            f"{settings.SITE_URL}{self.post.get_absolute_url()}"
            .replace(":", "%3A").replace("/", "%2F")
        )
        self.assertIn(f"share-offsite/?url={encoded}", body)

    def test_the_reading_time_is_counted_from_the_words(self):
        self.assertEqual(self.post.reading_minutes, 1)
        self.assertIn("1 min read", self.body())
        PostSection.objects.create(
            post=self.post, sort_order=3, body="<p>" + ("word " * 600) + "</p>",
        )
        self.assertEqual(Post.objects.get(pk=self.post.pk).reading_minutes, 4)

    def test_keep_reading_shows_other_published_posts_only(self):
        self.assertNotIn("More news &amp; insights", self.body())
        a_post(title="Another one", slug="another-one", published_on=date(2026, 11, 1))
        a_post(title="A draft", slug="a-draft", published=False,
               published_on=date(2026, 11, 2))
        body = self.body()
        self.assertIn("Another one", body)
        self.assertNotIn("A draft", body)

    def test_an_unpublished_article_is_404(self):
        Post.objects.update(published=False)
        self.assertEqual(self.client.get(self.post.get_absolute_url()).status_code, 404)

    def test_taking_the_article_page_offline_takes_every_article_down(self):
        Page.objects.filter(name="news_article").update(status=OFFLINE)
        self.assertEqual(self.client.get(self.post.get_absolute_url()).status_code, 404)


class HomeBandTests(TestCase):
    """The home page's news band, which is hidden until there is news."""

    def setUp(self):
        open_the_section()
        from .models import Section

        Section.objects.filter(page__name="home", key="news").update(visible=True)

    def test_it_shows_the_three_most_recent(self):
        for day in range(1, 5):
            a_post(title=f"Post {day}", slug=f"post-{day}",
                   published_on=date(2026, 11, day))
        body = self.client.get(reverse("website:home")).content.decode()
        for recent in ("Post 4", "Post 3", "Post 2"):
            with self.subTest(post=recent):
                self.assertIn(recent, body)
        self.assertNotIn("Post 1", body)

    def test_with_nothing_published_the_band_does_not_render(self):
        body = self.client.get(reverse("website:home")).content.decode()
        self.assertNotIn("news-home-title", body)


class IllustrationTests(TestCase):
    def test_an_illustration_that_is_not_there_is_refused_on_save(self):
        """{% static %} raises for a name it has never hashed, and the share
        card goes through it, so the name is checked once here."""
        post = Post(
            title="A post", slug="a-post", excerpt="…",
            published_on=date(2026, 11, 12), hero_illustration="not-an-illustration",
        )
        with self.assertRaises(ValidationError):
            post.clean()

    def test_a_post_with_no_illustration_falls_back_to_the_sites_own(self):
        post = Post(
            title="A post", slug="a-post", excerpt="…",
            published_on=date(2026, 11, 12), hero_illustration="",
        )
        post.clean()
        self.assertEqual(post.og_image, "img/illustrations/dawn-paddy-1280.jpg")
        self.assertEqual(post.hero.src, "")
