"""Write apps/content/migrations/0032_seed_events.py from the golden HTML.

Run from gssl_site/. The seed values are read out of the page's own markup so
nothing is retyped: the em dashes and curly quotes in three Gold Standard
titles are the kind of thing a transcription gets subtly wrong.
"""
import datetime as dt
import html
import re
from pathlib import Path

g = Path("apps/website/golden/events.html").read_text(encoding="utf-8")
block = g[g.index("<!-- loop:start events -->"):g.index("<!-- loop:end events -->")]
cards = [c for c in block.split("\n") if c.startswith("<article")]
assert len(cards) == 3, len(cards)

rows = []
for c in cards:
    attrs = dict(re.findall(r'data-(start|end|feedback-start|feedback-end)="([^"]*)"', c))
    kind = html.unescape(re.search(r'badge--type">([^<]*)<', c).group(1))
    link = re.search(r'class="stretched" href="([^"]*)"[^>]*>(.*?)</a>', c)
    datetext = html.unescape(re.search(r'<time datetime="[^"]*">([^<]*)</time>', c).group(1))
    at = re.search(r", (\d+):(\d\d) (AM|PM)$", datetext)
    if at:
        hour = int(at.group(1)) % 12 + (12 if at.group(3) == "PM" else 0)
        start_time = "time(%d, %d)" % (hour, int(at.group(2)))
    else:
        start_time = "None"
    loc = re.search(r"</svg><span>(.*?)</span>", c)
    pub = re.search(r">Published ([^<]*)</time>", c)
    rows.append({
        "kind": kind,
        "title": html.unescape(link.group(2)),
        "url": html.unescape(link.group(1)),
        "starts_on": attrs["start"],
        "start_time": start_time,
        "ends_on": attrs.get("end"),
        "fb_start": attrs.get("feedback-start"),
        "fb_end": attrs.get("feedback-end"),
        "location": html.unescape(loc.group(1)) if loc else "",
        "published_on": (dt.datetime.strptime(pub.group(1), "%d %B %Y").date().isoformat()
                         if pub else None),
    })


def as_date(value):
    if not value:
        return "None"
    year, month, day = value.split("-")
    return "date(%d, %d, %d)" % (int(year), int(month), int(day))


def as_text(value):
    assert '"' not in value and chr(92) not in value, value
    return '"' + value + '"'


entries = []
for r in rows:
    entries.append(
        "    dict(\n"
        "        kind=%s,\n" % as_text(r["kind"])
        + "        title=%s,\n" % as_text(r["title"])
        + "        starts_on=%s, start_time=%s, ends_on=%s,\n"
          % (as_date(r["starts_on"]), r["start_time"], as_date(r["ends_on"]))
        + "        feedback_starts_on=%s, feedback_ends_on=%s,\n"
          % (as_date(r["fb_start"]), as_date(r["fb_end"]))
        + "        location=%s,\n" % as_text(r["location"])
        + "        published_on=%s,\n" % as_date(r["published_on"])
        + "        notice_url=%s,\n" % as_text(r["url"])
        + "    ),"
    )

DOC = '''"""
Seed the three consultation notices the Events page carries.

Every value is read out of the page's own markup -- the dates, the venues, the
published dates and the addresses the notices live at -- by
tools/generate_event_seed.py, so none of it is retyped. Three Gold Standard
titles carry an em dash and a pair of curly quotes, which is exactly the kind
of thing a transcription gets subtly wrong.

These three notices are **Green Spark's own**. The six events the design build
showed -- a 2027 Manikganj consultation, a feedback round running to January
2027, a partners' briefing in Dhaka and three more -- were invented (README
S11) and are not seeded. The production pass replaced them on this page with
these three. The two event *detail* templates still hold two of the invented
ones, which is why they stay unlisted and why this phase did not wire them:
see CMS-PLAN.md S6 Phase 6.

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
__ENTRIES__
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
'''

body = DOC.replace("__ENTRIES__", "\n".join(entries)).replace("S11", chr(167) + "11").replace("S6", chr(167) + "6")
Path("apps/content/migrations/0032_seed_events.py").write_text(body, encoding="utf-8", newline="\n")
print("written, %d notices" % len(rows))
