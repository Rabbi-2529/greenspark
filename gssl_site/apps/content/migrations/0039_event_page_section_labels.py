"""
Name the event page's bands after what they are, not after one made-up event.

The three switches under the event page were labelled from the design build:
the hero band was called "Local Stakeholder Consultation — Improved Cookstove
Programme, Manikganj", which is the title of a consultation that never
happened, and it was the name shown in the console for the band that every
event page shares.

The middle one is the other half of it: it was called "About this
consultation", but it wraps the whole middle of the page -- the wording *and*
the key details panel beside it -- so switching it off takes the dates and the
venue down too. Its name now says so.
"""

from django.db import migrations

LABELS = {
    "page_hero": (
        "The heading band",
        "The title, the type, the status badge and the buttons, on the "
        "photograph. Every event page shares this switch.",
    ),
    "about": (
        "The notice and its details",
        "The whole middle of the page: the wording, the agenda, how to take "
        "part, and the key details panel beside them. Off takes the dates "
        "and the venue down as well.",
    ),
    "related": (
        "Other events",
        "The two other events at the foot of the page. It only shows when "
        "there is another published event to show.",
    ),
}


def rename(apps, schema_editor):
    Section = apps.get_model("content", "Section")
    for key, (label, blurb) in LABELS.items():
        Section.objects.filter(page__name="event_detail", key=key).update(
            label=label, blurb=blurb,
        )


def unrename(apps, schema_editor):
    """
    Going back puts the design build's wording back, because that is what
    was there -- including the invented title, which is the point of the
    change and not something to quietly keep.
    """
    Section = apps.get_model("content", "Section")
    was = {
        "page_hero": "Local Stakeholder Consultation — Improved Cookstove "
                     "Programme, Manikganj",
        "about": "About this consultation",
        "related": "Other consultations and events",
    }
    for key, label in was.items():
        Section.objects.filter(page__name="event_detail", key=key).update(
            label=label, blurb="",
        )


class Migration(migrations.Migration):

    dependencies = [("content", "0038_event_pages")]

    operations = [migrations.RunPython(rename, unrename)]
