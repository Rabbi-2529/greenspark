"""
Correct facts across the site, and use the shorter brand name.

Green Spark confirmed on 8 December 2026:

* The brand on the website is "Green Spark Solutions". The company's legal
  name, "Green Spark Solutions Australia Pty Ltd", is unchanged.
* The website names Bangladesh only: Nepal and Cambodia come off it.
* Green ICS Phase 1: installation is temporarily paused.
* Green ICS Phase 2 is in Khagrachhari, as its consultation notices say.
* Pankaj Rajbangshi's title is Director and CEO everywhere.

Each change replaces the old words only where they are still there, so any
wording somebody has since changed in the console is left as it is.
"""

import re

import apps.content.richtext
from django.db import migrations, models


BRAND = re.compile(r"Green Spark Solutions Australia(?! Pty)")
COUNTRIES = (
    ("in Bangladesh, Nepal and Cambodia", "in Bangladesh"),
    ("; we also work in Nepal and Cambodia.", "."),
    (", an operations base in Manikganj, Bangladesh, and work in Nepal and Cambodia.",
     ", and an operations base in Manikganj, Bangladesh."),
)
PAUSED = ("installation ongoing", "installation temporarily paused")


def fix(text, *pairs, brand=False):
    for old, new in pairs:
        text = text.replace(old, new)
    return BRAND.sub("Green Spark Solutions", text) if brand else text


def update(model, fields, *pairs, brand=False, **filters):
    for obj in model.objects.filter(**filters):
        changed = []
        for field in fields:
            before = getattr(obj, field) or ""
            after = fix(before, *pairs, brand=brand)
            if after != before:
                setattr(obj, field, after)
                changed.append(field)
        if changed:
            obj.save(update_fields=changed)


def forwards(apps, schema_editor):
    get = lambda name: apps.get_model("content", name)  # noqa: E731

    # The shorter brand, and Bangladesh only.
    update(get("Page"), ("title", "meta_description"), *COUNTRIES, brand=True)
    update(get("SiteSettings"), ("site_name",), brand=True)
    update(get("HomePage"), ("heading",), *COUNTRIES, brand=True)
    update(get("WhyGsslPage"), ("hero_lead",), *COUNTRIES, brand=True)
    update(get("PageText"), ("text",), *COUNTRIES, brand=True)
    update(get("ApproachItem"), ("body",), *COUNTRIES)
    update(get("FaqItem"), ("answer",), *COUNTRIES)
    update(get("WhyItem"), ("body",), *COUNTRIES)
    # The Nepal and Cambodia chips are gone from the home page, and so are their words.
    get("PageText").objects.filter(
        page="home", key__in=("where_text_3", "where_text_4", "where_text_5", "where_text_6"),
    ).delete()

    # Green ICS Phase 1: installation temporarily paused.
    Project = get("Project")
    update(Project, ("stage",), ("Installation ongoing", "Temporarily paused"), slug="green-ics-phase-1")
    update(Project, ("status_note",), ("Ongoing — temporarily paused", "Temporarily paused"), slug="green-ics-phase-1")
    update(get("Counter"), ("label",), PAUSED, label__contains="Phase 1")
    update(get("SlideFact"), ("value",), PAUSED, value="20,000+, installation ongoing")
    update(get("PageText"), ("text",), PAUSED, page="home", key="intro_label_2")
    update(get("PageText"), ("text",), PAUSED, page="programme_improved_cookstove", key="phases_title_1")
    update(get("PageText"), ("text",), ("Installation ongoing in Manikganj", "Installation temporarily paused in Manikganj"),
           page="programme_improved_cookstove", key="phases_text_2")

    # Green ICS Phase 2 is in Khagrachhari.
    update(Project, ("location",),
           ("Dhaka and Rajshahi divisions, Bangladesh", "Khagrachhari District, Chittagong division, Bangladesh"),
           slug="green-ics-phase-2")

    # Pankaj Rajbangshi is Director and CEO.
    director = ("(Managing Director)", "(Director and CEO)")
    update(get("Event"), ("about",), director)
    update(get("EventStep"), ("text",), director)


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0057_why_and_faq_offline"),
    ]

    operations = [
        migrations.AlterField(
            model_name="homepage",
            name="heading",
            field=models.CharField(
                default="Green Spark Solutions: carbon projects and clean energy for communities in Bangladesh",
                help_text="The page's real <h1>. It is read by search engines and screen readers but not shown, so it can be fuller than the headline.",
                max_length=250,
                verbose_name="page heading",
            ),
        ),
        migrations.AlterField(
            model_name="sitesettings",
            name="site_name",
            field=models.CharField(default="Green Spark Solutions", max_length=120),
        ),
        migrations.AlterField(
            model_name="whygsslpage",
            name="hero_lead",
            field=models.TextField(
                default="Green Spark Solutions develops carbon projects and clean-energy programmes with communities in Bangladesh. Here is what partners, buyers and communities can expect from us.",
                validators=[apps.content.richtext.validate],
            ),
        ),
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
