"""
Reorganise the projects, December 2026, at Green Spark's request.

* Community monitoring, stove design and local manufacturing, and the Nepal
  clean cooking scoping come off the site everywhere. They are switched off,
  not deleted, so any of them can come back from the console.
* Green ICS Phase 3 moves out of the project grid into "Projects in pipeline",
  beside Safe Drinking Water.
* Rooftop Solar MRV is a project in its own right: its card opens its project
  page under Projects, not the programme page.
* Phase 1 stoves are still going in, so nothing says "installed" any more: the
  stage reads "Installation ongoing", and the wording that described the phase
  as finished is put in the present tense.
* The footer's social icons: WhatsApp comes out (it comes back from the
  console when wanted). Facebook and LinkedIn show once their addresses are
  entered in the console.
"""

from django.db import migrations

HIDDEN = ("community-monitoring", "stove-design-and-manufacturing", "clean-cooking-scoping-nepal")

PHASE_1_SUMMARY_OLD = (
    "The first phase of our improved cookstove programme: stoves installed with "
    "households who cook with firewood and biomass."
)
PHASE_1_SUMMARY_NEW = (
    "The first phase of our improved cookstove programme: stoves being installed "
    "with households who cook with firewood and biomass."
)
PHASE_1_PARAGRAPH_OLD = (
    "Phase 1 brought the Green ICS to households in Manikganj and neighbouring "
    "districts. Each stove was installed by a trained field officer, who showed "
    "the family how to use and look after it."
)
PHASE_1_PARAGRAPH_NEW = (
    "Phase 1 is bringing the Green ICS to households in Manikganj and neighbouring "
    "districts, and installation is ongoing. Each stove is installed by a trained "
    "field officer, who shows the family how to use and look after it."
)

# (field, old, new) per project slug.
PROJECT_CHANGES = {
    "green-ics-phase-1": [
        ("stage", "Installed · monitoring", "Installation ongoing"),
        ("tags", "registered cookstove", "registered cookstove active"),
        ("summary", PHASE_1_SUMMARY_OLD, PHASE_1_SUMMARY_NEW),
    ],
    "green-ics-phase-2": [
        ("stage", "Installation in progress", "Installation ongoing"),
        ("status_note", "Installation in progress", "Installation ongoing"),
        ("tags", "registered cookstove", "registered cookstove active"),
    ],
    "green-ics-phase-3": [("in_pipeline", False, True)],
    "rooftop-solar-mrv": [("card_links_to_programme", True, False)],
}


def _apply(apps, forward):
    Project = apps.get_model("content", "Project")
    ProjectParagraph = apps.get_model("content", "ProjectParagraph")
    CarouselSlide = apps.get_model("content", "CarouselSlide")
    SlideFact = apps.get_model("content", "SlideFact")
    Counter = apps.get_model("content", "Counter")
    SocialLinks = apps.get_model("content", "SocialLinks")

    Project.objects.filter(slug__in=HIDDEN).update(show_on_website=not forward)

    for slug, changes in PROJECT_CHANGES.items():
        project = Project.objects.filter(slug=slug).first()
        if project is None:
            continue
        for field, old, new in changes:
            # Only touch a value nobody has edited since it was seeded.
            if getattr(project, field) == (old if forward else new):
                setattr(project, field, new if forward else old)
        project.save()

    para_old, para_new = (PHASE_1_PARAGRAPH_OLD, PHASE_1_PARAGRAPH_NEW)
    summary_old, summary_new = (PHASE_1_SUMMARY_OLD, PHASE_1_SUMMARY_NEW)
    fact_old, fact_new = ("20,000+ installed", "20,000+, installation ongoing")
    counter_old, counter_new = (
        "Improved cookstoves installed (Phase 1)",
        "Improved cookstoves, Phase 1 (installation ongoing)",
    )
    if not forward:
        para_old, para_new = para_new, para_old
        summary_old, summary_new = summary_new, summary_old
        fact_old, fact_new = fact_new, fact_old
        counter_old, counter_new = counter_new, counter_old
    ProjectParagraph.objects.filter(body=para_old).update(body=para_new)
    CarouselSlide.objects.filter(text=summary_old).update(text=summary_new)
    SlideFact.objects.filter(value=fact_old).update(value=fact_new)
    Counter.objects.filter(label=counter_old).update(label=counter_new)

    # WhatsApp comes out of the footer. Facebook and LinkedIn are not given a
    # placeholder: their icons appear once the page addresses are entered in
    # the console (Settings, Social links), never pointing at a bare home page.
    # The row is made here if it is not there yet, because a row made later
    # would take the field's default, which is the WhatsApp number.
    links, _ = SocialLinks.objects.get_or_create(pk=1)
    if forward and links.whatsapp == "https://wa.me/61402832972":
        links.whatsapp = ""
    elif not forward and not links.whatsapp:
        links.whatsapp = "https://wa.me/61402832972"
    links.save()


def forwards(apps, schema_editor):
    _apply(apps, forward=True)


def backwards(apps, schema_editor):
    _apply(apps, forward=False)


class Migration(migrations.Migration):

    dependencies = [("content", "0043_project_visibility_and_paging")]

    operations = [migrations.RunPython(forwards, backwards)]
