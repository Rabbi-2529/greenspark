"""
What "published" comes to once there is a clock involved.

A record with a publish time is in one of three states, not two: off, waiting
for its hour, on. Nothing is stored for it and nothing runs at the hour -- the
state is worked out from the switch and the time whenever it is asked, which
is the same rule the rest of this project follows for a count or a badge.

The mixin is here rather than copied onto each model so the two that schedule
today, and any that schedule later, give the same three answers and the same
three words.
"""

from __future__ import annotations

from django.db import models
from django.utils import formats, timezone

OFF = "off"
WAITING = "waiting"
ON = "on"

LABELS = {OFF: "Off the site", WAITING: "Scheduled", ON: "On the site"}


class SchedulableQuerySet(models.QuerySet):
    """``published()`` with the clock in it, and its complement."""

    def published(self):
        """
        What the public can see: the switch on, and the hour arrived.

        A record with no publish_at behaves exactly as it always did, which
        is every record that exists today.
        """
        return self.filter(published=True).filter(
            models.Q(publish_at__isnull=True)
            | models.Q(publish_at__lte=timezone.now())
        )

    def scheduled(self):
        """Cleared to publish, not yet due -- for the console's list."""
        return self.filter(published=True, publish_at__gt=timezone.now())


class Schedulable(models.Model):
    """
    A ``published`` switch and an optional hour for it to take effect.

    The field itself stays on each model, because its help text is written in
    that model's own words; this carries the three questions everything else
    asks of it.
    """

    class Meta:
        abstract = True

    @property
    def is_live(self) -> bool:
        """On the site right now."""
        return bool(self.published) and (
            self.publish_at is None or self.publish_at <= timezone.now()
        )

    @property
    def is_scheduled(self) -> bool:
        """Cleared to publish, waiting for its hour."""
        return bool(self.published) and (
            self.publish_at is not None and self.publish_at > timezone.now()
        )

    @property
    def state_key(self) -> str:
        if not self.published:
            return OFF
        return WAITING if self.is_scheduled else ON

    @property
    def state(self) -> str:
        """
        The one word a console list shows instead of a tick.

        A tick beside a page nobody can open is the thing worth avoiding
        here: an article cleared for Tuesday says when, not yes.
        """
        if self.state_key != WAITING:
            return LABELS[self.state_key]
        when = formats.date_format(timezone.localtime(self.publish_at), "j M, H:i")
        return f"{LABELS[WAITING]} — {when}"
