"""
The three events' notices and presentations, from Green Spark's own
"Website Events & Presentation Files" (recovered from the old site's backup):
the invitation, agenda, contact and feedback details as published, and the
slides each page shows. The feedback round shows the Technical Committee
Review deck for Green ICS Bangladesh Part 2.
"""

import datetime

from django.db import migrations

ORGANISER = ("Green Spark Solutions Ltd., Green Spark Solutions Australia Pty. Ltd. "
             "and BKS Carbon Consulting Pvt. Ltd.")
MEET = "https://meet.google.com/jko-axvx-ise"
EMAIL = "pankaj@greensparksolutions.com"

AGENDA = [
    ("14:00", "Opening of the meeting"),
    ("14:15", "Explanation of the Project and presentation of Key Project Information"),
    ("14:45", "Explanation of Fuelwood Situation"),
    ("15:15", "Stove Demonstration"),
    ("15:30", "Lunch"),
    ("16:00", "Questions and clarifications about the project"),
    ("16:30", "Joint Sustainable Development Exercise"),
    ("16:45", "Discussion on monitoring sustainable development"),
    ("17:00", "Discussion on Safeguarding Principles"),
    ("17:15", "Continuous input/grievance mechanism"),
    ("17:30", "Open session for questions and comments"),
    ("17:45", "Closure and evaluation of the meeting"),
]


def contact(feedback=""):
    return (
        "<p>For further project clarifications and information please write an email to: "
        f"Pankaj Kumar Rajbangshi (Managing Director) – <a href=\"mailto:{EMAIL}\">{EMAIL}</a>"
        f"{feedback}</p>"
    )


KHAGRACHHARI = (
    "<p>Dear Stakeholder,</p>"
    "<p>This initiative aims to distribute improved cookstoves in Khagrachhari, Chittagong, "
    "Bangladesh, to enhance energy efficiency and reduce greenhouse gas emissions by Green Spark "
    "Solutions Ltd., Green Spark Solutions Australia Pty. Ltd., and BKS Carbon Consulting Pvt. Ltd. "
    "We are glad to invite you to a Local Stakeholder Consultation (“LSC”) meeting for Online and "
    "physical its planned Gold Standard Project Activities in Khagrachhari, Chittagong, Bangladesh. "
    "This project will seek certification (VERs- Verified Emission Reduction) under the Gold "
    "Standard Project Activities “GREEN ICS BANGLADESH PART 2”.</p>"
    "<p>The details of the project scenario for providing access to clean cooking technologies to "
    "end users and consumers in Khagrachhari, Bangladesh are enclosed.</p>"
    "<p>Green Spark Solutions Ltd., Green Spark Solutions Australia Pty. Ltd., and BKS Carbon "
    "Consulting Pvt. Ltd are inviting all interested parties to attend one of the following Local "
    "Stakeholder Consultation meetings. Stakeholders who cannot physically attend have the "
    f"possibility to participate online through Google Meet: <a href=\"{MEET}\">{MEET}</a>.</p>"
    + contact(". Please use these contact details for providing your feedback in case you are "
              "not able to participate in the stakeholder meeting.")
    + "<p>This page is visible from 17 May 2025 to 20 Jun 2025 for stakeholders/Government "
    "officers/NGOs etc., to review and comments/enquiries as per Gold Standard requirement.</p>"
)

BAGERHAT = (
    "<p>Dear Stakeholder,</p>"
    "<p>We are inviting you to a Local Stakeholder Consultation (“LSC”) meeting for Physical and "
    "online its planned Gold Standard Project Activities in Bagerhat, Khulna, Bangladesh. This "
    "project will seek certification (VERs- Verified Emission Reduction) under the Gold Standard "
    "Project Activities “GREEN ICS BANGLADESH PART 3”. This initiative aims to distribute improved "
    "cookstoves in Bagerhat, Khulna, Bangladesh, to improve energy efficiency and reduce greenhouse "
    "gas emissions from the local atmosphere through joint collaboration by Green Spark Solutions "
    "Ltd., Green Spark Solutions Australia Pty. Ltd., and BKS Carbon Consulting Pvt. Ltd.</p>"
    "<p>The details of the project activities for providing access to clean cooking technologies "
    "to end users and consumers in Bagerhat, Bangladesh are enclosed.</p>"
    "<p>We are inviting all interested parties to attend one of the following Local Stakeholder "
    "Consultation meetings. Stakeholders who cannot physically attend have the possibility to "
    f"participate online through Google Meet: <a href=\"{MEET}\">{MEET}</a>.</p>"
    + contact(". Please use these contact details for providing your feedback in case you are "
              "not able to participate in the stakeholder meeting.")
    + "<p>This page is visible from 24 May 2025 to 26 Jun 2025 for stakeholders/Government "
    "officers/NGOs etc., to review and comments/enquiries as per Gold Standard requirement.</p>"
)

FEEDBACK = (
    "<p>Dear Stakeholder,</p>"
    "<p>We are thanking you all very much and am grateful that you all came to the stakeholder "
    "meeting of our project (“GREEN ICS BANGLADESH PART 2”) in Ramgarh Parishad Auditorium, "
    "Ramgarh, Khagrachari Hill District, Chittagong, Bangladesh.</p>"
    "<p>This initiative aims to distribute improved cookstoves in Khagrachhari, Chittagong, "
    "Bangladesh, to enhance energy efficiency and reduce greenhouse gas emissions through Green "
    "Spark Solutions Ltd., Green Spark Solutions Australia Pty. Ltd., and BKS Carbon Consulting "
    "Pvt. Ltd. We are glad to invite you to a Stakeholder Feedback Round (“SFR”) for project its "
    "planned Gold Standard Project Activities in Khagrachhari, Chittagong, Bangladesh. This project "
    "will seek certification (VERs- Verified Emission Reduction) under the Gold Standard project "
    "Activities “GREEN ICS BANGLADESH PART 2”.</p>"
    "<p>The details of the project scenario for providing access to clean cooking technologies to "
    "end users and consumers in Khagrachhari, Bangladesh are enclosed.</p>"
    + contact(" or call to +88 01308155472. Please use these contact details for providing your "
              "feedback from 25/06/2025 to 24/07/2025 by email, local office, and website page, etc.")
    + "<p>This page is visible from 25/06/2025 to 24/07/2025 for stakeholders/Government "
    "officers/NGOs etc., to review and comments/enquiries as per Gold Standard requirement.</p>"
)

LSC_STEPS = [
    ("users", "In person", "Come to the meeting at the venue on the day, from 2:00 PM."),
    ("globe", "Online", f"Join on Google Meet: {MEET}"),
    ("mail", "By email", "Can't take part? Send your feedback to Pankaj Kumar Rajbangshi "
                         f"(Managing Director) at {EMAIL}."),
]
SFR_STEPS = [
    ("mail", "Email", EMAIL),
    ("phone", "Mobile / WhatsApp", "+8801308155472 or +8801741587494"),
    ("map-pin", "Offline feedback", "70/2, Master Para, Ward No. 04, Ramgarh Municipality, "
                                    "Police Station- Ramgarh, Khagrachari Hill District, Bangladesh"),
]

PART_2 = [
    "Stakeholder meeting for Green ICS Bangladesh Part 2", "Purpose of the meeting",
    "About Green Spark Solutions Australia", "Project baseline", "Project overview",
    "Demonstration of Green ICS", "Benefits for people's livelihoods and well-being",
    "Environmental benefits of ICS", "Idea of project finance",
    "Use of revenue from carbon credits", "Continuous engagement of local stakeholders",
    "Our collaborative partners", "Thank you",
]
PART_3 = [
    "Stakeholder meeting for Green ICS Bangladesh Part 3", "Meeting objectives",
    "About Green Spark Solutions Australia", "Project baseline", "Project overview",
    "Green ICS demonstration", "Benefits for livelihoods and community well-being",
    "Environmental benefits of ICS", "Idea of project finance",
    "Use of revenue from carbon credit sales", "Long-term collaboration with local stakeholders",
    "Our collaborative partners", "Thank you",
]
REVIEW = [
    "Green ICS Bangladesh Part 2: Technical Committee Review", "Overview and objectives",
    "Project location and scale", "Baseline scenario and additionality",
    "Expected GHG emission reductions", "Sustainable development benefits",
    "Sustainable development benefit and the SDGs", "Alignment with Article 6 of the Paris Agreement",
    "Institutional arrangement and timeline", "Safeguards and stakeholder engagement",
    "Demonstration of Green ICS", "Traditional cooking in Khagrachhari District",
    "Stakeholder consultation meeting in Ramgarh",
    "Stakeholder consultation meetings in Matiranga and Mahalchhari",
    "Beneficiary feedback form completion", "Baseline field evidence",
    "Cookstove installation and beneficiary consent in Ramgarh",
    "District administration correspondence", "Upazila administration correspondence",
    "Municipal authority correspondence", "Union-level local administration, part 1",
    "Union-level local administration, part 2", "Thank you",
]

EVENTS = {
    "local-stakeholder-consultations-online-physical-for-khagrachhari": dict(
        short_title="Khagrachhari stakeholder consultation", about=KHAGRACHHARI,
        location="Ramgarh Parishad Auditorium, Ramgarh, Khagrachari Hill District, Chittagong, Bangladesh",
        map_query="Ramgarh Upazila Parishad, Ramgarh, Khagrachari",
        end_time=datetime.time(18, 0), agenda=AGENDA, steps=LSC_STEPS,
        deck=("ics-part-2-consultation", PART_2),
    ),
    "local-stakeholder-consultations-online-physical-for-bagerhat": dict(
        short_title="Bagerhat stakeholder consultation", about=BAGERHAT,
        location="Mongla Upzilla Parishad Auditorium Room, Mongla, Bagerhat District, Khulna, Bangladesh",
        map_query="Mongla Upazila Parishad, Mongla, Bagerhat",
        end_time=datetime.time(18, 0), agenda=AGENDA, steps=LSC_STEPS,
        deck=("ics-part-3-consultation", PART_3),
    ),
    "stakeholder-feedback-round-for-khagrachhari-bangladesh-gold-standard": dict(
        short_title="Khagrachhari feedback round", about=FEEDBACK,
        steps=SFR_STEPS, deck=("ics-part-2-review", REVIEW),
    ),
}


def fill(apps, schema_editor):
    Event = apps.get_model("content", "Event")
    Agenda = apps.get_model("content", "EventAgendaItem")
    Step = apps.get_model("content", "EventStep")
    Slide = apps.get_model("content", "EventSlide")
    for slug, data in EVENTS.items():
        event = Event.objects.filter(slug=slug).first()
        if event is None:
            continue
        data = dict(data)
        agenda, steps = data.pop("agenda", []), data.pop("steps", [])
        folder, alts = data.pop("deck")
        for field, value in data.items():
            setattr(event, field, value)
        event.organiser = ORGANISER
        event.save()
        if not event.agenda_items.exists():
            for n, (at, title) in enumerate(agenda, 1):
                Agenda.objects.create(event=event, at=datetime.time.fromisoformat(at),
                                      title=title, sort_order=n)
        if not event.take_part.exists():
            for n, (icon, title, text) in enumerate(steps, 1):
                Step.objects.create(event=event, icon=icon, title=title, text=text, sort_order=n)
        if not event.slides.exists():
            for n, alt in enumerate(alts, 1):
                Slide.objects.create(event=event, image=f"{folder}/{n:02d}", alt=alt, sort_order=n)


class Migration(migrations.Migration):

    dependencies = [("content", "0049_event_slides")]

    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
