"""
News & Insights.

The whole section answers 404 today, and this phase does not change that. Every
post the design build carried was invented -- five cards and a feature on the
listing, an article about rooftop solar MRV with a body to match, and three
"keep reading" cards (README §11 lists the section as sample data). **None of
it is seeded.** What is built here is the shape: a post, the four categories
the filter chips already name, and the body as headed sections. The section
comes back when Green Spark publishes a real post and sets the two pages live
in the console, which is a switch rather than a deploy.

What that means for the parity harness: ``news.html`` and ``news_article.html``
are OFFLINE, so they are not among the 26 pages it holds, and there is nothing
of theirs to keep byte-identical. The tests here hold the templates to the
design build's *markup* instead -- a post with known values renders the card
the design build drew -- which is the same idea one level down.

Three things in those templates were wrong and are fixed rather than carried
over, because no visitor has ever seen them:

* **The share buttons pointed at ``gssl.thingbd.com``**, the domain this site
  was built on. They are built from ``SITE_URL`` and the post's own address
  now, so they follow the site.
* **The reading time did not match the body.** "6 min read" sat above about
  two hundred words. It is counted from the words now.
* **``data-photo="rooftop-solar"`` on some cards and not others** was a
  leftover from the design build's photo-slot mechanism; nothing reads it.
"""

import math

from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone

from .. import photos
from ..publishing import Schedulable, SchedulableQuerySet
from ..richtext import ALLOWED_TAGS_HELP
from ..richtext import render as render_inline
from ..richtext import to_text
from ..richtext import validate as validate_inline

# Roughly what an adult reads in a minute of plain prose. The number only has
# to be honest to the nearest minute.
WORDS_A_MINUTE = 200


class PostCategory(models.Model):
    """
    One of the filter chips on the News page.

    These are the site's own four, not sample content: the chips are in the
    design build's markup and the key is what the filter matches on.
    """

    name = models.CharField(max_length=60, help_text="Shown on the card and the chip.")
    key = models.SlugField(
        max_length=30, unique=True,
        help_text="What the filter chip matches on, e.g. “updates”. Changing it "
                  "changes nothing a visitor sees; it has to match the chip.",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = "category"
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class PostQuerySet(SchedulableQuerySet):

    def live(self):
        return self.published().select_related("category")


class Post(Schedulable):
    """One article in News & Insights."""

    title = models.CharField(max_length=200)
    slug = models.SlugField(
        max_length=90, unique=True,
        help_text="The last part of the article's web address. Changing it breaks "
                  "any link anyone has shared.",
    )
    category = models.ForeignKey(
        PostCategory, null=True, blank=True, on_delete=models.PROTECT,
        related_name="posts",
    )
    excerpt = models.TextField(
        help_text="The sentence or two under the headline, on the card and at the "
                  "top of the article.",
    )
    author = models.CharField(
        max_length=120, default="the GSSL team",
        help_text="Shown as “By …”, so write it the way it reads after that.",
    )
    published_on = models.DateField(
        "published", help_text="The date on the article, and the order the list is in.",
    )

    upload = models.ImageField(
        "photograph", upload_to="news/%Y/%m", blank=True,
        validators=[photos.validate_upload],
        help_text="The picture on the card. jpg, png or webp, up to 10 MB; anything "
                  "larger than 1600 pixels is scaled down when it is saved.",
    )
    photo = models.CharField(
        "photo that ships with the site", max_length=80, blank=True,
        help_text="Instead of an upload: the photo's base name under img/photos.",
    )
    photo_widths = models.CharField(
        max_length=60, blank=True, default="480,960,1600",
        help_text="Only for a photo that ships with the site: the sizes of it that "
                  "exist, separated by commas.",
    )
    hero_illustration = models.CharField(
        max_length=80, blank=True, default="dawn-paddy",
        help_text="The illustration behind the headline on the article's own page, "
                  "from img/illustrations — e.g. “rooftop-city”. Left empty, the "
                  "page starts at the headline.",
    )

    featured = models.BooleanField(
        default=False,
        help_text="The one post across the top of the News page. The most recent "
                  "featured post wins, so there is never a fight about it.",
    )
    published = models.BooleanField(
        "on the site", default=False,
        help_text="Off until it is ready. The News section itself is offline until "
                  "the first real post is published — see Pages.",
    )
    publish_at = models.DateTimeField(
        "go live at", null=True, blank=True,
        help_text="Leave this empty and the switch above is all there is: on "
                  "means on the site. Set a date and time and it stays off "
                  "until then, and goes on by itself.",
    )

    objects = PostQuerySet.as_manager()

    class Meta:
        ordering = ["-published_on", "-pk"]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("website:news_article", args=[self.slug])

    def clean(self):
        """
        An illustration that is not there would take the page down.

        ``{% static %}`` raises under production's hashed files for a name it
        has never hashed, and the share-card image goes through it, so the
        name is checked once here rather than discovered by a visitor.
        """
        if self.hero_illustration and not photos.source_path(
            self.hero_illustration, 1280, ext="jpg", folder="img/illustrations"
        ):
            raise ValidationError({
                "hero_illustration": (
                    "There is no illustration by that name. They are the files in "
                    "img/illustrations, without the size — “dawn-paddy”, "
                    "“rooftop-city”, “leaves”, and so on."
                )
            })

    # --- the card's picture ---

    @property
    def picture(self) -> photos.Picture:
        return photos.picture(self.photo, self.photo_widths, self.upload, prefer=960)

    @property
    def hero(self) -> photos.Hero:
        return photos.illustration(self.hero_illustration)

    @property
    def og_image(self) -> str:
        """The picture a link to this article shows when it is shared."""
        if self.hero_illustration:
            return f"img/illustrations/{self.hero_illustration}-1280.jpg"
        # filter().first() rather than load(): rendering must not write a row.
        from .site import SiteSettings

        site = SiteSettings.objects.filter(pk=1).first() or SiteSettings()
        return site.default_og_image

    # --- what the chips filter on ---

    @property
    def category_name(self) -> str:
        return self.category.name if self.category else ""

    @property
    def filter_key(self) -> str:
        return self.category.key if self.category else ""

    # --- the body, and how long it takes to read ---

    @property
    def words(self) -> int:
        return sum(len(to_text(section.body).split()) for section in self.sections.all())

    @property
    def reading_minutes(self) -> int:
        """
        Counted from the words, never stored.

        The design build's numbers were invented and did not match their own
        bodies -- "6 min read" over two hundred words. A number above an
        article is a small promise, and it is one nobody remembers to update.
        """
        return max(1, math.ceil(self.words / WORDS_A_MINUTE))

    def related(self, count: int = 3) -> list["Post"]:
        """Other published posts, same category first, newest first."""
        others = list(
            Post.objects.published().exclude(pk=self.pk).select_related("category")
        )
        others.sort(key=lambda post: post.category_id != self.category_id)  # stable
        return others[:count]


class PostSection(models.Model):
    """
    One headed part of an article.

    The body is sections rather than one rich-text field, the way the privacy
    policy is: it keeps the heading out of the markup an editor types, so an
    article cannot arrive with an ``<h1>`` in the middle of it or a heading
    level that skips one.
    """

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="sections")
    heading = models.CharField(
        max_length=160, blank=True,
        help_text="Left empty for the paragraphs before the first heading.",
    )
    body = models.TextField(
        validators=[validate_inline],
        help_text="Paragraphs and lists. The tags allowed here are "
                  f"{ALLOWED_TAGS_HELP}; link to a page on this site with "
                  "href=&quot;route:enquire&quot; rather than a web address.",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = "article section"
        verbose_name_plural = "article sections"

    def __str__(self) -> str:
        return self.heading or to_text(self.body)[:60]

    # The one field on this model whose page prints it as markup rather than
    # as words. The console reads this to decide where the rich-text editor
    # belongs: a field that merely accepts <strong> through the limited-HTML
    # validator and is then printed escaped must not get one, or an editor
    # presses bold and the angle brackets come out on the website.
    MARKUP_FIELDS = ("body",)

    @property
    def body_html(self):
        return render_inline(self.body)
