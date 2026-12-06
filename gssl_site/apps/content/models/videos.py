"""
The two videos the site plays with sound: Meet GSSL (the button on the home
and About pages) and the Solar MRV platform (on Rooftop Solar MRV).

Each comes in a landscape cut for computers and a portrait cut for phones,
at two sizes, with a poster and captions. The set that ships with the site
is in static/video/<key>/; uploading here replaces it.
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.templatetags.static import static

from ..videos import SHIPPED, PosterValidator, VideoSlotValidator, validate_captions


def _video(slot, label, help_text):
    return models.FileField(
        label, upload_to="videos/", blank=True,
        validators=[VideoSlotValidator(slot)], help_text=help_text,
    )


class Video(models.Model):
    MEET_GSSL = "meet-gssl"
    SOLAR_MRV = "solar-mrv"
    KEY_CHOICES = [(MEET_GSSL, "Meet GSSL"), (SOLAR_MRV, "Solar MRV platform")]

    key = models.SlugField(max_length=40, unique=True, choices=KEY_CHOICES, editable=False)
    title = models.CharField(
        max_length=120,
        help_text="The video's name, read out by screen readers and shown in the console.",
    )

    web_1080 = _video(
        "web_1080", "computers: 1080p",
        "16:9 MP4 (H.264), up to 1920 × 1080 and 40 MB, at most three minutes, "
        "exported with fast start. The main file for computers.",
    )
    web_720 = _video(
        "web_720", "computers: 720p",
        "16:9 MP4, up to 1280 × 720 and 20 MB. For small screens and slow "
        "connections; left empty, they get the 1080p file.",
    )
    mobile_1080 = _video(
        "mobile_1080", "phones: 1080 × 1920",
        "9:16 MP4, up to 1080 × 1920 and 40 MB. Left empty, phones play the "
        "computer video.",
    )
    mobile_720 = _video(
        "mobile_720", "phones: 720 × 1280",
        "9:16 MP4, up to 720 × 1280 and 20 MB. For phones on slow connections.",
    )
    poster_web = models.ImageField(
        "poster for computers", upload_to="videos/", blank=True,
        validators=[PosterValidator("web")],
        help_text="The frame shown before play: 16:9, jpg or webp, up to 500 KB.",
    )
    poster_mobile = models.ImageField(
        "poster for phones", upload_to="videos/", blank=True,
        validators=[PosterValidator("mobile")],
        help_text="9:16, jpg or webp, up to 600 KB.",
    )
    captions = models.FileField(
        "captions", upload_to="videos/", blank=True, validators=[validate_captions],
        help_text="WebVTT (.vtt), for screen readers and search. If the captions "
                  "are burnt into the video they are still worth adding.",
    )
    captions_mobile = models.FileField(
        "captions for phones", upload_to="videos/", blank=True, validators=[validate_captions],
        help_text="Only if the phone video's captions are timed differently.",
    )

    class Meta:
        ordering = ["pk"]

    def __str__(self) -> str:
        return self.title

    WEB = ("web_1080", "web_720")
    MOBILE = ("mobile_1080", "mobile_720")

    @property
    def uploaded(self) -> bool:
        return any(getattr(self, slot) for slot in self.WEB + self.MOBILE)

    def clean(self):
        # Uploads replace the shipped set as a whole, so a half-filled set
        # would mix the new film with the old one's poster.
        if not self.uploaded:
            return
        errors = {}
        if not any(getattr(self, slot) for slot in self.WEB):
            errors["web_1080"] = "Add a video for computers as well."
        if not self.poster_web:
            errors["poster_web"] = "Add a poster for the computer video."
        if any(getattr(self, slot) for slot in self.MOBILE) and not self.poster_mobile:
            errors["poster_mobile"] = "Add a poster for the phone video."
        if errors:
            raise ValidationError(errors)

    def sources(self) -> dict:
        return sources_for(self.key, self)


def sources_for(key: str, video: "Video | None" = None) -> dict:
    """
    The URLs the player needs. The shipped set unless videos have been
    uploaded; then only the uploads, each missing size or shape falling back
    to the nearest one there is.
    """
    if video is None or not video.uploaded:
        return {slot: static(f"video/{key}/{path}") for slot, path in SHIPPED[key].items()}

    def url(field):
        f = getattr(video, field)
        return f.url if f else ""

    web_1080 = url("web_1080") or url("web_720")
    web_720 = url("web_720") or web_1080
    mobile_1080 = url("mobile_1080") or url("mobile_720")
    mobile_720 = url("mobile_720") or mobile_1080
    poster_web = url("poster_web")
    captions = url("captions")
    return {
        "web_1080": web_1080,
        "web_720": web_720,
        "mobile_1080": mobile_1080 or web_1080,
        "mobile_720": mobile_720 or web_720,
        "poster_web": poster_web,
        "poster_mobile": (url("poster_mobile") if mobile_1080 else "") or poster_web,
        "captions": captions,
        "captions_mobile": (url("captions_mobile") if mobile_1080 else "") or captions,
    }
