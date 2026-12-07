"""
Events: the consultations, feedback rounds and briefings on /events/.

Green Spark develops carbon projects, and a local stakeholder consultation
notice is a Gold Standard compliance record. That shapes this model more than
anything about the markup does:

* **Nothing invented is seeded.** The three rows the seed migration carries are
  Green Spark's own notices, with the dates, venues and published dates the
  page already showed. The design build's six events -- a 2027 Manikganj
  consultation, a feedback round to January 2027, a partners' briefing, and
  three more -- were made up (README §11) and are not here.
* **The status is worked out from the dates, never stored.** "Upcoming",
  "Open for feedback", "Happening today" and "Closed" are a function of the
  event's own dates and today's date, and ``static/js/components/events.js``
  computes exactly the same four from the data attributes in the browser --
  its own comment asks Django to do the same server-side, which is what
  ``status_key`` is. A stored status is a second copy of the dates that goes
  stale on a day nobody is looking.

What is deliberately *not* here: the fields an event's own page would need --
a slug, the summary and body, the agenda, the "how to take part" cards. The
two detail templates still hold the design build's invented consultation, so
there is nothing real for those fields to carry, and a model for rows that
nothing renders is a worse thing to hand Green Spark than none (the same
reason Phase 5 dropped ``TeamMember``). They land with the first real
consultation, which is also the only thing that can supply the wording. See
CMS-PLAN.md §6 Phase 6.
"""

from urllib.parse import quote_plus

from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import formats, timezone
from django.utils.text import slugify

from .. import photos
from ..icons import CHOICES as ICON_CHOICES
from ..icons import IconMixin
from ..publishing import Schedulable, SchedulableQuerySet
from ..richtext import ALLOWED_TAGS_HELP
from ..richtext import render as render_inline
from ..richtext import validate as validate_inline

# The four states, as static/js/components/events.js names them. "today" draws
# in the "upcoming" colour, which is the one difference between the key and the
# class.
UPCOMING = "upcoming"
FEEDBACK = "feedback"
TODAY = "today"
CLOSED = "closed"

# Which of the two designs an event's page is drawn in. They are genuinely
# different pages, not a long and a short version of one: a consultation
# notice leads with an agenda and a venue, and a feedback round leads with
# how long is left to comment and how to do it.
CONSULTATION = "consultation"
FEEDBACK_ROUND = "feedback_round"

LAYOUT_CHOICES = [
    (CONSULTATION, "Consultation notice — agenda, venue, how to take part"),
    (FEEDBACK_ROUND, "Feedback round — time left to comment, and how"),
]

LAYOUTS = {
    CONSULTATION: "pages/event_page.html",
    FEEDBACK_ROUND: "pages/event_feedback_page.html",
}

LABELS = {
    UPCOMING: "Upcoming",
    FEEDBACK: "Open for feedback",
    TODAY: "Happening today",
    CLOSED: "Closed",
}


# How long an event's address may be before it is cut at a word. 70 keeps
# the district in all three of the notices Green Spark has published, which
# is the part that says which consultation this is.
LONGEST = 70


def address_from(title: str) -> str:
    """
    A readable address from a heading that may be a paragraph long.

    These titles are compliance headings -- "Local Stakeholder Consultations
    (online & physical) for Bagerhat, Bangladesh - Gold Standard Project
    Activity GREEN ICS BANGLADESH PART 2" -- and slugifying one whole gives a
    110-character address nobody can read, type or quote. So it is cut at the
    last whole word inside 60 characters, which keeps the part that says
    which event this is and drops the registry boilerplate that every one of
    them shares.
    """
    full = slugify(title)
    if not full:
        return "event"
    if len(full) <= LONGEST:
        return full
    cut = full[:LONGEST]
    # Cutting exactly on a hyphen already ended on a whole word; otherwise
    # drop the half word the cut made.
    if full[LONGEST] == "-":
        return cut
    return cut.rsplit("-", 1)[0] if "-" in cut else cut


class EventQuerySet(SchedulableQuerySet):
    pass


class Event(Schedulable):
    """One event on the Events page."""

    layout = models.CharField(
        "page layout", max_length=20,
        choices=LAYOUT_CHOICES, default=CONSULTATION,
        help_text="Which of the two event pages this one is drawn in. A "
                  "feedback round gets the page that counts down to the "
                  "closing date and says how to comment; everything else "
                  "gets the notice page with the agenda and the venue.",
    )
    kind = models.CharField(
        "type", max_length=90,
        help_text="The chip on the card, in Green Spark's own words — e.g. “Local "
                  "Stakeholder Consultation” or “Stakeholder Feedback Round”.",
    )
    title = models.CharField(
        max_length=300,
        help_text="The notice's own heading, in full. A consultation notice is a "
                  "compliance record, so it is written out rather than shortened.",
    )
    short_title = models.CharField(
        "short title", max_length=70, blank=True,
        help_text="The few words on the event's block on the Events page, "
                  "e.g. “Khagrachhari consultation”. Left empty, the block "
                  "uses the full title.",
    )
    slug = models.SlugField(
        "web address", max_length=120, unique=True, blank=True,
        help_text="The last part of this event's own address, made from the "
                  "title when you save. Change it only if you have to: "
                  "anyone who has shared a link to this page is relying on it.",
    )
    summary = models.TextField(
        "standfirst", blank=True,
        help_text="The sentence or two under the heading on the event's own "
                  "page. Left empty, the page goes straight from the heading "
                  "to the details.",
    )
    about = models.TextField(
        "about this event", blank=True, validators=[validate_inline],
        help_text="The main wording of the notice, in paragraphs. "
                  + ALLOWED_TAGS_HELP,
    )

    starts_on = models.DateField(
        "date", help_text="The day the event happens, or the day a round opens.",
    )
    start_time = models.TimeField(
        "time", null=True, blank=True,
        help_text="Shown after the date, e.g. “2:00 PM”. Leave empty for an event "
                  "with no set time, such as an open feedback round.",
    )
    ends_on = models.DateField(
        "last day", null=True, blank=True,
        help_text="Leave empty for a one-day event. A date here makes the card read "
                  "as a range.",
    )

    feedback_starts_on = models.DateField(
        "feedback opens", null=True, blank=True,
        help_text="Gold Standard keeps a project open to comment for at least 60 days "
                  "after the consultation. While today is inside this window the card "
                  "says “Open for feedback”.",
    )
    feedback_ends_on = models.DateField("feedback closes", null=True, blank=True)

    end_time = models.TimeField(
        "finishes", null=True, blank=True,
        help_text="Shown as a range with the time above, e.g. “10:00 – 13:30”. "
                  "Only on the event's own page.",
    )

    location = models.CharField(
        max_length=250, blank=True,
        help_text="The venue in full, or how else to take part — e.g. “Open round — by "
                  "email, WhatsApp or in person”.",
    )
    map_query = models.CharField(
        "map search", max_length=250, blank=True,
        help_text="What to search for on a map, if the venue can be found on "
                  "one — e.g. “Upazila Parishad, Manikganj Sadar”. Left empty, "
                  "the page shows the venue without a map link.",
    )
    language = models.CharField(
        max_length=120, blank=True,
        help_text="What the event is held in, e.g. “Bangla, with an English "
                  "summary”. Gold Standard expects a consultation to be in the "
                  "language the people affected actually speak.",
    )
    organiser = models.CharField(
        max_length=160, blank=True,
        help_text="Who is holding it. Left empty, the page says nothing about "
                  "an organiser rather than guessing at one.",
    )
    published_on = models.DateField(
        "notice published", null=True, blank=True,
        help_text="When the notice itself went out. Gold Standard asks for a "
                  "consultation to be announced in advance, so this is usually "
                  "earlier than the date above.",
    )
    notice_url = models.URLField(
        "notice elsewhere", max_length=300, blank=True,
        help_text="Only if the full notice is also published somewhere else — "
                  "a registry, a partner's site. This event already has a page "
                  "of its own, shown above, and that is what the card links to; "
                  "an address here is an extra link on that page, not a "
                  "replacement for it.",
    )

    published = models.BooleanField(
        "on the site", default=False,
        help_text="Off until the notice is Green Spark's own wording: an unpublished "
                  "event is not listed anywhere.",
    )
    publish_at = models.DateTimeField(
        "go live at", null=True, blank=True,
        help_text="Leave this empty and the switch above is all there is: on "
                  "means on the site. Set a date and time and it stays off "
                  "until then, and goes on by itself.",
    )

    objects = EventQuerySet.as_manager()

    class Meta:
        # The dates are the order -- newest first -- so a new event lands in
        # the right place without anyone dragging it there. No sort_order:
        # with a date on every row, a hand-kept order is a second copy of it
        # that goes wrong the first time somebody forgets. The published date
        # settles two events on one day, as it does for the two notices Green
        # Spark put out for 25 June 2025.
        ordering = ["-starts_on", "-published_on", "-pk"]


    MARKUP_FIELDS = ("about",)

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs):
        """
        Make the address from the title the first time, and then leave it.

        An address that followed the title would break every link anyone had
        shared the moment somebody fixed a typo in a heading -- and these are
        consultation notices, which is exactly the kind of link that gets
        shared and cited. So it is made once, from the title, and after that
        it is a field somebody has to change on purpose.
        """
        if not self.slug:
            self.slug = self.unique_slug(address_from(self.title))
        super().save(*args, **kwargs)

    def unique_slug(self, base: str) -> str:
        """``base``, or base-2, base-3 … if something already has it."""
        taken = Event.objects.exclude(pk=self.pk).values_list("slug", flat=True)
        taken = set(taken)
        if base not in taken:
            return base
        for n in range(2, 200):
            candidate = f"{base}-{n}"
            if candidate not in taken:
                return candidate
        raise ValueError(f"cannot find a free address starting {base!r}")

    def get_absolute_url(self) -> str:
        return reverse("website:event", args=[self.slug])

    @property
    def about_html(self):
        return render_inline(self.about)

    @property
    def agenda(self):
        """The agenda rows, in order. Empty is the normal case."""
        return list(self.agenda_items.all())

    @property
    def steps(self):
        """The "how to take part" cards. Empty is the normal case."""
        return list(self.take_part.all())

    @property
    def card_title(self) -> str:
        return self.short_title or self.title

    @property
    def deck(self):
        """The presentation's slides, in order. Prefetch ``slides``."""
        return list(self.slides.all())

    @property
    def cover(self):
        """The first slide: the picture on the block and behind the title."""
        deck = self.deck
        return deck[0] if deck else None

    @property
    def map_url(self) -> str:
        """A search on the venue, or "" when there is nothing to search for."""
        if not self.map_query:
            return ""
        return (
            "https://www.google.com/maps/search/?api=1&query="
            + quote_plus(self.map_query)
        )

    @property
    def meta_description(self) -> str:
        """
        One sentence for the search result and the share card.

        The standfirst if there is one, else the opening of the notice with
        its markup taken off, else the date and place -- which is the least
        this page can honestly say about itself.
        """
        from ..richtext import to_text

        if self.summary:
            words = self.summary
        elif self.about:
            words = to_text(self.about)
        else:
            where = f" in {self.location}" if self.location else ""
            # Django's own date formatting, not strftime: "%-d" is a GNU
            # extension and this has to render on Windows as well.
            when = formats.date_format(self.starts_on, "j F Y")
            return f"{self.kind} on {when}{where}."[:300]
        words = " ".join(words.split())
        return words if len(words) <= 300 else words[:297].rsplit(" ", 1)[0] + "…"

    @property
    def template_name(self) -> str:
        """The page this event is drawn in. The view asks for this."""
        return LAYOUTS.get(self.layout, LAYOUTS[CONSULTATION])

    @property
    def is_feedback_round(self) -> bool:
        return self.layout == FEEDBACK_ROUND

    @property
    def feedback_still_open(self) -> bool:
        """
        Whether there is still time to comment, so a countdown means
        something.

        Not the same as ``is_open_for_feedback``, which is "the window is
        current". A round that opens next month has not opened yet, and
        "closes in six weeks" is still a true and useful thing to show. What
        is useless is a counter reading 00:00:00:00 on a round that closed
        last year, which is what the page did before this.
        """
        return bool(
            self.feedback_ends_on and self.feedback_ends_on >= timezone.localdate()
        )

    @property
    def has_feedback_window(self) -> bool:
        return bool(self.feedback_starts_on or self.feedback_ends_on)

    # --- status, worked out from the dates ---

    def status_key(self, today=None) -> str:
        """
        Which of the four states this event is in, by the same rule as
        ``GS.eventStatus`` in static/js/components/events.js. Keep the two in
        step: the page is rendered with this one and corrected with that one,
        so a visitor on a cached page sees the badge change if they disagree.
        """
        today = today or timezone.localdate()
        opens, closes = self.feedback_starts_on, self.feedback_ends_on
        if opens and closes and opens <= today <= closes:
            return FEEDBACK
        if today < self.starts_on:
            return UPCOMING
        if self.starts_on <= today <= (self.ends_on or self.starts_on):
            return TODAY
        return CLOSED

    @property
    def status(self) -> str:
        return self.status_key()

    @property
    def status_label(self) -> str:
        return LABELS[self.status_key()]

    @property
    def badge_class(self) -> str:
        """"Happening today" draws in the upcoming colour; the JS agrees."""
        key = self.status_key()
        return f"badge--{UPCOMING if key == TODAY else key}"

    @property
    def is_open_for_feedback(self) -> bool:
        return self.status_key() == FEEDBACK

    # --- how the card reads the dates ---

    @property
    def is_range(self) -> bool:
        return bool(self.ends_on and self.ends_on != self.starts_on)


class EventAgendaItem(models.Model):
    """
    One row of an event's agenda: a time, what happens, and who is doing it.

    A table rather than a block of text because the design draws it as a
    timeline with the time on a rail, and because an agenda is the part of a
    consultation notice most likely to be edited the week before.

    **Nothing is seeded here.** The design build's agenda -- six rows for a
    consultation in Manikganj in January 2027 -- is invented, and a fabricated
    Gold Standard consultation notice is the one thing this must not ship.
    Green Spark fill these in for a real event, and the page leaves the
    section out entirely until they do.
    """

    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="agenda_items",
    )
    at = models.TimeField(
        "time", null=True, blank=True,
        help_text="When this part starts. Left empty, the row shows without a "
                  "time, which suits “throughout the day”.",
    )
    title = models.CharField(
        max_length=200, help_text="What happens, in a few words.",
    )
    detail = models.CharField(
        max_length=300, blank=True,
        help_text="The line under it — who is speaking, or what it covers.",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "at", "pk"]
        verbose_name = "agenda item"
        verbose_name_plural = "agenda"

    def __str__(self) -> str:
        return self.title


class EventStep(IconMixin, models.Model):
    """
    One "how to take part" card: in person, by WhatsApp, online.

    Also unseeded, for the same reason, and left out of the page when there
    are no rows. The three cards in the design build name a phone number and
    a venue that belong to an event that never happened.
    """

    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="take_part",
    )
    icon = models.CharField(
        max_length=40, blank=True, choices=ICON_CHOICES,
        help_text="The picture on the card. Leave it empty for a card with "
                  "no icon.",
    )
    title = models.CharField(
        max_length=160, help_text="The way in, e.g. “In person”.",
    )
    text = models.TextField(
        help_text="What somebody taking part that way needs to know.",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = "way to take part"
        verbose_name_plural = "ways to take part"

    def __str__(self) -> str:
        return self.title


# Where the slides that ship with the site are, under the static root.
SLIDE_DIR = "img/events"


class EventSlide(models.Model):
    """
    One slide of the presentation shown at an event.

    The first slide is the event's picture: on its block on the Events page
    and behind the title on its own page. The rest follow it on the event's
    page, each opening full size.
    """

    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="slides",
    )
    upload = models.ImageField(
        "slide", upload_to="events/", blank=True,
        validators=[photos.validate_upload],
        help_text="The slide exported as a picture: jpg, png or webp, 16:9, "
                  "up to 10 MB. Anything wider than 1600 pixels is scaled down.",
    )
    image = models.CharField(
        "slide that ships with the site", max_length=120, blank=True,
        help_text="Instead of an upload: the slide's name under img/events, "
                  "e.g. “ics-part-2-review/01”.",
    )
    alt = models.CharField(
        "what it shows", max_length=200, blank=True,
        help_text="For someone who cannot see it, e.g. “Project overview”.",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = "slide"
        verbose_name_plural = "slides"

    def __str__(self) -> str:
        return self.alt or self.image or f"Slide {self.sort_order}"

    def clean(self):
        if not self.upload and not self.image:
            raise ValidationError({"upload": "Upload the slide, or name one that ships with the site."})

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.upload:
            try:
                photos.shrink(self.upload.path)
            except (NotImplementedError, ValueError):
                pass

    def _static(self, width, ext):
        return photos.static_url(f"{SLIDE_DIR}/{self.image}-{width}.{ext}")

    @property
    def src(self) -> str:
        """The size a block or a grid cell needs."""
        return self.upload.url if self.upload else self._static(960, "jpg")

    @property
    def webp_srcset(self) -> str:
        if self.upload:
            return ""
        return ", ".join(
            f"{url} {w}w" for w in (960, 1600) if (url := self._static(w, "webp"))
        )

    @property
    def largest(self) -> str:
        """What opens full size."""
        if self.upload:
            return self.upload.url
        return self._static(1600, "webp") or self.src
