"""
Seed the gallery: the one real album and its nine photographs.

Every value is what the two templates carried. The album's headings, its
breadcrumb and the "9 photos" badge are not here -- the badge counts the rows,
and the rest is markup.

The five other albums the design build showed ("Community cooking
demonstration, Shibalaya", "Monitoring visits", and three more) are **not**
seeded. Their titles, years and photo counts were invented, every card opened
this same album, and README §11 lists them as sample data to replace before
launch. The production pass commented them out of the template; putting them
in the database would make them a published album one click away.

Two heights here are the markup's and not the file's: ``gallery-3`` is seeded
at 671 and the file is 649, ``gallery-8`` at 680 and the file is 661. They are
hand-written mistakes in the design build, and both are what the page serves
today, so they are seeded as-is rather than silently corrected -- correcting
them changes the HTML two visitors in a thousand would notice as a smaller
jump while the grid loads, which is a deliberate markup change for whoever
makes it. Clearing both fields and saving the row measures the file instead.
See CMS-PLAN.md §6 Phase 6.
"""

from django.db import migrations

ALBUM = {
    "title": "Green ICS in the field",
    "slug": "green-ics-in-the-field",
    "lead": "Household visits, kitchens and the Green ICS stove, from our improved "
            "cookstove programme in Bangladesh.",
    "meta_description": "Photos from our improved cookstove programme in Bangladesh: "
                        "household visits, kitchens and the Green ICS stove.",
    # No year: this is the album the programme adds to, and the card says
    # "9 photos" rather than "2025 · 9 photos".
    "year": "",
    "cover_photo": "ics-phase-2",
    "cover_widths": "480,960,1600",
    "published": True,
    "sort_order": 1,
}

# photo, widths, width, height, alt
PHOTOS = [
    ("gallery-1", "600,1600", 600, 634,
     "A GSSL field officer records a household visit beside two traditional mud stoves."),
    ("gallery-2", "600,1600", 600, 400,
     "A traditional wood-burning kitchen in rural Bangladesh."),
    ("gallery-3", "600,1600", 600, 671,
     "Household visit by a GSSL field officer."),
    ("gallery-4", "600,1600", 600, 624,
     "Green ICS, single-burner model."),
    ("gallery-5", "600,1600", 600, 347,
     "A GSSL field officer talks with a household about the programme."),
    ("gallery-6", "600,1200,1600", 600, 646,
     "A field officer recording a household visit."),
    ("gallery-7", "600,1600", 600, 400,
     "Smoke from an open fire fills a rural kitchen."),
    ("gallery-8", "600,1600", 600, 680,
     "Our field team visits households across the programme districts."),
    ("gallery-9", "573", 573, 1680,
     "Green ICS, double-burner model with chimney."),
]


def seed(apps, schema_editor):
    Album = apps.get_model("content", "Album")
    AlbumImage = apps.get_model("content", "AlbumImage")

    album = Album.objects.create(**ALBUM)
    AlbumImage.objects.bulk_create([
        AlbumImage(
            album=album, photo=photo, widths=widths,
            width=width, height=height, alt=alt, sort_order=order,
        )
        for order, (photo, widths, width, height, alt) in enumerate(PHOTOS, start=1)
    ])


def unseed(apps, schema_editor):
    Album = apps.get_model("content", "Album")
    Album.objects.filter(slug=ALBUM["slug"]).delete()


class Migration(migrations.Migration):

    dependencies = [("content", "0029_gallery")]

    operations = [migrations.RunPython(seed, unseed)]
