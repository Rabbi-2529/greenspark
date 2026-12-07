"""
The words of the website that have no record of their own.

Headings, paragraphs, button labels and picture descriptions that were typed
into the page templates live here instead, one row per piece of text, so the
console can change them. The markup around them stays in the template: a row
changes what a heading says, never where it sits or how it looks, which is
what keeps the parity harness meaningful.

``page`` is the name of a page in ``apps.website.pages`` (``home``,
``programme_rooftop_solar`` and so on), or ``site`` for the header, menus and
footer that every page shares. ``key`` is what the template asks for:
``{{ words.hero_heading }}`` on a page, ``{{ site_words.cta_band_heading }}``
in the chrome.
"""

import re

from django.core.exceptions import ValidationError
from django.db import models

from .. import richtext


class PageText(models.Model):
    page = models.CharField(max_length=60, db_index=True, editable=False)
    key = models.SlugField(max_length=80, editable=False)
    label = models.CharField(max_length=200, editable=False)
    text = models.TextField("words")
    rich = models.BooleanField(
        default=False, editable=False,
        help_text="Whether these words may carry <strong>, <em>, <mark> or <br>.",
    )
    sort_order = models.PositiveIntegerField(default=0, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["page", "sort_order", "pk"]
        verbose_name = "page text"
        verbose_name_plural = "page text"
        constraints = [
            models.UniqueConstraint(fields=["page", "key"], name="unique_text_key_per_page"),
        ]

    def __str__(self) -> str:
        return self.label

    def clean(self):
        if self.rich:
            richtext.validate(self.text)
        elif re.search(r"<[a-zA-Z/!]", self.text):
            raise ValidationError({"text": "These words cannot carry HTML tags."})
