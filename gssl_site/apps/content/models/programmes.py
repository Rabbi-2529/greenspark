"""
Programmes — the six things Green Spark does.

A programme is the thing a project belongs to: its name, its colour hook and
the page it links to. The words on the programme pages themselves -- the body
copy, the attributes, the how-it-works steps -- are Page text, one row per
heading and paragraph, because each of the six pages is laid out differently.
The attribute and step tables that were meant for them were never read by a
page, and went when the pages' words moved into the console.

``url_name`` is the name of a route in ``apps.website.pages``, not a path, for
the same reason Phase 2 kept routes in code: ``{% url %}`` resolves it, so a
route can move without anything here changing.
"""

from django.db import models

from ..richtext import validate as validate_inline


class Programme(models.Model):
    CONCEPT = "concept"
    FEASIBILITY = "feasibility"
    PILOT = "pilot"
    ACTIVE = "active"
    STAGE_CHOICES = [
        (CONCEPT, "Concept"),
        (FEASIBILITY, "Feasibility"),
        (PILOT, "Pilot"),
        (ACTIVE, "Active"),
    ]

    key = models.SlugField(
        max_length=40, unique=True,
        help_text="Short name used in the templates and as the colour hook. Not editable.",
    )
    label = models.CharField(
        max_length=120,
        help_text="How the programme is named on a project page, e.g. “Rooftop Solar MRV”.",
    )
    url_name = models.SlugField(
        max_length=60,
        help_text="The route name of this programme's page in the site's route map.",
    )
    stage = models.CharField(max_length=20, choices=STAGE_CHOICES, default=CONCEPT, blank=True)
    summary = models.TextField(blank=True, validators=[validate_inline])

    priority = models.BooleanField(
        "lead programme", default=False,
        help_text="The three programmes the site leads with.",
    )
    show_on_website = models.BooleanField(
        default=False,
        help_text="Off by default: a programme in development is not public until Green Spark says so.",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "label"]

    def __str__(self) -> str:
        return self.label

    @property
    def route(self) -> str:
        """What ``{% url %}`` needs: the namespaced route name."""
        return f"website:{self.url_name}"
