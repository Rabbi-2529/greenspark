"""
Tests for the gallery.

Three things here are worth a test rather than an eye:

* **The photo count is derived.** Add a photograph and both pages say so, with
  nobody editing a number. ``apps.website.tests`` holds the test that the two
  pages and the rows agree; these hold the behaviour underneath it.
* **A photograph whose file is missing must not take the page down.** Under
  production's hashed static files ``{% static %}`` raises for a name that is
  not in the manifest, so an editable photo name is one typo away from a 500 —
  which is why the URLs are resolved through ``apps.content.photos``.
* **The design build's five invented albums were never seeded.** Their titles,
  years and photo counts were made up and every card opened the same album.
"""

from unittest import mock

from django.test import TestCase
from django.urls import reverse

from apps.content.models import Album, AlbumImage, Page
from apps.content.models.pages import OFFLINE, UNLISTED

from . import photos

# What ManifestStaticFilesStorage does with a name it has never hashed. Patched
# in rather than switched on: with the real manifest storage every {% static %}
# on the page raises, including the stylesheet, so the test would prove nothing
# about the gallery.
def missing_file():
    return mock.patch(
        "apps.content.photos.static",
        side_effect=ValueError("Missing staticfiles manifest entry for 'x'"),
    )


class SeedTests(TestCase):
    def test_the_gallery_ships_with_the_one_real_album(self):
        """
        The design build showed six albums. Five were invented — "Community
        cooking demonstration, Shibalaya", "Local stakeholder consultation,
        Phase 2", "Field officer training", "Monitoring visits" and "Stove
        production with local makers" — with invented years and photo counts,
        and every one of their cards opened this album. README §11 lists them
        as sample data to replace before launch, so the seed carries the one
        album that is real.
        """
        self.assertEqual(
            list(Album.objects.values_list("slug", flat=True)),
            ["green-ics-in-the-field"],
        )

    def test_the_album_carries_its_nine_photographs_in_order(self):
        album = Album.objects.get(slug="green-ics-in-the-field")
        self.assertTrue(album.published)
        self.assertEqual(
            [image.photo for image in album.images.all()],
            [f"gallery-{n}" for n in range(1, 10)],
        )
        self.assertEqual(album.photo_count, 9)

    def test_the_odd_renditions_are_recorded_rather_than_assumed(self):
        """
        ``gallery-6`` has a 1200 as well as a 600 and a 1600; ``gallery-9`` is
        one tall 573 and nothing else. Assuming every photo has the same set
        would point the browser at four files that do not exist.
        """
        images = {i.photo: i for i in AlbumImage.objects.all()}
        self.assertEqual(images["gallery-6"].width_list, [600, 1200, 1600])
        self.assertEqual(images["gallery-9"].width_list, [573])
        self.assertEqual(images["gallery-9"].src, images["gallery-9"].largest)


class CountTests(TestCase):
    """The count follows the photographs."""

    def setUp(self):
        self.album = Album.objects.get(slug="green-ics-in-the-field")

    def body(self, url: str) -> str:
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_adding_a_photograph_changes_both_pages(self):
        AlbumImage.objects.create(
            album=self.album, photo="gallery-2", widths="600,1600",
            alt="One more household visit.", sort_order=99,
        )
        self.assertIn("10 photos", self.body(reverse("website:gallery")))
        self.assertIn(
            "10 photos",
            self.body(reverse("website:gallery_album", args=[self.album.slug])),
        )

    def test_an_empty_album_says_so_rather_than_breaking(self):
        empty = Album.objects.create(
            title="Nothing in here yet", slug="nothing-yet",
            cover_photo="ics-phase-2", published=True, sort_order=99,
        )
        self.assertIn("0 photos", self.body(reverse("website:gallery")))
        self.assertEqual(
            self.client.get(reverse("website:gallery_album", args=[empty.slug])).status_code,
            200,
        )


class PublishingTests(TestCase):
    def test_an_unpublished_album_is_not_listed_and_its_page_is_404(self):
        draft = Album.objects.create(
            title="Draft album", slug="draft-album", cover_photo="ics-phase-2",
            published=False, sort_order=99,
        )
        body = self.client.get(reverse("website:gallery")).content.decode()
        self.assertNotIn("Draft album", body)
        self.assertEqual(
            self.client.get(reverse("website:gallery_album", args=[draft.slug])).status_code,
            404,
        )

    def test_an_album_that_does_not_exist_is_404(self):
        self.assertEqual(self.client.get("/gallery/no-such-album/").status_code, 404)

    def test_taking_the_album_page_offline_takes_every_album_down(self):
        """Every album is the one template, so the site map's row for it is the
        switch for all of them."""
        url = reverse("website:gallery_album", args=["green-ics-in-the-field"])
        self.assertEqual(self.client.get(url).status_code, 200)
        Page.objects.filter(name="gallery_album").update(status=OFFLINE)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_unlisting_the_album_page_marks_it_noindex(self):
        url = reverse("website:gallery_album", args=["green-ics-in-the-field"])
        Page.objects.filter(name="gallery_album").update(status=UNLISTED)
        self.assertIn(
            '<meta name="robots" content="noindex">',
            self.client.get(url).content.decode(),
        )

    def test_either_band_can_be_hidden_without_breaking_the_page(self):
        """
        ``apps.content.tests`` walks every page in the route map and hides each
        of its bands; the album page is not in the route map, so it is walked
        here instead.
        """
        url = reverse("website:gallery_album", args=["green-ics-in-the-field"])
        from apps.content.models import Section
        for key in ("page_hero", "photos"):
            with self.subTest(section=key):
                Section.objects.filter(page__name="gallery_album", key=key).update(visible=False)
                try:
                    self.assertEqual(self.client.get(url).status_code, 200)
                finally:
                    Section.objects.filter(page__name="gallery_album", key=key).update(visible=True)


class MissingFileTests(TestCase):
    """A photo name with a typo in it leaves a gap, not a stack trace."""

    def test_a_name_that_is_not_in_the_manifest_resolves_to_nothing(self):
        with missing_file():
            self.assertEqual(photos.static_url("img/photos/not-a-photo-600.jpg"), "")
            self.assertEqual(photos.rendition("not-a-photo", 600), "")
            self.assertEqual(photos.srcset("not-a-photo", [600, 1600]), "")

    def test_the_album_page_still_renders_and_shows_no_broken_tiles(self):
        album = Album.objects.get(slug="green-ics-in-the-field")
        url = reverse("website:gallery_album", args=[album.slug])
        with missing_file():
            response = self.client.get(url)
            body = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('class="gallery-grid__item"', body)
        self.assertNotIn('data-lightbox="album"', body)
        # And the badge counts what is on the page rather than the rows.
        self.assertIn("0 photos", body)

    def test_the_gallery_page_still_renders_without_its_cover_photos(self):
        with missing_file():
            response = self.client.get(reverse("website:gallery"))
            body = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertIn("Green ICS in the field", body)
        # The card keeps its shape: the stack's third tile is simply empty.
        self.assertIn(
            '<div class="album-card__stack"><div></div><div></div><div></div>', body,
        )

    def test_a_rendition_that_is_missing_is_left_out_of_the_srcset(self):
        """The widths are a claim about what is on disk; a wrong one must not
        send the browser after a 404."""
        def only_573(path):
            if path.endswith("-573.jpg"):
                return "/static/" + path
            raise ValueError("Missing staticfiles manifest entry")

        with mock.patch("apps.content.photos.static", side_effect=only_573):
            self.assertEqual(
                photos.srcset("gallery-9", [573, 1600]),
                "/static/img/photos/gallery-9-573.jpg 573w",
            )


class MeasureTests(TestCase):
    """Nobody knows a photograph's pixel size off the top of their head."""

    def test_saving_a_row_fills_in_the_size_from_the_file(self):
        album = Album.objects.get(slug="green-ics-in-the-field")
        image = AlbumImage.objects.create(
            album=album, photo="gallery-2", widths="600,1600", alt="Measured.",
        )
        self.assertEqual((image.width, image.height), (600, 400))

    def test_a_size_that_was_typed_in_is_left_alone(self):
        album = Album.objects.get(slug="green-ics-in-the-field")
        image = AlbumImage.objects.create(
            album=album, photo="gallery-2", widths="600,1600", alt="Typed.",
            width=600, height=399,
        )
        self.assertEqual(image.height, 399)

    def test_a_file_that_is_not_there_leaves_the_size_empty(self):
        album = Album.objects.get(slug="green-ics-in-the-field")
        image = AlbumImage.objects.create(
            album=album, photo="not-a-photo", widths="600", alt="Missing.",
        )
        self.assertIsNone(image.width)
        self.assertIsNone(image.height)

    def test_the_markup_leaves_out_both_attributes_rather_than_guessing(self):
        album = Album.objects.get(slug="green-ics-in-the-field")
        album.images.all().delete()
        AlbumImage.objects.create(
            album=album, photo="gallery-2", widths="600,1600", alt="No size.",
            width=None, height=None,
        )
        AlbumImage.objects.filter(album=album).update(width=None, height=None)
        body = self.client.get(
            reverse("website:gallery_album", args=[album.slug])
        ).content.decode()
        self.assertNotIn('width=""', body)
        self.assertNotIn('height=""', body)
        self.assertIn('alt="No size."', body)
