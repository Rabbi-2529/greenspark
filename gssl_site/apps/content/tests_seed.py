"""
Tests for ``manage.py seed_content``.

A fresh install is complete after migrate: every word on the site ships in a
migration. What this command is for is the two invariants a *restored* or
squashed database can be missing -- the three role groups, and a Page row per
route -- so these tests take each one away and watch it come back.
"""

from io import StringIO

from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from apps.console import roles
from apps.website.pages import PAGES, TEMPLATE_PAGES

from .models import Page


def run(*args):
    out = StringIO()
    call_command("seed_content", *args, stdout=out, stderr=out)
    return out.getvalue()


class AMigratedDatabaseTests(TestCase):
    """Nothing to repair, and it says so rather than being silent."""

    def test_check_passes_and_writes_nothing(self):
        before = (Group.objects.count(), Page.objects.count())
        output = run("--check")
        self.assertIn("all three groups are there", output)
        # Counted rather than written down, so deleting a page -- as Phase 6
        # did with the design build's two event pages -- does not leave this
        # asserting a number the site stopped having.
        self.assertIn(f"{Page.objects.count()} rows", output)
        self.assertIn(f"{len(PAGES)} of the site's own pages", output)
        self.assertIn(f"{len(TEMPLATE_PAGES)} standing for a slug route", output)
        self.assertEqual((Group.objects.count(), Page.objects.count()), before)

    def test_it_counts_what_is_actually_in_the_tables(self):
        output = run("--check")
        self.assertIn("26 questions", output)
        self.assertIn("13 policy sections", output)
        self.assertIn("0 posts", output)

    def test_the_slug_routes_are_not_reported_as_leftovers(self):
        """
        The rows for project, album and article pages stand for a family of
        addresses, not for one, so they are not in PAGES -- and must not be
        mistaken for a row left behind by a route that has gone.
        """
        output = run("--check")
        for name in TEMPLATE_PAGES:
            self.assertIn(name, {p.name for p in Page.objects.all()})
            self.assertNotIn(f"no route any more: {name}", output)


class ARestoredDatabaseTests(TestCase):
    """What it is actually for: something a migration left behind is missing."""

    def test_a_missing_role_group_is_reported_then_created(self):
        Group.objects.filter(name=roles.PUBLISHER_GROUP).delete()

        with self.assertRaises(CommandError):
            run("--check")
        self.assertFalse(Group.objects.filter(name=roles.PUBLISHER_GROUP).exists())

        output = run()
        self.assertIn(f"created {roles.PUBLISHER_GROUP}", output)
        self.assertTrue(Group.objects.filter(name=roles.PUBLISHER_GROUP).exists())

    def test_a_missing_page_row_comes_back_with_the_status_the_site_map_states(self):
        offline = next(p for p in PAGES if p.status == "offline")
        Page.objects.filter(name=offline.name).delete()

        with self.assertRaises(CommandError):
            run("--check")

        output = run()
        self.assertIn(f"created 1 row(s): {offline.name}", output)
        row = Page.objects.get(name=offline.name)
        self.assertEqual(row.status, offline.status)
        # It cannot invent the wording, and says so rather than leaving a
        # page with an empty browser title to be found by a search engine.
        self.assertIn("Give each one a title", output)

    def test_running_it_twice_changes_nothing_the_second_time(self):
        Group.objects.filter(name=roles.EDITOR_GROUP).delete()
        run()
        counts = (Group.objects.count(), Page.objects.count())
        run()
        self.assertEqual((Group.objects.count(), Page.objects.count()), counts)

    def test_a_row_for_a_route_that_has_gone_is_reported_and_left_alone(self):
        Page.objects.create(name="a_page_that_went", label="Gone", title="Gone")
        output = run()
        self.assertIn("no route any more: a_page_that_went", output)
        self.assertTrue(Page.objects.filter(name="a_page_that_went").exists())

    def test_a_missing_slug_family_row_is_reported_and_not_guessed(self):
        """
        Its status decides whether a whole section of the site is open, which
        is not something to infer from the existence of a route.
        """
        Page.objects.filter(name="news_article").delete()
        with self.assertRaises(CommandError):
            run("--check")
        output = run()
        self.assertIn("no row for news_article", output)
        self.assertFalse(Page.objects.filter(name="news_article").exists())


class NoDemoContentTests(TestCase):
    """
    There is no --demo, on purpose.

    Everything seeded in this project is Green Spark's own wording. The design
    build's invented articles, events and albums were deliberately left out,
    and a flag that writes plausible-looking text one tick away from being
    published would put them back under another name.
    """

    def test_there_is_no_flag_that_writes_invented_content(self):
        from apps.content.management.commands.seed_content import Command

        parser = Command().create_parser("manage.py", "seed_content")
        flags = {
            flag
            for action in parser._actions
            for flag in action.option_strings
        }
        self.assertNotIn("--demo", flags)
        self.assertNotIn("--sample", flags)

    def test_it_writes_no_content_rows_at_all(self):
        from .models import Album, Event, Post

        before = (Post.objects.count(), Event.objects.count(), Album.objects.count())
        run()
        self.assertEqual(
            (Post.objects.count(), Event.objects.count(), Album.objects.count()),
            before,
        )
