"""
Put the feedback and grievance page on the site.

It has been OFFLINE since Phase 2, and the reason it was switched off stopped
being true in Phase 8. The design build's form posted to ``#`` and thanked the
visitor without sending anything, so a page that looked like a grievance
channel and silently swallowed grievances was worse than no page, and every
"give feedback" button was pointed at the contact form instead.

Phase 8 built the real one: a ``Feedback`` record with a reference the sender
can quote, attachments stored outside the web root so a photograph of a person
cannot be fetched by URL, a throttle, an email, and a read-only screen in the
console where staff answer it. Thirty tests drive it, and they work by
switching this very row live first.

So it goes live. It stays out of the navigation -- GSSL asked for "Give
feedback" to come out of the header, the mobile menu and the events hero --
and is reached from an event's own page.

Gold Standard expects a project to keep a channel open for comment and to
answer what comes in. This row is what makes that channel exist; somebody
still has to read it.
"""

from django.db import migrations


def open_the_channel(apps, schema_editor):
    Page = apps.get_model("content", "Page")
    Page.objects.filter(name="feedback").update(status="live")


def shut_it(apps, schema_editor):
    Page = apps.get_model("content", "Page")
    Page.objects.filter(name="feedback").update(status="offline")


class Migration(migrations.Migration):

    dependencies = [("content", "0041_real_event_pages_go_live")]

    operations = [migrations.RunPython(open_the_channel, shut_it)]
