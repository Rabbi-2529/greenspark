"""
Seed the three consultation notices the Events page carries.

Every value is read out of the page's own markup -- the dates, the venues, the
published dates and the addresses the notices live at -- by
tools/generate_event_seed.py, so none of it is retyped. Three Gold Standard
titles carry an em dash and a pair of curly quotes, which is exactly the kind
of thing a transcription gets subtly wrong.

These three notices are **Green Spark's own**. The six events the design build
showed -- a 2027 Manikganj consultation, a feedback round running to January
2027, a partners' briefing in Dhaka and three more -- were invented (README
§11) and are not seeded. The production pass replaced them on this page with
these three. The two event *detail* templates still hold two of the invented
ones, which is why they stay unlisted and why this phase did not wire them:
see CMS-PLAN.md §6 Phase 6.

Each ``notice_url`` is a path on the apex that redirects back to the events
listing today, because the old site's wording for these three notices has not
been recovered (HANDOFF.md, "Broken right now", item 4). Entering the real text
is what makes those links go somewhere; the rows here already carry everything
else about them.

No status is stored. "Closed" is what these dates say today and what they will
keep saying, because all three are in the past.
"""

from datetime import date, time

from django.db import migrations

NOTICES = [
    dict(
        kind="Stakeholder Feedback Round",
        title="Stakeholder Feedback Round for Khagrachhari, Bangladesh — Gold Standard Project Activity “GREEN ICS BANGLADESH PART 2”",
        starts_on=date(2025, 6, 25), start_time=None, ends_on=date(2025, 7, 24),
        feedback_starts_on=date(2025, 6, 25), feedback_ends_on=date(2025, 7, 24),
        location="Open round — by email, WhatsApp or in person",
        published_on=date(2025, 6, 24),
        notice_url="https://greensparksolutions.com/events/green-ics-bangladesh-part-two",
    ),
    dict(
        kind="Local Stakeholder Consultation",
        title="Local Stakeholder Consultations (online & physical) for Bagerhat, Bangladesh — Gold Standard Project Activity “GREEN ICS BANGLADESH PART 3”",
        starts_on=date(2025, 6, 25), start_time=time(14, 0), ends_on=date(2025, 6, 25),
        feedback_starts_on=date(2025, 6, 25), feedback_ends_on=date(2025, 6, 25),
        location="Mongla Upazila Parishad Auditorium, Mongla, Bagerhat District, Khulna, Bangladesh",
        published_on=date(2025, 5, 24),
        notice_url="https://greensparksolutions.com/events/green-ics-bangladesh-part-three",
    ),
    dict(
        kind="Local Stakeholder Consultation",
        title="Local Stakeholder Consultations (online & physical) for Khagrachhari, Bangladesh — Gold Standard Project Activity “GREEN ICS BANGLADESH PART 2”",
        starts_on=date(2025, 6, 18), start_time=time(14, 0), ends_on=date(2025, 6, 18),
        feedback_starts_on=date(2025, 6, 18), feedback_ends_on=date(2025, 6, 18),
        location="Ramgarh Parishad Auditorium, Ramgarh, Khagrachhari Hill District, Chittagong, Bangladesh",
        published_on=date(2025, 5, 17),
        notice_url="https://greensparksolutions.com/events/green-ics-bangladesh",
    ),
]


def seed(apps, schema_editor):
    Event = apps.get_model("content", "Event")
    Event.objects.bulk_create([Event(published=True, **notice) for notice in NOTICES])


def unseed(apps, schema_editor):
    Event = apps.get_model("content", "Event")
    Event.objects.filter(
        notice_url__in=[notice["notice_url"] for notice in NOTICES]
    ).delete()


class Migration(migrations.Migration):

    dependencies = [("content", "0031_event")]

    operations = [migrations.RunPython(seed, unseed)]
