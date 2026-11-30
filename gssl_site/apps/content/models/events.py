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

from django.db import models
from django.utils import timezone

from ..publishing import Schedulable, SchedulableQuerySet

# The four states, as static/js/components/events.js names them. "today" draws
# in the "upcoming" colour, which is the one difference between the key and the
# class.
UPCOMING = "upcoming"
FEEDBACK = "feedback"
TODAY = "today"
CLOSED = "closed"

LABELS = {
    UPCOMING: "Upcoming",
    FEEDBACK: "Open for feedback",
    TODAY: "Happening today",
    CLOSED: "Closed",
}


class EventQuerySet(SchedulableQuerySet):
    pass


class Event(Schedulable):
    """One event on the Events page."""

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

    location = models.CharField(
        max_length=250, blank=True,
        help_text="The venue in full, or how else to take part — e.g. “Open round — by "
                  "email, WhatsApp or in person”.",
    )
    published_on = models.DateField(
        "notice published", null=True, blank=True,
        help_text="When the notice itself went out. Gold Standard asks for a "
                  "consultation to be announced in advance, so this is usually "
                  "earlier than the date above.",
    )
    notice_url = models.URLField(
        "notice address", max_length=300, blank=True,
        help_text="Where the full notice is published. Left empty, the card carries "
                  "the details and no link.",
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


    def __str__(self) -> str:
        return self.title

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
