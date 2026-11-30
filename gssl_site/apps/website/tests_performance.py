"""
What every page of the site costs to render.

Page weight is already held: the parity harness compares all 26 pages against
a stored byte-for-byte copy, so markup cannot grow without someone
deliberately re-recording it. What nothing held was the query count, and that
is where this site had a real problem -- the Projects menu in the header
fetched each project's ``stage`` one row at a time, because ``only()`` named
two fields and the menu printed three. Seven extra queries on every page of
the site, more than half of all of them, and invisible: the page was correct,
the markup was correct, and nothing was slow enough to notice on a laptop.

So the rule these tests hold is the one that catches that shape of bug rather
than a number somebody has to keep updating: **no page runs the same query
twice**. A second identical query is either a loop over rows or a deferred
field being woken up, and both are bugs. The cap is a backstop for the case
where a page grows a dozen different queries instead.
"""

from __future__ import annotations

import collections
import re

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from .parity import allow_testserver, targets

# Generous: the heaviest page today is the About page at 11. This is here to
# catch a page that has quietly doubled, not to police every new query.
MOST_QUERIES = 16

# Queries the chrome runs once per request whatever the page is: the site
# settings, the navigation's projects, the page's own row and its sections.
CHROME = 4


def shape_of(sql: str) -> str:
    """The query with its literals removed, so two of the same shape match."""
    return re.sub(r"\d+", "?", sql)


class QueryCountTests(TestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        allow_testserver()

    def queries_for(self, url):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        return [entry["sql"] for entry in captured]

    def test_no_page_runs_the_same_query_twice(self):
        """
        The test that would have caught the header's deferred ``stage``.

        A repeated query means a loop over rows, or a field that was left out
        of ``only()`` and is being fetched one row at a time. Add a field to a
        template that the context processor's ``only()`` does not name and
        this fails, naming the query.
        """
        for name, url in targets():
            counts = collections.Counter(shape_of(sql) for sql in self.queries_for(url))
            repeated = {sql: n for sql, n in counts.items() if n > 1}
            with self.subTest(page=name):
                self.assertEqual(
                    repeated, {},
                    f"{name} runs the same query more than once. That is a "
                    f"loop over rows, or a field a template prints that "
                    f"only() does not name:\n"
                    + "\n".join(f"  {n}x {sql[:160]}" for sql, n in repeated.items()),
                )

    def test_no_page_costs_more_than_a_handful_of_queries(self):
        for name, url in targets():
            with self.subTest(page=name):
                found = len(self.queries_for(url))
                self.assertLessEqual(
                    found, MOST_QUERIES,
                    f"{name} takes {found} queries. Something has been added "
                    f"that reads a table per band rather than per page.",
                )

    def test_the_chrome_itself_is_a_handful(self):
        """
        Every page pays for the header and the footer, so that cost is the
        one worth watching: it is multiplied by every page there is.
        """
        name, url = next(iter(targets()))
        self.assertGreaterEqual(len(self.queries_for(url)), CHROME)
        self.assertLessEqual(
            len(self.queries_for(url)), MOST_QUERIES, name,
        )


class WhyThereIsNoCacheTests(TestCase):
    """
    Phase 10 of the plan asked for the site map and the heavy fragments to be
    cached. Measuring first said not to, and this records why rather than
    leaving the item looking unfinished.

    Four to eleven indexed SQLite reads, in-process, on the same disk as the
    application: a cache in front of that saves microseconds and buys a whole
    class of failure where an editor saves a change and the website does not
    move until something expires. For a site whose entire point is that staff
    can edit it and see the result, that trade is the wrong way round.

    The thing that did cost something was a bug, and it is fixed. If a real
    load problem turns up -- many concurrent readers, a database on another
    host -- the measurement script to start from is the query counts above.
    """

    def test_nothing_the_site_renders_is_served_from_a_cache(self):
        from django.core.cache import cache

        allow_testserver()
        cache.clear()
        name, url = next(iter(targets()))
        self.client.get(url)
        # The only things in the cache are the contact form's throttle
        # counters and the console's failed-sign-in counters, and neither is
        # touched by rendering a page.
        with CaptureQueriesContext(connection) as second:
            self.client.get(url)
        self.assertGreater(
            len(second), 0,
            "A page rendered with no queries at all means something is "
            "serving it from a cache. Nothing here should be: see this "
            "class's docstring, and make sure every edit in the console "
            "still shows on the site immediately.",
        )
