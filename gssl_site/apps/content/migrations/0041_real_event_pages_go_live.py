"""
Put the real event pages on the site, and drop the row that has no page.

The design build's two event pages are gone from `apps/website/pages.py`.
Every word on them was invented -- a consultation in Manikganj on 14 January
2027, a feedback round, a partners' briefing -- and while they were reachable
they shared the ``event_detail`` row with the real event pages, so that row
had to stay UNLISTED. Which meant Green Spark's own consultation notices
carried ``noindex`` and stayed out of sitemap.xml with the fiction.

Two things follow:

- ``event_detail`` becomes LIVE. It is now the switch for ``events/<slug>/``
  alone, the way ``gallery_album`` is for albums, and a published
  consultation notice is a public compliance record that belongs in search.
- ``event_feedback_round`` has nothing left to switch, so its row goes. The
  feedback round's page is an event page like any other now; which of the two
  layouts it is drawn in is the event's own ``layout`` field.

Its section rows go with it by cascade. Nothing else refers to them.
"""

from django.db import migrations


def go_live(apps, schema_editor):
    Page = apps.get_model("content", "Page")
    Page.objects.filter(name="event_detail").update(status="live")
    Page.objects.filter(name="event_feedback_round").delete()


def go_back(apps, schema_editor):
    """
    Put both rows back as they were: event_detail unlisted, and a feedback
    round row with the three sections it had.

    The sections are recreated with the labels Phase 6 seeded, because that
    is what reversing to before this migration means.
    """
    Page = apps.get_model("content", "Page")
    Section = apps.get_model("content", "Section")

    Page.objects.filter(name="event_detail").update(status="unlisted")
    page, made = Page.objects.get_or_create(
        name="event_feedback_round",
        defaults={
            "label": "Feedback round",
            "title": "Stakeholder Feedback Round — Improved Cookstove "
                     "Programme | Green Spark Solutions Australia",
            "status": "unlisted",
            "sort_order": 0,
        },
    )
    if made:
        for order, (key, label) in enumerate((
            ("page_hero", "Stakeholder Feedback Round — Improved Cookstove Programme"),
            ("about", "What is a feedback round?"),
        )):
            Section.objects.get_or_create(
                page=page, key=key,
                defaults={"label": label, "sort_order": order, "visible": True},
            )


class Migration(migrations.Migration):

    dependencies = [("content", "0040_event_layout")]

    operations = [migrations.RunPython(go_live, go_back)]
