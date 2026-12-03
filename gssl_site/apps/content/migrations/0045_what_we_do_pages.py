"""
Rooftop Solar MRV and Safe Drinking Water become What We Do pages.

Both were drawn as "programmes in development", reached from the projects
pipeline, and Green Spark asked for them to stand beside the Green ICS page
instead. They now follow its layout -- why it matters, the platform or the
filter, benefits, how it works, programme stage -- so each new band gets a
switch in the console, and the page's title in search stops calling it a
pipeline programme.
"""

from django.db import migrations

PAGES = {
    "programme_rooftop_solar": {
        "title": ("Rooftop Solar MRV | Programmes in development | Green Spark Solutions Australia",
                  "Rooftop Solar MRV | What We Do | Green Spark Solutions Australia"),
        "sections": [
            ("page_hero", "Rooftop solar, measured and verified as one carbon programme"),
            ("steps", "How rooftop solar MRV works"),
            ("platform_video", "The platform"),
            ("why", "One rooftop is too small for a carbon market"),
            ("platform", "One programme, many rooftops"),
            ("benefits", "What the programme can change"),
            ("how", "From a rooftop to a verified carbon credit"),
            ("about", "Programme stage"),
            ("other_programmes", "Our other programmes"),
        ],
    },
    "programme_safe_drinking_water": {
        "title": ("Safe Drinking Water | Programmes in development | Green Spark Solutions Australia",
                  "Safe Drinking Water | What We Do | Green Spark Solutions Australia"),
        "sections": [
            ("page_hero", "Safe drinking water for rural homes"),
            ("steps", "How safe drinking water works"),
            ("why", "Unsafe water costs families their health, their fuel and their time"),
            ("filter", "Designed for rural homes, simple to keep"),
            ("benefits", "What safe water at home can change"),
            ("how", "From research to clean water in every home"),
            ("about", "Programme stage"),
            ("other_programmes", "Our other programmes"),
        ],
    },
}


def forwards(apps, schema_editor):
    Page = apps.get_model("content", "Page")
    Section = apps.get_model("content", "Section")
    for name, spec in PAGES.items():
        page = Page.objects.filter(name=name).first()
        if page is None:
            continue
        old_title, new_title = spec["title"]
        if page.title == old_title:
            page.title = new_title
            page.save(update_fields=["title"])
        for order, (key, label) in enumerate(spec["sections"], start=1):
            section, created = Section.objects.get_or_create(
                page=page, key=key, defaults={"label": label, "sort_order": order},
            )
            if not created:
                section.label, section.sort_order = label, order
                section.save(update_fields=["label", "sort_order"])


def backwards(apps, schema_editor):
    Page = apps.get_model("content", "Page")
    Section = apps.get_model("content", "Section")
    for name, spec in PAGES.items():
        Section.objects.filter(
            page__name=name, key__in=["why", "platform", "filter", "benefits", "how"],
        ).delete()
        old_title, new_title = spec["title"]
        Page.objects.filter(name=name, title=new_title).update(title=old_title)


class Migration(migrations.Migration):

    dependencies = [("content", "0044_projects_reorganised")]

    operations = [migrations.RunPython(forwards, backwards)]
