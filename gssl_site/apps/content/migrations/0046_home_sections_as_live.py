"""
Switch off three home page bands, as they are on the live site.

The approach band, the project carousel and the "Next in our pipeline"
band were switched off on greensparksolutions.com but still on in the seed,
so every fresh copy of the site showed them. They are switched off, not
deleted: each comes back from the console (Pages, Home).
"""

from django.db import migrations

KEYS = ("approach", "project_carousel", "pipeline")


def _set(apps, visible):
    Section = apps.get_model("content", "Section")
    Section.objects.filter(page__name="home", key__in=KEYS).update(visible=visible)


def forwards(apps, schema_editor):
    _set(apps, False)


def backwards(apps, schema_editor):
    _set(apps, True)


class Migration(migrations.Migration):

    dependencies = [("content", "0045_what_we_do_pages")]

    operations = [migrations.RunPython(forwards, backwards)]
