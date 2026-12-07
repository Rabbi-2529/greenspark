"""
Take the Why GSSL and FAQ pages offline.

Both were unlisted: out of the menus and out of search, but still answering
at their addresses. Nothing on the site links to either, and Green Spark
asked for nothing to stay active that is not on the website. Their content
stays in the console, so either can be put back by changing its status.
"""

from django.db import migrations

PAGES = ("why_gssl", "faq")


def offline(apps, schema_editor):
    Page = apps.get_model("content", "Page")
    Page.objects.filter(name__in=PAGES).update(status="offline")


def unlisted(apps, schema_editor):
    Page = apps.get_model("content", "Page")
    Page.objects.filter(name__in=PAGES).update(status="unlisted")


class Migration(migrations.Migration):

    dependencies = [("content", "0056_drop_unused_programme_rows")]

    operations = [migrations.RunPython(offline, unlisted)]
