"""
The gallery: albums and the photographs in them.

Two pages, both driven from here. ``gallery.html`` lists the albums as cards;
each card opens an album's own page at ``/gallery/<slug>/``.

**The photo count is never stored.** The card says "9 photos" and the album
page's badge says the same, and both count the rows -- there is a test from
before this phase that compares the two, because a hand-kept count is a claim
about how much work was done and the one number nobody remembers to change.

**A photograph is a base name plus the widths that exist for it.** The design
build hand-wrote nine `<picture>` elements with a different set of renditions
in each (``gallery-6`` has a 1200 as well; ``gallery-9`` is one tall 573 and
nothing else), so the widths have to be part of the row rather than assumed.
``apps.content.photos`` turns the two into the markup and drops any rendition
whose file is missing, so a mistyped name leaves a gap rather than a 500. This
generalises ``Project.photo_has_large``, which is the same idea with one
boolean instead of a list.

The album's standfirst is a plain text field and deliberately does **not**
run the limited-HTML validator. In the console that validator is what marks a
field for the rich-text editor, and the editor writes ``<p>…</p>``; a template
that prints the field as text -- which is what ``<p class="lead">`` wants --
would then show the tags to visitors. Several standfirsts wired in Phase 5
carry that mismatch; this one does not add to it. See HANDOFF.md.

A photograph can also be **uploaded**, which is the other half of this: the
nine the design build ships are static files with renditions, and anything
Green Spark adds from now on is one file in ``MEDIA_ROOT``. An upload has no
renditions -- generating a set is the plan's ``MediaImage`` and is still to
come -- so it is scaled down to ``UPLOAD_IMAGE_MAX_EDGE`` on the way in and
served at that one size. Which of the two a row uses is decided per row: an
upload wins, then a static name, and the markup carries a ``srcset`` only when
there is more than one file to offer.
"""

from django.core.exceptions import ValidationError
from django.db import models

from .. import photos


WIDTHS_WANTED = (
    "Name the widths of this photo that exist, separated by commas — for "
    "example “600, 1600”."
)
PHOTO_WANTED = (
    "Upload a photograph, or name one that ships with the site."
)


def validate_widths(value: str) -> None:
    """A comma-separated list of pixel widths, and nothing else."""
    if value and not photos.parse_widths(value):
        raise ValidationError(WIDTHS_WANTED)


class Album(models.Model):
    """One album: a card on the gallery page and a page of its own."""

    title = models.CharField(max_length=160)
    slug = models.SlugField(
        max_length=80, unique=True,
        help_text="The last part of the album's web address, e.g. "
                  "“green-ics-in-the-field”. Changing it changes the link.",
    )
    lead = models.TextField(
        "standfirst", blank=True,
        help_text="The sentence under the album's heading on its own page. Plain "
                  "text: the page prints it as typed.",
    )
    meta_description = models.TextField(
        "search description", blank=True, max_length=400,
        help_text="One sentence, about 160 characters, shown under the title in "
                  "search results.",
    )
    year = models.CharField(
        max_length=9, blank=True,
        help_text="Shown before the photo count on the card, e.g. “2025”. Leave "
                  "empty for an album that is added to over time.",
    )

    cover_upload = models.ImageField(
        "cover photograph", upload_to="gallery/covers/%Y/%m", blank=True,
        validators=[photos.validate_upload],
        help_text="The picture on the album's card. Leave it empty and the card uses "
                  "the album's first photograph.",
    )
    cover_photo = models.CharField(
        "cover photo that ships with the site", max_length=80, blank=True,
        help_text="Instead of an upload: the photo's base name under img/photos, "
                  "without the size or the extension — e.g. “ics-phase-2”.",
    )
    cover_widths = models.CharField(
        "cover photo widths", max_length=60, blank=True, default="480,960,1600",
        help_text="Only for a photo that ships with the site: the sizes of it that "
                  "exist, separated by commas. The card uses the 960 one.",
        validators=[validate_widths],
    )

    published = models.BooleanField(
        "on the site", default=False,
        help_text="Off until the album is ready: an unpublished album is not listed "
                  "and its page answers “page not found”.",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]

    def __str__(self) -> str:
        return self.title

    # --- the photographs ---

    @property
    def visible_images(self) -> list["AlbumImage"]:
        """
        The photographs the page can actually show.

        A row whose file is missing is left out rather than rendered as a
        broken tile — see the module docstring. The count below counts these,
        not the rows, so the badge and the grid cannot disagree.
        """
        return [image for image in self.images.all() if image.src]

    @property
    def photo_count(self) -> int:
        """Counted, never stored. See the module docstring."""
        return len(self.visible_images)

    # --- the cover, as the card needs it ---

    @property
    def cover_width_list(self) -> list[int]:
        return photos.parse_widths(self.cover_widths)

    @property
    def first_photo(self) -> "AlbumImage | None":
        """What the card falls back to when no cover has been chosen."""
        images = self.visible_images
        return images[0] if images else None

    @property
    def cover_src(self) -> str:
        """
        The file the card's ``<img>`` points at: the upload, or the 960
        rendition of the named photo -- which is what the design build used --
        or the album's first photograph.
        """
        if self.cover_upload:
            return self.cover_upload.url
        widths = self.cover_width_list
        if self.cover_photo and widths:
            width = 960 if 960 in widths else widths[-1]
            return photos.rendition(self.cover_photo, width)
        first = self.first_photo
        return first.src if first else ""

    @property
    def cover_srcset(self) -> str:
        if self.cover_upload:
            return ""
        if self.cover_photo:
            return photos.srcset(self.cover_photo, self.cover_width_list)
        first = self.first_photo
        return first.srcset if first else ""

    @property
    def cover_webp_srcset(self) -> str:
        if self.cover_upload:
            return ""
        if self.cover_photo:
            return photos.srcset(self.cover_photo, self.cover_width_list, "webp")
        first = self.first_photo
        return first.webp_srcset if first else ""


class AlbumImage(models.Model):
    """One photograph in an album."""

    album = models.ForeignKey(Album, on_delete=models.CASCADE, related_name="images")
    upload = models.ImageField(
        "photograph", upload_to="gallery/%Y/%m", blank=True,
        validators=[photos.validate_upload],
        help_text="jpg, png or webp, up to 10 MB. Anything larger than 1600 pixels "
                  "is scaled down when it is saved, so the page stays quick.",
    )
    photo = models.CharField(
        "photo that ships with the site", max_length=80, blank=True,
        help_text="Instead of an upload: the photo's base name under img/photos, "
                  "without the size or the extension — e.g. “gallery-1”.",
    )
    widths = models.CharField(
        max_length=60, blank=True, default="600,1600",
        help_text="Only for a photo that ships with the site: the sizes of it that "
                  "exist, separated by commas. The grid shows the smallest and the "
                  "lightbox opens the largest.",
        validators=[validate_widths],
    )
    alt = models.CharField(
        "alt text", max_length=250,
        help_text="What the photograph shows, for someone who cannot see it.",
    )
    caption = models.CharField(
        max_length=250, blank=True,
        help_text="Shown under the photograph in the lightbox. Left empty it uses the "
                  "alt text, which is right unless the caption needs to say more.",
    )
    width = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Filled in from the file when the row is saved. Left empty the "
                  "photo still shows, but the page shifts as it loads.",
    )
    height = models.PositiveIntegerField(null=True, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = "photograph"
        verbose_name_plural = "photographs"

    def __str__(self) -> str:
        return self.alt or self.photo

    def clean(self):
        """One of the two ways of naming a photograph, not neither."""
        if not self.upload and not self.photo:
            raise ValidationError({"upload": PHOTO_WANTED})
        if not self.upload and not photos.parse_widths(self.widths):
            raise ValidationError({"widths": WIDTHS_WANTED})

    def save(self, *args, **kwargs):
        """
        Measure the file rather than ask an editor for its pixel size.

        ``width`` and ``height`` are what stop the grid jumping about while it
        loads, and nobody knows a photo's size off the top of their head. If
        the file cannot be read they stay empty and the markup goes out without
        them.

        An upload is measured after it is written, because that is when there
        is a file to measure, and scaled down first if it is bigger than the
        gallery has any use for.
        """
        if not self.upload and not (self.width and self.height):
            widths = photos.parse_widths(self.widths)
            measured = photos.measure(self.photo, widths[0]) if widths else None
            if measured:
                self.width, self.height = measured
        super().save(*args, **kwargs)

        if not self.upload:
            return
        try:
            path = self.upload.path
        except (NotImplementedError, ValueError):
            return
        size = photos.shrink(path)
        if size and (self.width, self.height) != size:
            self.width, self.height = size
            super().save(update_fields=["width", "height"])

    # --- the renditions, as the grid needs them ---

    @property
    def width_list(self) -> list[int]:
        return photos.parse_widths(self.widths)

    @property
    def src(self) -> str:
        """The smallest rendition: what the grid loads."""
        if self.upload:
            return self.upload.url
        widths = self.width_list
        return photos.rendition(self.photo, widths[0]) if widths else ""

    @property
    def largest(self) -> str:
        """The biggest rendition: what the lightbox opens."""
        if self.upload:
            return self.upload.url
        widths = self.width_list
        return photos.rendition(self.photo, widths[-1]) if widths else ""

    @property
    def srcset(self) -> str:
        """
        Empty for an upload: there is one file, and a ``srcset`` naming it once
        tells the browser nothing it does not already know.
        """
        if self.upload:
            return ""
        return photos.srcset(self.photo, self.width_list)

    @property
    def webp_srcset(self) -> str:
        if self.upload:
            return ""
        return photos.srcset(self.photo, self.width_list, "webp")

    @property
    def lightbox_caption(self) -> str:
        return self.caption or self.alt
