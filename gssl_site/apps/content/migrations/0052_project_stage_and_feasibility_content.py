"""
The stage bar, project attributes and feasibility for the two project pages
still being prepared: Rooftop Solar MRV and Green ICS Phase 3.

The wording comes from what the site already says about each programme and
from Green Spark's own company profile. The two efficiency figures are from
Green Spark's Green ICS presentation. Feasibility is written as what is being
assessed, not as findings.
"""

from django.db import migrations

ASSESSED = (
    "<li><strong>Regulatory:</strong> the national approvals it needs and, subject to "
    "approvals, eligibility under Article 6 of the Paris Agreement and the Joint Crediting "
    "Mechanism (JCM).</li>"
)

CONTENT = {
    "rooftop-solar-mrv": {
        "stage_step": "feasibility",
        "feasibility": (
            "<p>The project is at feasibility stage. Before it goes ahead, we are assessing:</p>"
            "<ul>"
            "<li><strong>Technical:</strong> how generation data from rooftop systems can be "
            "collected, recorded and checked on one online platform.</li>"
            "<li><strong>Social:</strong> how owners of homes and businesses would take part, and "
            "how the programme works with installers and local partners.</li>"
            "<li><strong>Carbon:</strong> the carbon standard and methodology that suit an "
            "aggregated rooftop programme, and the measurement, reporting and verification it "
            "needs.</li>"
            + ASSESSED +
            "</ul>"
        ),
        "attributes": [
            ("layers", "One programme, many rooftops",
             "Small systems share one programme, one way of measuring and one verification."),
            ("globe", "Online platform",
             "Owners enrol online, and each system’s generation data is linked to the platform."),
            ("chart", "Measured system by system",
             "Generation is recorded and checked against each system’s capacity, so every "
             "result can be traced."),
            ("shield-check", "Independent verification",
             "An independent verifier reviews the monitoring report before any credit is issued."),
            ("coins", "Carbon market pathways",
             "Voluntary carbon markets and, subject to approvals, Article 6 and the Joint "
             "Crediting Mechanism."),
            ("handshake", "Partnerships",
             "Built with technology providers, installers, investors and government."),
        ],
    },
    "green-ics-phase-3": {
        "stage_step": "feasibility",
        "feasibility": (
            "<p>The next phase is in preparation. Before it is submitted to Gold Standard, we "
            "are assessing:</p>"
            "<ul>"
            "<li><strong>Technical:</strong> stove performance in the field, and local "
            "manufacturing, supply and spare parts for a new phase.</li>"
            "<li><strong>Social:</strong> the households and districts the phase should reach, "
            "through local stakeholder consultation as Gold Standard requires.</li>"
            "<li><strong>Carbon:</strong> the Gold Standard methodology, the fuel-use baseline "
            "and the monitoring the phase will need.</li>"
            + ASSESSED +
            "</ul>"
        ),
        "attributes": [
            ("flame", "Stove efficiency",
             "38.44% for the single-mouth Green ICS and 40.25% for the double-mouth stove."),
            ("wind", "Less smoke indoors",
             "A chimney carries smoke out of the kitchen, which can improve the air families "
             "breathe."),
            ("wrench", "Easy to maintain",
             "Replaceable strainer, ring and cap, with spare parts held locally."),
            ("users", "Installation with training",
             "Every family is shown how to use the stove safely and well."),
            ("clipboard", "Monitored",
             "Household visits recorded for the monitoring report."),
            ("shield-check", "Gold Standard",
             "To be submitted to Gold Standard. Credits can only be issued once it is registered."),
        ],
    },
}


def fill(apps, schema_editor):
    Project = apps.get_model("content", "Project")
    ProjectAttribute = apps.get_model("content", "ProjectAttribute")
    for slug, content in CONTENT.items():
        project = Project.objects.filter(slug=slug).first()
        if project is None:
            continue
        project.stage_step = content["stage_step"]
        project.feasibility = content["feasibility"]
        project.save(update_fields=["stage_step", "feasibility"])
        if ProjectAttribute.objects.filter(project=project).exists():
            continue
        ProjectAttribute.objects.bulk_create(
            ProjectAttribute(project=project, icon=icon, title=title, details=details,
                             sort_order=(i + 1) * 10)
            for i, (icon, title, details) in enumerate(content["attributes"])
        )


def empty(apps, schema_editor):
    Project = apps.get_model("content", "Project")
    ProjectAttribute = apps.get_model("content", "ProjectAttribute")
    ProjectAttribute.objects.filter(project__slug__in=CONTENT).delete()
    Project.objects.filter(slug__in=CONTENT).update(stage_step="", feasibility="")


class Migration(migrations.Migration):

    dependencies = [("content", "0051_project_stage_and_feasibility")]

    operations = [migrations.RunPython(fill, empty)]
