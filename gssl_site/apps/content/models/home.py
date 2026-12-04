"""
The home page's own content: how Green Spark describes its approach, the
impact figures, and the districts on the map.

Nothing here stores a reveal delay or a card number. Those follow from the
order the rows are in — first card open, cards numbered 01, 02, 03, every
third one staggered — so the template works them out and an editor cannot get
them out of step by reordering.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.functional import cached_property
from django.templatetags.static import static

from .. import photos

from ..richtext import validate as validate_inline

from ..icons import CHOICES as ICON_CHOICES
from ..icons import IconMixin
from .base import Singleton


class ApproachItem(IconMixin, models.Model):
    """
    A point about how Green Spark works.

    Three shapes, one model, because they are the same thing said three times:
    the expanding cards under “Why Green Spark” and the plain cards under
    “A holistic approach” on the home page, and the cards under “Our approach”
    on About Us — which are the only ones that carry an icon.
    """

    HIGHLIGHT = "highlight"
    ATTRIBUTE = "attribute"
    ABOUT = "about"
    KIND_CHOICES = [
        (HIGHLIGHT, "Home — “Why Green Spark” expanding card"),
        (ATTRIBUTE, "Home — “A holistic approach” plain card"),
        (ABOUT, "About Us — “Our approach” card with an icon"),
    ]

    kind = models.CharField(max_length=20, choices=KIND_CHOICES, db_index=True)
    icon = models.CharField(
        max_length=40, blank=True, choices=ICON_CHOICES,
        help_text="Shown only on the About Us cards. The home page's cards have no icon.",
    )
    title = models.CharField(max_length=160)
    body = models.TextField(validators=[validate_inline])
    link_label = models.CharField(
        max_length=80, blank=True,
        help_text="Leave empty for no link.",
    )
    link_route = models.SlugField(
        "link target", max_length=60, blank=True,
        help_text="The route name of the page this points at, e.g. programme_rooftop_solar.",
    )
    link_fragment = models.CharField(
        max_length=60, blank=True,
        help_text="An anchor on that page, e.g. #approach. Include the #.",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]

    def __str__(self) -> str:
        return self.title

    @property
    def route(self) -> str:
        return f"website:{self.link_route}" if self.link_route else ""


class Counter(models.Model):
    """
    One impact figure.

    A figure is not shown until someone ticks ``published``, and it carries the
    date it was true. The design build's README is explicit that the current
    numbers are Green Spark's to approve before they appear as fact.
    """

    label = models.CharField(max_length=120)
    display = models.CharField(
        "as written", max_length=40,
        help_text="Exactly as it should read, e.g. “20,000+”. Use an em dash for a figure "
                  "that is not measured yet.",
    )
    count = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="The number the counter animates up to. Leave empty for a figure that has none.",
    )
    suffix = models.CharField(max_length=8, blank=True, help_text="e.g. “+”.")
    estimated = models.BooleanField(
        default=False, help_text="Adds the “Estimated” badge.",
    )
    note = models.CharField(max_length=160, blank=True)
    as_of = models.DateField(
        "true as of", null=True, blank=True,
        help_text="The date this figure was measured.",
    )
    published = models.BooleanField(
        "approved for the site", default=False,
        help_text="Off until Green Spark has approved the figure.",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]

    def __str__(self) -> str:
        return f"{self.display} {self.label}"

    @property
    def is_pending(self) -> bool:
        """No number to count up to yet, so the page says so instead."""
        return self.count is None


class District(models.Model):
    """A district highlighted on the Bangladesh map."""

    name = models.CharField(max_length=80, unique=True)
    division = models.CharField(
        max_length=80,
        help_text="Shown under the name, e.g. “Dhaka division” or “Operations base”.",
    )
    is_base = models.BooleanField("operations base", default=False)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


# The video that ships with the site, as it was encoded for it: two shapes,
# two sizes each, largest first, and in each size AV1 (smallest) then H.264
# (plays everywhere). video-hero.js gives each visitor one of these files.
HERO_DIR = "video/hero/"
HERO_VIDEO = {
    "wide": [
        (1920, 1080, [
            ("gs-hero-w1080-av1.mp4", 'video/mp4; codecs="av01.0.08M.08"', 1691837),
            ("gs-hero-w1080-h264.mp4", 'video/mp4; codecs="avc1.640028"', 2519827),
        ]),
        (1280, 720, [
            ("gs-hero-w720-av1.mp4", 'video/mp4; codecs="av01.0.05M.08"', 967724),
            ("gs-hero-w720-h264.mp4", 'video/mp4; codecs="avc1.64001f"', 1309922),
        ]),
    ],
    "tall": [
        (720, 1280, [
            ("gs-hero-t720-av1.mp4", 'video/mp4; codecs="av01.0.05M.08"', 993442),
            ("gs-hero-t720-h264.mp4", 'video/mp4; codecs="avc1.64001f"', 1438075),
        ]),
        (540, 960, [
            ("gs-hero-t540-av1.mp4", 'video/mp4; codecs="av01.0.04M.08"', 658029),
            ("gs-hero-t540-h264.mp4", 'video/mp4; codecs="avc1.64001f"', 915820),
        ]),
    ],
}


def validate_video(uploaded) -> None:
    """Refuse a hero video the browser would not play, by name and by size."""
    name = getattr(uploaded, "name", "") or ""
    suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if suffix not in settings.UPLOAD_VIDEO_EXTENSIONS:
        raise ValidationError(
            f"The video has to be an mp4 or a webm file. “{name}” is not."
        )
    size = getattr(uploaded, "size", 0) or 0
    limit = settings.UPLOAD_VIDEO_MAX_BYTES
    if size > limit:
        raise ValidationError(
            f"That video is {size / 1024 / 1024:.1f} MB and the limit is "
            f"{limit / 1024 / 1024:.0f} MB. Export it shorter or smaller and try again."
        )


class HomePage(Singleton):
    """
    The home page's hero: the wording, and which video plays behind it.

    Every default below is the text the template carried, so a fresh database
    renders the page exactly as it rendered before — which is what the golden
    HTML test checks.

    The video behind it is the set in static/video/hero/ (HERO_VIDEO above)
    until somebody uploads one in the console: a landscape video and its still
    for computers, and optionally a portrait pair for phones.
    """

    heading = models.CharField(
        "page heading", max_length=250,
        default="Green Spark Solutions Australia: carbon projects and clean energy "
                "for communities in Bangladesh, Nepal and Cambodia",
        help_text="The page's real <h1>. It is read by search engines and screen "
                  "readers but not shown, so it can be fuller than the headline.",
    )
    welcome_tag = models.CharField(max_length=40, default="Welcome")
    welcome_text = models.CharField(
        max_length=120, default="to Green Spark Solutions",
    )
    title = models.CharField(
        "headline", max_length=160, default="Climate impact, measured and verified.",
    )
    lead = models.TextField(
        default="Green Spark aggregates rooftop solar, clean cooking and safe water "
                "into verified carbon programmes that buyers and investors can trust.",
        help_text="Two lines at most: it sits over the video and competes with it.",
        validators=[validate_inline],
    )
    meet_label = models.CharField(
        "video button", max_length=60, default="Meet GSSL",
        help_text="Opens the introduction video.",
    )
    scroll_label = models.CharField(max_length=40, default="Scroll")
    pause_label = models.CharField(
        max_length=80, default="Pause background video",
        help_text="Read out by screen readers; not shown on the page.",
    )
    hero_video_wide = models.FileField(
        "video for computers", upload_to="hero/", blank=True,
        validators=[validate_video],
        help_text="Landscape, 16:9, mp4 (H.264) or webm, up to 25 MB. A short loop "
                  "with no sound works best. Leave empty for the video that ships "
                  "with the site.",
    )
    hero_poster_wide = models.ImageField(
        "still for computers", upload_to="hero/", blank=True,
        validators=[photos.validate_upload],
        help_text="A frame from the landscape video, shown while it loads and to "
                  "visitors who have motion turned off. jpg, png or webp.",
    )
    hero_video_tall = models.FileField(
        "video for phones", upload_to="hero/", blank=True,
        validators=[validate_video],
        help_text="Portrait, 9:16, mp4 (H.264) or webm, up to 25 MB. Left empty, "
                  "phones show the landscape video, cropped to fit.",
    )
    hero_poster_tall = models.ImageField(
        "still for phones", upload_to="hero/", blank=True,
        validators=[photos.validate_upload],
        help_text="A frame from the portrait video. jpg, png or webp.",
    )

    class Meta:
        verbose_name = "home page"
        verbose_name_plural = "home page"

    def __str__(self) -> str:
        return self.title

    def clean(self):
        # A video without its still would open on the old picture and then
        # cut to different footage, and visitors with motion off would never
        # see the new one at all.
        errors = {}
        if self.hero_video_wide and not self.hero_poster_wide:
            errors["hero_poster_wide"] = "Add a still from the landscape video as well."
        if self.hero_video_tall and not self.hero_poster_tall:
            errors["hero_poster_tall"] = "Add a still from the portrait video as well."
        if errors:
            raise ValidationError(errors)

    @cached_property
    def hero_media(self) -> dict:
        """
        Everything the hero needs, per shape: the still, and the videos
        video-hero.js chooses from. An upload replaces the video that ships
        with the site; phones with no upload of their own follow the computer's.
        """
        wide = (self.hero_video_wide, self.hero_poster_wide)
        tall = (self.hero_video_tall, self.hero_poster_tall)
        if wide[0] and not tall[0]:
            tall = wide

        video = {
            shape: [
                {"w": w, "h": h, "files": [
                    {"src": static(HERO_DIR + name), "type": kind, "bitrate": rate}
                    for name, kind, rate in files
                ]}
                for w, h, files in rungs
            ]
            for shape, rungs in HERO_VIDEO.items()
        }
        for shape, (upload, _) in (("wide", wide), ("tall", tall)):
            if upload:
                video[shape] = [{"w": 1920, "h": 1080, "files": [
                    {"src": upload.url, "type": _video_type(upload.name)},
                ]}]

        def still(upload, default_srcset, default_type):
            if upload:
                return {"srcset": upload.url, "type": _image_type(upload.name)}
            return {"srcset": default_srcset, "type": default_type}

        return {
            "wide": still(
                wide[1],
                f"{static(HERO_DIR + 'gs-hero-poster-1280.webp')} 1280w, "
                f"{static(HERO_DIR + 'gs-hero-poster-1920.webp')} 1920w",
                "image/webp",
            ),
            "tall": still(tall[1], static(HERO_DIR + "gs-hero-poster-tall.webp"), "image/webp"),
            "fallback": wide[1].url if wide[1] else static(HERO_DIR + "gs-hero-poster-1280.jpg"),
            "video": video,
        }


def _video_type(name: str) -> str:
    return "video/webm" if name.lower().endswith(".webm") else "video/mp4"


def _image_type(name: str) -> str:
    return "image/webp" if name.lower().endswith(".webp") else ""
