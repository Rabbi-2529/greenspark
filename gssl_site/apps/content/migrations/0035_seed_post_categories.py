"""
Seed the four categories the News page already filters by.

These are not sample content: the chips are in the design build's markup, and
the key is what the filter matches on. The posts themselves are invented and
are **not** seeded -- see apps/content/models/news.py.

A category with no posts shows no chip, so a fresh database has the four
written down and the page carries none of them until something is published
in one.
"""

from django.db import migrations

# name, key -- the key is the chip's data-filter value in news.html
CATEGORIES = [
    ("News", "news"),
    ("Insights", "insights"),
    ("Programme updates", "updates"),
    ("Field stories", "field"),
]


def seed(apps, schema_editor):
    PostCategory = apps.get_model("content", "PostCategory")
    PostCategory.objects.bulk_create([
        PostCategory(name=name, key=key, sort_order=order)
        for order, (name, key) in enumerate(CATEGORIES, start=1)
    ])


def unseed(apps, schema_editor):
    PostCategory = apps.get_model("content", "PostCategory")
    PostCategory.objects.filter(key__in=[key for _, key in CATEGORIES]).delete()


class Migration(migrations.Migration):

    dependencies = [("content", "0034_news")]

    operations = [migrations.RunPython(seed, unseed)]
