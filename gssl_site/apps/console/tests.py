"""
Tests for the console.

The ones that matter most are the access tests: a panel that edits the live
site must never be reachable without a staff account and the right role, and
"we remembered the mixin on every view" is not something to take on trust. The
walk over the registry checks every registered module, so a content module
added in a later phase is covered the day it is registered.
"""

from __future__ import annotations

import datetime
import io
import json
import re
import shutil
import tempfile
import time
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils.html import escape

from apps.content.models import Album, AlbumImage, Page

from apps.website.models import Enquiry

from . import roles
from .mixins import REMEMBER_KEY, SEEN_KEY
from .models import AuditEntry, Revision
from .registry import registry

User = get_user_model()

CONSOLE = "/" + settings.CONSOLE_URL


def make_user(username, rank=roles.EDITOR, *, staff=True, active=True, password="Pw-console-7781"):
    user = User.objects.create_user(
        username=username, email=f"{username}@example.test", password=password,
    )
    user.is_staff = staff
    user.is_active = active
    user.save()
    for name, group_rank in roles.GROUP_RANKS.items():
        if group_rank == rank:
            group, _ = Group.objects.get_or_create(name=name)
            user.groups.add(group)
    return user


class ConsoleUrls:
    """Every console URL, built from the registry rather than written twice."""

    @staticmethod
    def read_only() -> list[str]:
        urls = [reverse("console:dashboard"), reverse("console:password_change")]
        for module in registry.all():
            urls.append(module.url())
            urls.append(reverse("console:data", args=[module.slug]))
            if module.can_create and not module.readonly:
                urls.append(module.create_url())
        return urls


# --- Access -----------------------------------------------------------------

class AccessTests(TestCase):
    """Nothing in the console opens without a staff account."""

    @classmethod
    def setUpTestData(cls):
        cls.editor = make_user("editor")

    def test_every_console_page_redirects_an_anonymous_visitor(self):
        for url in ConsoleUrls.read_only():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302, url)
                self.assertIn(reverse("console:login"), response["Location"])

    def test_the_sign_in_page_itself_is_open(self):
        self.assertEqual(self.client.get(reverse("console:login")).status_code, 200)

    def test_a_non_staff_account_is_refused_exactly_like_a_wrong_password(self):
        """
        The form must not reveal which addresses have accounts, so a real
        account without staff access and a wrong password have to come back
        saying the same thing.
        """
        make_user("visitor", staff=False)
        url = reverse("console:login")

        non_staff = self.client.post(url, {"username": "visitor", "password": "Pw-console-7781"})
        self.assertEqual(non_staff.status_code, 200)
        self.assertFalse(non_staff.context["user"].is_authenticated)

        wrong_password = Client().post(url, {"username": "editor", "password": "not-the-password"})
        self.assertEqual(
            list(non_staff.context["form"].non_field_errors()),
            list(wrong_password.context["form"].non_field_errors()),
        )

    def test_an_inactive_staff_account_cannot_sign_in(self):
        make_user("retired", active=False)
        response = self.client.post(
            reverse("console:login"),
            {"username": "retired", "password": "Pw-console-7781"},
        )
        self.assertFalse(response.context["user"].is_authenticated)

    def test_a_staff_account_signs_in_and_reaches_the_overview(self):
        ok = self.client.login(username="editor", password="Pw-console-7781")
        self.assertTrue(ok)
        response = self.client.get(reverse("console:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Dashboard")

    def test_an_unknown_module_is_404(self):
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(f"{CONSOLE}not-a-module/").status_code, 404)

    def test_signing_in_is_logged_and_so_is_failing(self):
        url = reverse("console:login")
        # Separate clients: once signed in, the sign-in page redirects away
        # rather than taking another attempt.
        Client().post(url, {"username": "editor", "password": "Pw-console-7781"})
        Client().post(url, {"username": "editor", "password": "wrong"})

        self.assertTrue(AuditEntry.objects.filter(action=AuditEntry.LOGIN).exists())
        failed = AuditEntry.objects.filter(action=AuditEntry.LOGIN_FAILED).first()
        self.assertIsNotNone(failed)
        self.assertIn("editor", failed.note)

    def test_a_signed_in_account_is_sent_on_from_the_sign_in_page(self):
        self.client.force_login(self.editor)
        response = self.client.get(reverse("console:login"))
        self.assertRedirects(response, reverse("console:dashboard"))


class RoleTests(TestCase):
    """A role opens exactly what it should and nothing more."""

    @classmethod
    def setUpTestData(cls):
        cls.reader = make_user("reader", roles.VIEWER)
        cls.editor = make_user("editor", roles.EDITOR)
        cls.publisher = make_user("publisher", roles.PUBLISHER)
        cls.admin = make_user("boss", roles.ADMINISTRATOR)
        cls.enquiry = Enquiry.objects.create(
            name="Rahim", email="rahim@example.test", subject="general",
            message="Please tell me about the cookstove programme.",
        )

    def test_ranks_come_from_groups(self):
        self.assertEqual(roles.rank_of(self.reader), roles.VIEWER)
        self.assertEqual(roles.rank_of(self.editor), roles.EDITOR)
        self.assertEqual(roles.rank_of(self.publisher), roles.PUBLISHER)
        self.assertEqual(roles.rank_of(self.admin), roles.ADMINISTRATOR)

    def test_a_new_staff_account_with_no_group_can_change_nothing(self):
        self.assertEqual(roles.rank_of(make_user("fresh", rank=None)), roles.VIEWER)

    def test_a_superuser_ranks_as_an_administrator(self):
        root = User.objects.create_superuser("root", "root@example.test", "Pw-console-7781")
        self.assertEqual(roles.rank_of(root), roles.ADMINISTRATOR)

    def test_an_editor_cannot_open_staff_accounts(self):
        self.client.force_login(self.editor)
        response = self.client.get(registry.get("staff").url())
        self.assertEqual(response.status_code, 403)

    def test_an_administrator_can_open_staff_accounts(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(registry.get("staff").url()).status_code, 200)

    def test_an_editor_cannot_open_the_activity_log(self):
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(registry.get("activity").url()).status_code, 403)

    def test_a_reader_sees_no_sections(self):
        self.client.force_login(self.reader)
        response = self.client.get(reverse("console:dashboard"))
        self.assertContains(response, "needs to give it a role")

    def test_the_sidebar_only_lists_what_the_account_may_open(self):
        self.client.force_login(self.editor)
        body = self.client.get(reverse("console:dashboard")).content.decode()
        self.assertIn(registry.get("enquiries").url(), body)
        self.assertNotIn(registry.get("staff").url(), body)

    def test_the_menu_offers_every_list_the_account_may_open(self):
        """
        Green Spark asked for the lists in the menu itself -- Gallery with
        Albums and Photographs under it, and the same for Projects, Events and
        the FAQ -- rather than having to go in through a page to reach them.
        For a while the menu left out anything that belonged to a page, which
        is what they were asking about.
        """
        self.client.force_login(self.admin)
        body = self.client.get(reverse("console:dashboard")).content.decode()
        # Divisions, districts and upazilas are on the Regions page instead.
        missing = [m.slug for m in registry.all() if m.url() not in body and not m.nav_parent]
        self.assertEqual(missing, [])
        for group in ("Gallery", "Events", "Projects", "FAQ", "Home page"):
            with self.subTest(group=group):
                self.assertIn(f">{group}</span>", body)

    def test_every_list_in_the_menu_has_a_create_beside_it(self):
        """
        The panel Green Spark had before put "Survey List" and "Create
        Survey" side by side, and they asked for that back: adding one is the
        other half of what a menu is for.
        """
        self.client.force_login(self.admin)
        body = self.client.get(reverse("console:dashboard")).content.decode()
        for slug in ("clients", "surveys", "products", "sales", "albums", "events"):
            with self.subTest(slug=slug):
                module = registry.get(slug)
                self.assertIn(f"{module.label_plural} list", body)
                self.assertIn(module.create_url(), body)
                self.assertIn(f"Create {module.label}", body)

    def test_a_record_there_is_only_one_of_has_no_create(self):
        """A page's own wording is one row; "Create home page" is nonsense."""
        self.client.force_login(self.admin)
        body = self.client.get(reverse("console:dashboard")).content.decode()
        self.assertNotIn("Create Home page", body)
        self.assertNotIn("Home page list", body)

    def test_an_account_that_may_not_create_is_not_offered_it(self):
        self.client.force_login(self.editor)
        body = self.client.get(reverse("console:dashboard")).content.decode()
        # An editor may not open clients at all, let alone add one.
        self.assertNotIn("Create client", body)

    def test_the_web_menu_is_the_pages_and_their_settings(self):
        self.client.force_login(self.admin)
        body = self.client.get(reverse("console:page", args=["gallery"])).content.decode()
        self.assertIn("Bands on this page", body)
        self.assertIn("Browser title", body)

    def test_an_enquiry_is_never_editable_through_a_form(self):
        """
        There is no form for one, and asking for the edit address gives the
        record read-only rather than a refusal -- which is what Phase 9 did
        for every module whose edit rank is above its view rank. The
        guarantee is unchanged: nothing anywhere can rewrite what somebody
        sent us.
        """
        self.client.force_login(self.publisher)
        module = registry.get("enquiries")
        response = self.client.get(
            reverse("console:edit", args=["enquiries", self.enquiry.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], module.view_url(self.enquiry.pk))

        read_only = self.client.get(module.view_url(self.enquiry.pk))
        self.assertEqual(read_only.status_code, 200)
        self.assertNotIn("<form", read_only.content.decode().split("cns-facts")[1])

    def test_an_enquiry_cannot_be_created_or_deleted_in_the_console(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(registry.get("enquiries").create_url()).status_code, 403)
        self.assertEqual(
            self.client.get(reverse("console:delete", args=["enquiries", self.enquiry.pk])).status_code,
            403,
        )


class SessionTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.editor = make_user("editor")

    def test_an_idle_session_is_signed_out(self):
        self.client.force_login(self.editor)
        session = self.client.session
        session[SEEN_KEY] = int(time.time()) - settings.CONSOLE_IDLE_SECONDS - 10
        session.save()

        response = self.client.get(reverse("console:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("timeout=1", response["Location"])
        self.assertTrue(
            AuditEntry.objects.filter(action=AuditEntry.LOGOUT, note="idle timeout").exists()
        )

    def test_a_session_in_use_is_not_signed_out(self):
        self.client.force_login(self.editor)
        session = self.client.session
        session[SEEN_KEY] = int(time.time()) - 30
        session.save()
        self.assertEqual(self.client.get(reverse("console:dashboard")).status_code, 200)

    def test_the_timeout_page_says_so(self):
        response = self.client.get(reverse("console:login") + "?timeout=1")
        self.assertContains(response, "sat idle")

    def sign_in(self, remember: bool):
        data = {"username": "editor", "password": "Pw-console-7781"}
        if remember:
            data["remember"] = "on"
        response = self.client.post(reverse("console:login"), data)
        self.assertEqual(response.status_code, 302)
        return self.client.session

    def test_the_sign_in_form_offers_remember_me(self):
        self.assertContains(self.client.get(reverse("console:login")), 'name="remember"')

    def test_remember_me_keeps_the_session_past_the_browser_and_the_idle_clock(self):
        session = self.sign_in(remember=True)
        self.assertTrue(session.get(REMEMBER_KEY))
        self.assertFalse(session.get_expire_at_browser_close())
        self.assertEqual(session.get_expiry_age(), settings.CONSOLE_REMEMBER_SECONDS)

        session[SEEN_KEY] = int(time.time()) - settings.CONSOLE_IDLE_SECONDS - 10
        session.save()
        self.assertEqual(self.client.get(reverse("console:dashboard")).status_code, 200)

    def test_without_it_the_session_ends_with_the_browser_and_still_idles_out(self):
        session = self.sign_in(remember=False)
        self.assertIsNone(session.get(REMEMBER_KEY))
        self.assertTrue(session.get_expire_at_browser_close())

        session[SEEN_KEY] = int(time.time()) - settings.CONSOLE_IDLE_SECONDS - 10
        session.save()
        response = self.client.get(reverse("console:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("timeout=1", response["Location"])


@override_settings(CONSOLE_LOGIN_MAX_ATTEMPTS=3)
class LoginThrottleTests(TestCase):

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        make_user("editor")

    def test_repeated_failures_stop_being_answered(self):
        url = reverse("console:login")
        for _ in range(3):
            self.client.post(url, {"username": "editor", "password": "wrong"})

        response = self.client.post(url, {"username": "editor", "password": "wrong"})
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "Too many sign-in attempts", status_code=429)

    def test_the_lockout_holds_even_with_the_right_password(self):
        url = reverse("console:login")
        for _ in range(3):
            self.client.post(url, {"username": "editor", "password": "wrong"})

        response = self.client.post(url, {"username": "editor", "password": "Pw-console-7781"})
        self.assertEqual(response.status_code, 429)
        self.assertFalse(response.context["user"].is_authenticated)

    def test_a_different_address_is_not_locked_out(self):
        url = reverse("console:login")
        for _ in range(3):
            self.client.post(url, {"username": "editor", "password": "wrong"})

        make_user("other")
        response = self.client.post(url, {"username": "other", "password": "Pw-console-7781"})
        self.assertEqual(response.status_code, 302)


# --- The generic list -------------------------------------------------------

class ListTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.editor = make_user("editor")
        for index in range(7):
            Enquiry.objects.create(
                name=f"Person {index}",
                email=f"p{index}@example.test",
                subject="partnership" if index % 2 else "general",
                enquiry_type="partner" if index % 2 else "community",
                message=f"Message number {index}",
                handled=index < 2,
            )
        Enquiry.objects.create(
            name="Unmistakable Name", email="unique@example.test",
            subject="press", message="A press question.",
        )

    def setUp(self):
        self.client.force_login(self.editor)
        self.url = registry.get("enquiries").url()

    def test_the_list_renders_with_its_rows(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Unmistakable Name")

    def test_search_narrows_the_list(self):
        response = self.client.get(self.url, {"q": "Unmistakable"})
        self.assertEqual(len(response.context["rows"]), 1)

    def test_search_in_the_message_body_works(self):
        response = self.client.get(self.url, {"q": "press question"})
        self.assertEqual(len(response.context["rows"]), 1)

    def test_a_boolean_filter_narrows_the_list(self):
        response = self.client.get(self.url, {"handled": "1"})
        self.assertEqual(len(response.context["rows"]), 2)

    def test_a_choice_filter_narrows_the_list(self):
        response = self.client.get(self.url, {"subject": "press"})
        self.assertEqual(len(response.context["rows"]), 1)

    def test_a_filter_value_that_is_not_a_choice_is_ignored(self):
        response = self.client.get(self.url, {"subject": "../etc/passwd"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["rows"]), Enquiry.objects.count())

    def test_sorting_by_a_listed_column_works(self):
        response = self.client.get(self.url, {"sort": "name", "dir": "asc"})
        names = [row["object"].name for row in response.context["rows"]]
        self.assertEqual(names, sorted(names))

    def test_sorting_by_anything_else_is_ignored(self):
        response = self.client.get(self.url, {"sort": "password", "dir": "asc"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["sort"], "")

    @override_settings(CONSOLE_PER_PAGE=3)
    def test_the_list_pages(self):
        response = self.client.get(self.url)
        self.assertEqual(len(response.context["rows"]), 3)
        self.assertTrue(response.context["page_obj"].has_next())

    @override_settings(CONSOLE_PER_PAGE=3)
    def test_the_search_is_carried_across_pages(self):
        response = self.client.get(self.url, {"q": "Person", "sort": "name", "dir": "desc"})
        carried = response.context["carried"]
        self.assertIn("q=Person", carried)
        self.assertIn("sort=name", carried)
        self.assertNotIn("page=", carried)

    def test_an_empty_search_says_so(self):
        response = self.client.get(self.url, {"q": "nothing matches this"})
        self.assertContains(response, "Nothing matches that search")


class ClientListTests(TestCase):
    """
    The client list Green Spark asked for: titled filters that include the
    installation date and male or female, fifty to a page, and a results
    block the page can swap in as the filters change.
    """

    @classmethod
    def setUpTestData(cls):
        from datetime import date

        from apps.operations.models import Client as HouseholdClient

        cls.admin = make_user("list-admin", rank=roles.ADMINISTRATOR)
        HouseholdClient.objects.create(name="Early household", sex="female",
                                       date_of_installation=date(2025, 1, 10))
        HouseholdClient.objects.create(name="Late household", sex="male",
                                       date_of_installation=date(2025, 3, 20))
        HouseholdClient.objects.create(name="Not yet installed", sex="female")
        cls.url = registry.get("clients").url()

    def setUp(self):
        self.client.force_login(self.admin)

    def names(self, **params) -> list[str]:
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return sorted(row["object"].name for row in response.context["rows"])

    def test_the_filters_have_a_title_and_the_results_a_block_of_their_own(self):
        body = self.client.get(self.url).content.decode()
        self.assertIn('id="cns-filters-title"', body)
        self.assertIn("data-cns-results", body)
        self.assertIn('name="installed_from"', body)
        self.assertIn("Male or female", body)

    def test_installed_dates_filter_both_ends(self):
        self.assertEqual(self.names(installed_from="2025-02-01"), ["Late household"])
        self.assertEqual(self.names(installed_to="2025-02-01"), ["Early household"])
        self.assertEqual(
            self.names(installed_from="2025-01-01", installed_to="2025-12-31"),
            ["Early household", "Late household"],
        )

    def test_a_date_that_is_not_one_is_ignored(self):
        self.assertEqual(len(self.names(installed_from="soon")), 3)

    def test_male_or_female(self):
        self.assertEqual(self.names(sex="male"), ["Late household"])
        self.assertEqual(self.names(sex="female"), ["Early household", "Not yet installed"])

    def test_the_date_range_is_carried_to_the_next_page_and_the_export(self):
        response = self.client.get(self.url, {"installed_from": "2025-01-01"})
        self.assertIn("installed_from=2025-01-01", response.context["carried"])
        export = self.client.get(registry.get("clients").export_url(), {"installed_from": "2025-02-01"})
        self.assertIn("Late household", export.content.decode())
        self.assertNotIn("Early household", export.content.decode())

    def test_fifty_to_a_page(self):
        self.assertEqual(settings.CONSOLE_PER_PAGE, 50)


class DataFeedTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.editor = make_user("editor")
        Enquiry.objects.create(
            name="Feed Person", email="feed@example.test", subject="general",
            message="A question.",
        )

    def setUp(self):
        self.client.force_login(self.editor)

    def test_the_feed_answers_json_in_the_expected_shape(self):
        response = self.client.get(reverse("console:data", args=["enquiries"]), {"draw": "3"})
        self.assertEqual(response.status_code, 200)
        payload = json.loads(response.content)
        self.assertEqual(payload["draw"], "3")
        self.assertEqual(payload["recordsTotal"], 1)
        self.assertEqual(payload["recordsFiltered"], 1)
        self.assertEqual(len(payload["data"]), 1)
        self.assertIn("cells", payload["data"][0])

    def test_the_feed_respects_a_search(self):
        payload = json.loads(
            self.client.get(
                reverse("console:data", args=["enquiries"]), {"search[value]": "nope"}
            ).content
        )
        self.assertEqual(payload["recordsTotal"], 1)
        self.assertEqual(payload["recordsFiltered"], 0)

    def test_the_feed_caps_how_much_it_will_hand_over(self):
        payload = json.loads(
            self.client.get(
                reverse("console:data", args=["enquiries"]), {"length": "100000"}
            ).content
        )
        self.assertLessEqual(len(payload["data"]), 200)

    def test_bad_paging_is_rejected(self):
        response = self.client.get(
            reverse("console:data", args=["enquiries"]), {"start": "abc"}
        )
        self.assertEqual(response.status_code, 400)


# --- Writing ----------------------------------------------------------------

class PublishSwitchTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.editor = make_user("editor")
        cls.enquiry = Enquiry.objects.create(
            name="Nasrin", email="nasrin@example.test", subject="general",
            message="A question about stoves.",
        )

    def test_the_switch_marks_an_enquiry_answered_and_logs_it(self):
        self.client.force_login(self.editor)
        response = self.client.post(
            reverse("console:publish", args=["enquiries", self.enquiry.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.enquiry.refresh_from_db()
        self.assertTrue(self.enquiry.handled)

        entry = AuditEntry.objects.filter(action=AuditEntry.PUBLISH).first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.module, "enquiries")
        self.assertEqual(entry.changes["handled"], {"from": False, "to": True})

    def test_the_switch_flips_back(self):
        self.enquiry.handled = True
        self.enquiry.save()
        self.client.force_login(self.editor)
        self.client.post(reverse("console:publish", args=["enquiries", self.enquiry.pk]))
        self.enquiry.refresh_from_db()
        self.assertFalse(self.enquiry.handled)
        self.assertTrue(AuditEntry.objects.filter(action=AuditEntry.UNPUBLISH).exists())

    def test_the_switch_is_post_only(self):
        self.client.force_login(self.editor)
        response = self.client.get(
            reverse("console:publish", args=["enquiries", self.enquiry.pk])
        )
        self.assertEqual(response.status_code, 405)

    def test_a_reader_cannot_use_the_switch(self):
        self.client.force_login(make_user("reader", roles.VIEWER))
        response = self.client.post(
            reverse("console:publish", args=["enquiries", self.enquiry.pk])
        )
        self.assertEqual(response.status_code, 403)
        self.enquiry.refresh_from_db()
        self.assertFalse(self.enquiry.handled)

    def test_a_module_with_nothing_to_publish_answers_404(self):
        self.client.force_login(make_user("boss", roles.ADMINISTRATOR))
        response = self.client.post(
            reverse("console:publish", args=["staff", self.editor.pk])
        )
        self.assertEqual(response.status_code, 403)


class StaffModuleTests(TestCase):
    """The one module Phase 1 can write, so it is where the form stack is proved."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("boss", roles.ADMINISTRATOR)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_the_create_form_renders(self):
        response = self.client.get(registry.get("staff").create_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Password again")

    def test_creating_an_account_sets_its_role_and_logs_it(self):
        response = self.client.post(registry.get("staff").create_url(), {
            "username": "shamima",
            "email": "shamima@example.test",
            "first_name": "Shamima",
            "last_name": "Akter",
            "password1": "Console-pw-4417",
            "password2": "Console-pw-4417",
            "role": str(roles.PUBLISHER),
            "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)

        made = User.objects.get(username="shamima")
        self.assertTrue(made.is_staff)
        self.assertEqual(roles.rank_of(made), roles.PUBLISHER)
        self.assertTrue(made.check_password("Console-pw-4417"))

        entry = AuditEntry.objects.filter(action=AuditEntry.CREATE).first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.module, "staff")

    def test_a_weak_password_is_refused(self):
        response = self.client.post(registry.get("staff").create_url(), {
            "username": "weak", "email": "weak@example.test",
            "password1": "password", "password2": "password",
            "role": str(roles.EDITOR), "is_active": "on",
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username="weak").exists())

    def test_mismatched_passwords_are_refused(self):
        response = self.client.post(registry.get("staff").create_url(), {
            "username": "mismatch", "email": "m@example.test",
            "password1": "Console-pw-4417", "password2": "Console-pw-4418",
            "role": str(roles.EDITOR), "is_active": "on",
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username="mismatch").exists())

    def test_changing_a_role_moves_the_account_between_groups(self):
        target = make_user("mover", roles.EDITOR)
        response = self.client.post(registry.get("staff").edit_url(target.pk), {
            "username": "mover", "email": "mover@example.test",
            "first_name": "", "last_name": "",
            "role": str(roles.PUBLISHER), "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)
        target.refresh_from_db()
        self.assertEqual(roles.rank_of(target), roles.PUBLISHER)
        self.assertEqual(
            target.groups.filter(name__in=roles.GROUP_RANKS).count(), 1,
            "an account must hold exactly one role group",
        )

    def test_the_change_is_logged_with_a_diff(self):
        target = make_user("tracked", roles.EDITOR)
        self.client.post(registry.get("staff").edit_url(target.pk), {
            "username": "tracked", "email": "new@example.test",
            "first_name": "New", "last_name": "",
            "role": str(roles.EDITOR), "is_active": "on",
        })
        entry = AuditEntry.objects.filter(action=AuditEntry.UPDATE).first()
        self.assertIsNotNone(entry)
        self.assertIn("email", entry.changes)
        self.assertEqual(entry.changes["email"]["to"], "new@example.test")

    def test_an_administrator_can_set_someone_elses_password(self):
        target = make_user("forgetful", roles.EDITOR)
        response = self.client.post(
            reverse("console:staff_password", args=[target.pk]),
            {"new_password1": "Console-pw-9931", "new_password2": "Console-pw-9931"},
        )
        self.assertEqual(response.status_code, 302)
        target.refresh_from_db()
        self.assertTrue(target.check_password("Console-pw-9931"))

    def test_an_editor_cannot_set_anyone_elses_password(self):
        target = make_user("target", roles.EDITOR)
        self.client.force_login(make_user("editor", roles.EDITOR))
        response = self.client.post(
            reverse("console:staff_password", args=[target.pk]),
            {"new_password1": "Console-pw-9931", "new_password2": "Console-pw-9931"},
        )
        self.assertEqual(response.status_code, 403)
        target.refresh_from_db()
        self.assertFalse(target.check_password("Console-pw-9931"))

    def test_deleting_an_account_asks_first(self):
        target = make_user("goner", roles.EDITOR)
        response = self.client.get(registry.get("staff").delete_url(target.pk))
        self.assertContains(response, "cannot be undone")
        self.assertTrue(User.objects.filter(pk=target.pk).exists())

    def test_deleting_an_account_on_post_removes_it_and_logs_it(self):
        target = make_user("goner", roles.EDITOR)
        response = self.client.post(registry.get("staff").delete_url(target.pk))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(User.objects.filter(pk=target.pk).exists())
        self.assertTrue(AuditEntry.objects.filter(action=AuditEntry.DELETE).exists())

    def test_the_activity_log_survives_the_account_that_made_it(self):
        target = make_user("ghost", roles.EDITOR)
        self.client.force_login(target)
        self.client.post(reverse("console:logout"))
        self.client.force_login(self.admin)
        self.client.post(registry.get("staff").delete_url(target.pk))

        entry = AuditEntry.objects.filter(actor_label="ghost").first()
        self.assertIsNotNone(entry)
        self.assertIsNone(entry.actor)
        self.assertEqual(entry.actor_label, "ghost")


class ReorderTests(TestCase):
    """
    No module is drag-ordered yet — the first ones arrive with the content
    models in Phase 3 — so these pin down the refusals, which is where the
    endpoint can do harm.
    """

    def setUp(self):
        self.admin = make_user("boss", roles.ADMINISTRATOR)
        self.client.force_login(self.admin)

    def post_order(self, slug, payload):
        return self.client.post(
            reverse("console:reorder", args=[slug]),
            data=payload, content_type="application/json",
        )

    def test_a_module_without_an_order_field_refuses_to_reorder(self):
        response = self.post_order("staff", json.dumps({"ids": [self.admin.pk]}))
        self.assertEqual(response.status_code, 404)

    def test_a_read_only_module_cannot_be_reordered(self):
        response = self.post_order("enquiries", json.dumps({"ids": [1]}))
        self.assertEqual(response.status_code, 403)

    def test_a_body_that_is_not_json_is_rejected(self):
        from unittest import mock
        with mock.patch.object(registry.get("staff"), "order_field", "id"):
            response = self.post_order("staff", "not json at all")
        self.assertEqual(response.status_code, 400)

    def test_an_order_naming_rows_that_do_not_exist_is_rejected(self):
        from unittest import mock
        with mock.patch.object(registry.get("staff"), "order_field", "id"):
            response = self.post_order("staff", json.dumps({"ids": [self.admin.pk, 999999]}))
        self.assertEqual(response.status_code, 400)

    def test_reordering_is_post_only(self):
        response = self.client.get(reverse("console:reorder", args=["staff"]))
        self.assertEqual(response.status_code, 405)


# --- The audit log ----------------------------------------------------------

class AuditTests(TestCase):

    def test_a_password_value_is_never_written_to_the_log(self):
        self.client.force_login(make_user("boss", roles.ADMINISTRATOR))
        secret = "Console-pw-7788"
        self.client.post(registry.get("staff").create_url(), {
            "username": "logged", "email": "logged@example.test",
            "password1": secret, "password2": secret,
            "role": str(roles.EDITOR), "is_active": "on",
        })
        for entry in AuditEntry.objects.all():
            self.assertNotIn(secret, json.dumps(entry.changes))
            self.assertNotIn(secret, entry.note)

    def test_a_failed_log_write_never_loses_the_edit(self):
        from unittest import mock
        from . import audit

        self.client.force_login(make_user("boss", roles.ADMINISTRATOR))
        with mock.patch.object(
            audit.AuditEntry.objects, "create", side_effect=RuntimeError("database gone")
        ):
            response = self.client.post(registry.get("staff").create_url(), {
                "username": "saved-anyway", "email": "s@example.test",
                "password1": "Console-pw-5512", "password2": "Console-pw-5512",
                "role": str(roles.EDITOR), "is_active": "on",
            })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="saved-anyway").exists())


# --- Security headers and template hygiene ---------------------------------

class ConsoleSecurityTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.editor = make_user("editor")

    def test_console_pages_carry_the_console_policy(self):
        self.client.force_login(self.editor)
        response = self.client.get(reverse("console:dashboard"))
        header = response.headers.get(
            "Content-Security-Policy", response.headers.get("Content-Security-Policy-Report-Only", "")
        )
        self.assertEqual(header, settings.CONTENT_SECURITY_POLICY_CONSOLE)
        self.assertIn("blob:", header)

    def test_the_console_policy_still_forbids_inline_script(self):
        self.assertIn("script-src 'self'", settings.CONTENT_SECURITY_POLICY_CONSOLE)
        self.assertNotIn("unsafe-inline", settings.CONTENT_SECURITY_POLICY_CONSOLE.split("style-src")[0])

    def test_the_website_policy_is_unchanged_by_the_console(self):
        response = self.client.get("/")
        header = response.headers.get(
            "Content-Security-Policy", response.headers.get("Content-Security-Policy-Report-Only", "")
        )
        self.assertEqual(header, settings.CONTENT_SECURITY_POLICY)

    def test_the_sign_in_page_is_never_indexed(self):
        self.assertContains(self.client.get(reverse("console:login")), 'name="robots" content="noindex')

    def test_console_pages_are_never_indexed(self):
        self.client.force_login(self.editor)
        for url in (reverse("console:dashboard"), registry.get("enquiries").url()):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), 'name="robots" content="noindex')


class ConsoleTemplateTests(TestCase):
    """The console holds itself to the same rules as the public templates."""

    def templates(self):
        return sorted((settings.BASE_DIR / "templates" / "console").rglob("*.html"))

    def test_there_are_console_templates_to_check(self):
        self.assertGreater(len(self.templates()), 5)

    def test_no_console_template_has_an_inline_style_attribute(self):
        culprits = [
            path.name for path in self.templates()
            if re.search(r"\sstyle\s*=\s*[\"']", path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(culprits, [], "inline style attributes break the console CSP")

    def test_no_console_template_has_an_inline_script_or_handler(self):
        bad = []
        for path in self.templates():
            text = path.read_text(encoding="utf-8")
            if re.search(r"<script(?![^>]*\ssrc=)", text):
                bad.append(f"{path.name}: inline <script>")
            if re.search(r"\son[a-z]+\s*=\s*[\"']", text):
                bad.append(f"{path.name}: on*= handler")
        self.assertEqual(bad, [])

    def test_no_console_template_has_a_byte_order_mark(self):
        import codecs
        culprits = [p.name for p in self.templates() if p.read_bytes()[:3] == codecs.BOM_UTF8]
        self.assertEqual(culprits, [])

    def test_every_static_file_the_console_asks_for_exists(self):
        editor = make_user("editor", roles.ADMINISTRATOR)
        self.client.force_login(editor)
        static_dir = settings.STATICFILES_DIRS[0]
        missing = set()
        urls = [reverse("console:login"), reverse("console:dashboard")]
        urls += [module.url() for module in registry.all()]

        for url in urls:
            body = self.client.get(url).content.decode()
            for ref in re.findall(r'(?:src|href)="([^"]+)"', body):
                if ref.startswith(settings.STATIC_URL):
                    rel = ref[len(settings.STATIC_URL):]
                    if not (static_dir / rel).is_file():
                        missing.add(rel)
        self.assertEqual(missing, set())


# --- The registry itself ----------------------------------------------------

class RegistryTests(TestCase):

    def test_every_icon_a_module_asks_for_is_in_the_sprite(self):
        """
        A module names its icon as a string and the template renders
        ``<use href="#cns-i-NAME">``. A name with no symbol behind it draws
        nothing at all -- no error, no console message, just a hole in the
        menu -- so the two lists are compared here instead of by eye.
        """
        sprite = (
            Path(settings.BASE_DIR) / "templates" / "console" / "partials" / "icons.html"
        ).read_text(encoding="utf-8")
        drawable = set(re.findall(r'<symbol id="cns-i-([a-z-]+)"', sprite))
        self.assertTrue(drawable)
        asked = {module.icon for module in registry.all()}
        asked |= set(registry.GROUP_ICONS.values())
        self.assertEqual(sorted(asked - drawable), [])

    def test_a_column_naming_the_other_side_of_a_link_counts_it(self):
        """
        A related manager is callable, and calling it raises. The column means
        "how many", which is what display_value does with a manager -- so
        resolve has to hand it one rather than call it.
        """
        from apps.content.models import PostCategory

        module = registry.get("post-categories")
        column = next(c for c in module.columns if c.name == "posts")
        cell = module.cell(PostCategory.objects.get(key="news"), column)
        self.assertEqual(cell.text, "0")

    def test_every_module_can_build_its_own_urls(self):
        for module in registry.all():
            with self.subTest(module=module.slug):
                self.assertTrue(module.url().startswith(CONSOLE))
                self.assertIn(str(module.slug), module.url())

    def test_every_writable_module_declares_a_form_or_its_fields(self):
        """A console form never falls back to every field on the model."""
        for module in registry.all():
            if module.readonly:
                continue
            with self.subTest(module=module.slug):
                self.assertTrue(
                    module.form_class or module.form_fields,
                    f"{module.slug} would expose every model field",
                )

    def test_every_column_can_be_read_off_a_row(self):
        enquiry = Enquiry.objects.create(
            name="Column Test", email="c@example.test", subject="general", message="Hello.",
        )
        module = registry.get("enquiries")
        cells = module.row(enquiry)
        self.assertEqual(len(cells), len(module.columns))
        self.assertTrue(all(isinstance(cell.text, str) for cell in cells))

    def test_a_blank_choice_shows_a_dash_rather_than_an_empty_cell(self):
        enquiry = Enquiry.objects.create(
            name="No Type", email="n@example.test", subject="general",
            enquiry_type="", message="Hello.",
        )
        module = registry.get("enquiries")
        cell = module.cell(enquiry, next(c for c in module.columns if c.name == "enquiry_type"))
        self.assertEqual(cell.text, "—")

    def test_a_long_value_is_truncated(self):
        enquiry = Enquiry.objects.create(
            name="Chatty", email="long@example.test", subject="general",
            message="x" * 500,
        )
        module = registry.get("enquiries")
        column = next(c for c in module.columns if c.name == "message")
        self.assertLessEqual(len(module.cell(enquiry, column).text), column.truncate + 1)

    def test_registering_the_same_slug_twice_is_refused(self):
        from .registry import Module
        with self.assertRaises(ValueError):
            registry.register(Module(slug="enquiries", model=Enquiry))

    def test_the_nav_groups_in_a_fixed_order(self):
        admin = make_user("boss", roles.ADMINISTRATOR)
        names = [group["name"] for group in registry.nav(admin)]
        self.assertEqual(names, sorted(names, key=lambda n: registry.GROUP_ORDER.index(n)))

    def test_the_nav_is_office_work_then_website_control(self):
        admin = make_user("boss", roles.ADMINISTRATOR)
        categories = [group["category"] for group in registry.nav(admin)]
        self.assertEqual(categories, sorted(categories, key=lambda c: c != registry.OFFICE_WORK))
        self.assertEqual(
            {registry.category_of(name) for name in ("Clients", "Survey", "Region")},
            {registry.OFFICE_WORK},
        )
        # What the website's forms send in is the website's business.
        self.assertEqual(
            {registry.category_of(name) for name in ("Projects", "Messages")},
            {registry.WEBSITE_CONTROL},
        )


class SidebarPagesTests(TestCase):
    """
    Green Spark asked for the menu to mirror the website: a page, and its
    bands under it. The list is built from the Page table, so a page added or
    taken offline changes the menu without anyone editing a template.
    """

    def setUp(self):
        self.client.force_login(make_user("nav-admin", rank=roles.ADMINISTRATOR))

    def body(self):
        return self.client.get(reverse("console:dashboard")).content.decode()

    def test_live_pages_are_listed(self):
        body = self.body()
        page = Page.objects.exclude(status="offline").filter(sections__isnull=False).first()
        self.assertIsNotNone(page)
        self.assertIn(page.label, body)
        self.assertIn(f"/web/{page.name}/", body)

    def test_offline_pages_are_not_listed(self):
        """An offline page answers 404; there is nothing to go and look at."""
        page = Page.objects.filter(status="offline").first()
        if page is None:
            self.skipTest("nothing offline to check")
        self.assertNotIn(f"/web/{page.name}/", self.body())

    def test_a_page_with_no_sections_is_not_a_dead_end(self):
        page = Page.objects.exclude(status="offline").first()
        page.sections.all().delete()
        self.assertNotIn(f"/web/{page.name}/", self.body())

    def test_the_menu_carries_no_inline_style_or_handler(self):
        """The console runs under the site's CSP, like every other screen."""
        body = self.body()
        self.assertNotIn(" style=", body)
        self.assertNotIn("onclick=", body)


class VendoredLibraryTests(TestCase):
    """
    DataTables, Select2 and CKEditor are committed into the repository, not
    loaded from a CDN: the console runs under `default-src 'self'`, so a CDN
    tag would simply be refused by the browser.
    """

    VENDOR = settings.BASE_DIR / "static" / "console" / "vendor"
    FILES = (
        "jquery-3.7.1.min.js",
        "datatables-2.3.7.min.js", "datatables-2.3.7.min.css",
        "select2-4.0.13.min.js", "select2-4.0.13.min.css",
        # The npm distribution, not the CDN one. 44.3.0 was the CDN build,
        # and v44 onwards refuses the GPL licence key on that channel: the
        # editor came up read-only, which is worse than the plain textarea
        # it replaces. See the comment in enhance.js.
        "ckeditor5-47.6.1.umd.js", "ckeditor5-47.6.1.css",
        "flatpickr-4.6.13.min.js", "flatpickr-4.6.13.min.css",
    )

    def test_every_library_is_present(self):
        for name in self.FILES:
            with self.subTest(file=name):
                path = self.VENDOR / name
                self.assertTrue(path.exists(), f"{name} is not vendored")
                self.assertGreater(path.stat().st_size, 1000)

    def test_nothing_is_fetched_from_a_cdn(self):
        """A stylesheet or script pointing off-site would be blocked anyway."""
        for template in (settings.BASE_DIR / "templates" / "console").rglob("*.html"):
            body = template.read_text(encoding="utf-8")
            for tag in ("<script src=\"http", "<link rel=\"stylesheet\" href=\"http"):
                with self.subTest(template=template.name, tag=tag):
                    self.assertNotIn(tag, body)

    def test_no_vendored_file_points_at_a_source_map(self):
        """
        Production stores static files under hashed names and resolves every
        reference inside them. A sourceMappingURL naming a .map we did not
        vendor fails collectstatic, which fails release.sh, which blocks the
        deploy -- and the first anyone would know is a broken release.
        """
        for name in self.FILES:
            with self.subTest(file=name):
                body = (self.VENDOR / name).read_bytes()
                self.assertNotIn(b"sourceMappingURL", body)

    def test_ckeditor_ships_its_css_as_a_file(self):
        """
        The reason this version was chosen. Builds that inject their stylesheet
        from JavaScript cannot run under `style-src 'self'`, and weakening that
        for the console was not on the table.
        """
        css = self.VENDOR / "ckeditor5-47.6.1.css"
        self.assertTrue(css.exists())
        self.assertGreater(css.stat().st_size, 100_000)

    def test_the_editor_toolbar_matches_the_allowed_tags(self):
        """
        A button that produces a tag the validator refuses means an editor
        loses work at save time. The toolbar is bold, italic, link and the two
        lists; every one of those maps to an allowed tag.
        """
        from apps.content.richtext import ALLOWED

        js = (settings.BASE_DIR / "static" / "console" / "js" / "enhance.js").read_text(
            encoding="utf-8"
        )
        toolbar = js.split('toolbar: [')[1].split(']')[0]
        produced = {
            "bold": "strong", "italic": "em", "link": "a",
            "bulletedList": "ul", "numberedList": "ol",
        }
        for button, tag in produced.items():
            with self.subTest(button=button):
                if button in toolbar:
                    self.assertIn(tag, ALLOWED, f"{button} makes <{tag}>, which is refused")
        for banned in ("heading", "imageUpload", "insertTable", "blockQuote", "code"):
            with self.subTest(button=banned):
                self.assertNotIn(banned, toolbar)


class PageScreenTests(TestCase):
    """
    One page of the website: what it is called, whether it is published, and
    which of its bands are shown. The content that appears on it is a list of
    its own in the menu -- Green Spark asked for the lists there rather than
    behind a page -- so this screen links to them and does not try to be them.
    """

    def setUp(self):
        self.client.force_login(make_user("page-admin", rank=roles.ADMINISTRATOR))

    def get(self, name="home"):
        return self.client.get(reverse("console:page", args=[name]))

    def short_cuts(self, name="home"):
        """Just the links at the foot, not the sidebar, which lists the lot."""
        body = self.get(name).content.decode()
        start = body.index("The content on this page")
        return body[start:]

    def test_it_shows_the_pages_own_settings(self):
        body = self.get("home").content.decode()
        for expected in ("Browser title", "Search description", "Address"):
            with self.subTest(fact=expected):
                self.assertIn(expected, body)
        self.assertIn(escape(Page.objects.get(name="home").title), body)

    def test_a_page_that_is_one_of_many_has_no_one_address(self):
        """An album's page is a template many albums share, so there is no
        single address to show."""
        body = self.get("gallery_album").content.decode()
        self.assertIn("One of several pages on this template", body)

    def test_it_links_to_what_is_editable_on_that_page(self):
        links = self.short_cuts()
        for expected in ("Home page", "Approach points", "Impact figures",
                         "Map districts", "Home carousel"):
            with self.subTest(part=expected):
                self.assertIn(expected, links)

    def test_it_leaves_out_what_belongs_to_other_pages(self):
        links = self.short_cuts()
        for other in ("Policy sections", "Team leaders", "Open roles"):
            with self.subTest(part=other):
                self.assertNotIn(other, links)

    def test_content_shared_by_two_pages_appears_on_both(self):
        """The impact figures are on the home page and the cookstove page."""
        for name in ("home", "programme_improved_cookstove"):
            with self.subTest(page=name):
                self.assertIn("Impact figures", self.short_cuts(name))

    def test_it_lists_the_bands_and_says_which_are_hidden(self):
        body = self.get("home").content.decode()
        self.assertIn("Bands on this page", body)
        self.assertIn("Hidden", body)

    def test_an_unknown_page_is_a_404(self):
        self.assertEqual(self.get("not-a-page").status_code, 404)

    def test_it_needs_a_sign_in(self):
        self.client.logout()
        response = self.get("home")
        self.assertEqual(response.status_code, 302)
        self.assertIn("sign-in", response["Location"])


class ShellLayoutTests(TestCase):
    """
    The shell is a two-column grid: sidebar, then the content column holding
    the bar and the page. A third child lands in the wrong cell by grid
    auto-placement, which puts the content underneath the sidebar -- which is
    exactly what happened when the bar was moved out of <main>.
    """

    def setUp(self):
        self.client.force_login(make_user("shell-admin", rank=roles.ADMINISTRATOR))

    def test_the_bar_is_inside_the_content_column(self):
        body = self.client.get(reverse("console:dashboard")).content.decode()
        shell = body[body.index('<div class="cns-shell">'):body.index("</body>")]
        main = shell.index('<main class="cns-main"')
        bar = shell.index('<header class="cns-top"')
        end = shell.index("</main>")
        self.assertLess(main, bar, "the bar must be inside <main>")
        self.assertLess(bar, end, "the bar must be inside <main>")

    def test_the_grid_has_exactly_two_columns_of_content(self):
        body = self.client.get(reverse("console:dashboard")).content.decode()
        shell = body[body.index('<div class="cns-shell">'):body.index("</body>")]
        nav = shell.count('<nav class="cns-side"')
        main = shell.count('<main class="cns-main"')
        self.assertEqual((nav, main), (1, 1))


class PhotographUploadTests(TestCase):
    """
    Uploading a photograph through the console, end to end.

    This is the first form on the site that carries a file, and the ways it
    can quietly not work are all outside the model: a form that is not
    multipart, a view that reads POST and not FILES, a directory nobody
    created. So the test posts the real form to the real view.
    """

    def setUp(self):
        self.client.force_login(make_user("uploader", rank=roles.PUBLISHER))
        self.album = Album.objects.get(slug="green-ics-in-the-field")
        self.media = tempfile.mkdtemp(prefix="gssl-console-media-")
        self.addCleanup(shutil.rmtree, self.media, True)

    def jpeg(self, width=2400, height=1800, name="from-the-field.jpg"):
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (width, height), (20, 90, 60)).save(buffer, format="JPEG")
        return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")

    def test_a_photograph_can_be_uploaded_and_comes_back_measured(self):
        with override_settings(MEDIA_ROOT=self.media):
            response = self.client.post(
                reverse("console:create", args=["album-photos"]),
                {
                    "album": self.album.pk,
                    "photo": "",
                    "widths": "",
                    "alt": "A kitchen in Manikganj, photographed on a monitoring visit.",
                    "caption": "",
                    "width": "",
                    "height": "",
                    "sort_order": "20",
                    "upload": self.jpeg(),
                },
            )
        self.assertEqual(response.status_code, 302, getattr(response, "context", None))
        row = AlbumImage.objects.order_by("-pk").first()
        self.assertTrue(row.upload)
        # Scaled down on the way in, and measured from the file that was kept.
        self.assertEqual((row.width, row.height), (1600, 1200))
        self.assertTrue(row.src.startswith(settings.MEDIA_URL))

    def test_a_file_that_is_not_a_photograph_is_refused_with_a_message(self):
        with override_settings(MEDIA_ROOT=self.media):
            response = self.client.post(
                reverse("console:create", args=["album-photos"]),
                {
                    "album": self.album.pk, "photo": "", "widths": "",
                    "alt": "Not a photograph.", "caption": "",
                    "width": "", "height": "", "sort_order": "21",
                    "upload": SimpleUploadedFile(
                        "map.svg", b"<svg xmlns='x'></svg>", content_type="image/svg+xml",
                    ),
                },
            )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AlbumImage.objects.filter(alt="Not a photograph.").exists())

    def test_the_form_a_file_goes_through_is_multipart(self):
        """A form without this attribute posts the file's name and no file,
        and the row saves looking empty."""
        body = self.client.get(
            reverse("console:create", args=["album-photos"])
        ).content.decode()
        self.assertIn('enctype="multipart/form-data"', body)
        self.assertIn('type="file"', body)


class OverviewTests(TestCase):
    """
    The front page is a dashboard, not a list of every screen.

    It used to be thirty-six tiles of equal weight. The menu lists them all
    now, so this page says where things stand instead — and it answers, where
    somebody is standing when they ask it, why the programme's lists are
    empty.
    """

    def setUp(self):
        self.admin = make_user("overview-admin", rank=roles.ADMINISTRATOR)
        self.client.force_login(self.admin)

    def body(self) -> str:
        response = self.client.get(reverse("console:dashboard"))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_it_opens_and_greets_the_account(self):
        body = self.body()
        self.assertIn("Welcome, overview-admin", body)
        self.assertIn("Administrator", body)
        self.assertIn("Pending work", body)

    def test_it_lists_the_programmes_and_splits_the_shortcuts(self):
        from apps.operations.models import Client as HouseholdClient

        HouseholdClient.objects.create(name="A household")
        body = self.body()
        self.assertIn("Our programmes", body)
        self.assertIn("ICS Clean Cooking Stove", body)
        self.assertIn("Our website", body)
        self.assertIn("Office work", body)
        self.assertIn("Website control", body)

    def test_recent_changes_link_to_the_record_and_stop_at_thirty_days(self):
        from datetime import timedelta

        from django.utils import timezone

        from apps.operations.models import Client as HouseholdClient

        household = HouseholdClient.objects.create(name="Changed household")
        old = HouseholdClient.objects.create(name="Long ago household")
        AuditEntry.objects.create(
            actor_label="someone", action=AuditEntry.UPDATE, module="clients",
            object_id=str(household.pk), object_label=str(household),
        )
        stale = AuditEntry.objects.create(
            actor_label="someone", action=AuditEntry.UPDATE, module="clients",
            object_id=str(old.pk), object_label=str(old),
        )
        AuditEntry.objects.filter(pk=stale.pk).update(at=timezone.now() - timedelta(days=31))

        body = self.body()
        self.assertIn("Changed household", body)
        self.assertIn(registry.get("clients").edit_url(household.pk), body)
        self.assertNotIn("Long ago household", body)

    def test_recent_changes_leave_out_screens_the_account_cannot_open(self):
        AuditEntry.objects.create(
            actor_label="someone", action=AuditEntry.UPDATE, module="clients",
            object_id="1", object_label="A private household",
        )
        self.client.force_login(make_user("overview-editor-2", rank=roles.EDITOR))
        self.assertNotIn("A private household", self.body())

    def test_it_counts_the_website_as_it_stands(self):
        from apps.content.models import Page
        from apps.content.models.pages import LIVE

        body = self.body()
        self.assertIn("Pages live", body)
        self.assertIn(f">{Page.objects.filter(status=LIVE).count()}<", body)
        self.assertIn("Gallery albums", body)

    def test_it_says_why_the_programmes_lists_are_empty(self):
        body = self.body()
        # Template text, not a variable, so the apostrophe is not escaped.
        self.assertIn("records are not here yet", body)
        self.assertIn("import_operations", body)

    def test_and_stops_saying_it_once_they_are_there(self):
        from apps.operations.models import Client as HouseholdClient

        HouseholdClient.objects.create(name="A household")
        body = self.body()
        self.assertNotIn("records are not here yet", body)
        self.assertIn("Households registered", body)

    def test_an_empty_list_says_the_same_thing_on_its_own_screen(self):
        body = self.client.get(registry.get("clients").url()).content.decode()
        self.assertIn("nothing has been imported", body)

    def test_a_website_editor_is_shown_no_household_figures(self):
        """Their rank does not reach the records, so nor do the numbers."""
        self.client.force_login(make_user("overview-editor", rank=roles.EDITOR))
        body = self.body()
        self.assertNotIn("Households registered", body)
        self.assertNotIn("records are not here yet", body)
        self.assertIn("Pages live", body)

    def test_an_account_with_no_role_is_told_what_is_missing(self):
        self.client.force_login(make_user("overview-nobody", rank=roles.VIEWER))
        self.assertIn("needs to give it a role", self.body())

    def test_the_page_carries_no_inline_style_or_script(self):
        """The console runs under the site's CSP, like every other screen."""
        body = self.body()
        self.assertNotIn("style=", body)
        self.assertNotIn("<script>", body)


class EditScreenTests(TestCase):
    """
    The form screen.

    Two things it has to do that it did not: let somebody save without
    scrolling past thirty fields to find the button, and let them add a
    tenth photograph to an album without saving nine times.
    """

    def setUp(self):
        self.client.force_login(make_user("form-admin", rank=roles.ADMINISTRATOR))
        self.album = Album.objects.create(
            title="A new album", slug="a-new-album", cover_photo="ics-phase-2",
            published=False, sort_order=50,
        )

    def form(self) -> str:
        response = self.client.get(
            reverse("console:edit", args=["albums", self.album.pk])
        )
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_save_is_at_the_top_as_well_as_the_bottom(self):
        body = self.form()
        self.assertIn("cns-formbar", body)
        self.assertEqual(body.count("Save changes"), 2)

    def test_an_inline_row_says_which_one_it_is(self):
        AlbumImage.objects.create(
            album=self.album, photo="gallery-1", widths="600,1600", alt="One.",
        )
        body = self.form()
        self.assertIn("cns-inline__head", body)
        self.assertIn("Photograph", body)
        self.assertIn("Remove when saved", body)

    def test_there_is_a_blank_row_to_clone_and_a_button_to_clone_it(self):
        body = self.form()
        self.assertIn('data-inline-template="albumimage"', body)
        self.assertIn('data-inline-add="albumimage"', body)
        self.assertIn("__prefix__", body)
        self.assertIn("Add another photograph", body)

    def test_a_row_added_on_the_page_saves(self):
        """
        The button clones Django's empty form and counts TOTAL_FORMS up.
        This posts what that produces.
        """
        response = self.client.post(
            reverse("console:edit", args=["albums", self.album.pk]),
            {
                "title": "A new album", "slug": "a-new-album", "lead": "",
                "meta_description": "", "year": "", "cover_upload": "",
                "cover_photo": "ics-phase-2", "cover_widths": "480,960,1600",
                "sort_order": "50",
                "albumimage-TOTAL_FORMS": "1", "albumimage-INITIAL_FORMS": "0",
                "albumimage-MIN_NUM_FORMS": "0", "albumimage-MAX_NUM_FORMS": "1000",
                "albumimage-0-id": "", "albumimage-0-album": str(self.album.pk),
                "albumimage-0-upload": "", "albumimage-0-photo": "gallery-2",
                "albumimage-0-widths": "600,1600",
                "albumimage-0-alt": "Added from the form.",
                "albumimage-0-caption": "", "albumimage-0-width": "",
                "albumimage-0-height": "", "albumimage-0-sort_order": "1",
            },
        )
        self.assertEqual(response.status_code, 302, getattr(response, "context", None))
        photo = AlbumImage.objects.get(album=self.album)
        self.assertEqual(photo.alt, "Added from the form.")
        # And the size was measured off the file, as it is anywhere else.
        self.assertEqual((photo.width, photo.height), (600, 400))

    def test_the_page_carries_no_inline_style_or_script(self):
        body = self.form()
        self.assertNotIn("<script>", body)
        self.assertNotIn(" style=", body)


class RevisionTests(TestCase):
    """
    A way back.

    The console is used by people who are not developers, on a live site,
    with no staging. "Who changed this" the activity log already answered;
    "put it back" it did not.
    """

    def setUp(self):
        self.admin = make_user("reviser", rank=roles.ADMINISTRATOR)
        self.client.force_login(self.admin)
        self.album = Album.objects.create(
            title="First title", slug="an-album", cover_photo="ics-phase-2",
            cover_widths="480,960,1600", published=True, sort_order=60,
        )

    def save_the_album(self, title):
        return self.client.post(
            reverse("console:edit", args=["albums", self.album.pk]),
            {
                "title": title, "slug": "an-album", "lead": "",
                "meta_description": "", "year": "", "cover_upload": "",
                "cover_photo": "ics-phase-2", "cover_widths": "480,960,1600",
                "published": "on", "sort_order": "60",
                "albumimage-TOTAL_FORMS": "0", "albumimage-INITIAL_FORMS": "0",
                "albumimage-MIN_NUM_FORMS": "0", "albumimage-MAX_NUM_FORMS": "1000",
            },
        )

    def test_every_save_keeps_a_copy(self):
        self.save_the_album("Second title")
        self.save_the_album("Third title")
        kept = Revision.objects.filter(
            model_label="content.album", object_id=str(self.album.pk),
        )
        self.assertEqual(kept.count(), 2)
        self.assertEqual(kept.first().actor_label, "reviser")

    def test_the_form_offers_the_earlier_versions(self):
        self.save_the_album("Second title")
        body = self.client.get(
            reverse("console:edit", args=["albums", self.album.pk])
        ).content.decode()
        self.assertIn("Earlier versions", body)
        self.assertIn("Put this back", body)

    def test_putting_one_back_restores_the_record(self):
        self.save_the_album("Second title")
        first = Revision.objects.filter(object_id=str(self.album.pk)).first()
        self.save_the_album("Third title")
        self.assertEqual(Album.objects.get(pk=self.album.pk).title, "Third title")

        response = self.client.post(
            reverse("console:restore", args=["albums", self.album.pk, first.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Album.objects.get(pk=self.album.pk).title, "Second title")

    def test_a_restore_can_itself_be_undone(self):
        """What was there is kept before it is replaced."""
        self.save_the_album("Second title")
        first = Revision.objects.filter(object_id=str(self.album.pk)).first()
        self.save_the_album("Third title")
        self.client.post(
            reverse("console:restore", args=["albums", self.album.pk, first.pk])
        )
        before = Revision.objects.filter(
            object_id=str(self.album.pk), note="before a restore",
        ).first()
        self.assertIsNotNone(before)
        self.client.post(
            reverse("console:restore", args=["albums", self.album.pk, before.pk])
        )
        self.assertEqual(Album.objects.get(pk=self.album.pk).title, "Third title")

    def test_a_restore_is_post_only_and_logged(self):
        self.save_the_album("Second title")
        revision = Revision.objects.first()
        url = reverse("console:restore", args=["albums", self.album.pk, revision.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertTrue(
            AuditEntry.objects.filter(module="albums", note__contains="restored").exists()
        )

    def test_a_revision_of_another_record_is_not_offered(self):
        """The id in the address is checked against the record, not trusted."""
        other = Album.objects.create(
            title="Another", slug="another", cover_photo="ics-phase-2", sort_order=61,
        )
        self.save_the_album("Second title")
        mine = Revision.objects.first()
        response = self.client.post(
            reverse("console:restore", args=["albums", other.pk, mine.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_an_account_that_may_not_edit_cannot_restore(self):
        self.client.force_login(make_user("reader-only", rank=roles.VIEWER))
        self.save_the_album("Second title")        # refused anyway
        revision = Revision.objects.create(
            model_label="content.album", object_id=str(self.album.pk),
            data="[]", object_label="x",
        )
        response = self.client.post(
            reverse("console:restore", args=["albums", self.album.pk, revision.pk])
        )
        self.assertEqual(response.status_code, 403)

    def test_only_the_last_twenty_are_kept(self):
        from apps.console import revisions as rev

        for n in range(rev.KEEP + 5):
            rev.record(self.album, user=self.admin, note=f"save {n}")
        self.assertEqual(
            Revision.objects.filter(object_id=str(self.album.pk)).count(), rev.KEEP,
        )

    def test_a_revision_that_cannot_be_read_changes_nothing(self):
        from apps.console import revisions as rev

        broken = Revision.objects.create(
            model_label="content.album", object_id=str(self.album.pk),
            data="not json at all", object_label="x",
        )
        self.assertFalse(rev.restore(broken, self.album, user=self.admin))
        self.assertEqual(Album.objects.get(pk=self.album.pk).title, "First title")


class DateFieldTests(TestCase):
    """A date is picked from a calendar, not typed and hoped for."""

    def setUp(self):
        self.client.force_login(make_user("dates", rank=roles.ADMINISTRATOR))

    def test_a_date_field_is_marked_for_the_calendar_and_says_its_format(self):
        """
        A text box, marked for the picker, with the format in the placeholder.

        Not the browser's own input: Green Spark asked for the calendar their
        panel shows. A text box is what flatpickr attaches to, and what still
        takes a typed date if the script never loads -- which is why the
        format is on the field rather than only in the calendar.
        """
        from apps.content.models import Event

        event = Event.objects.first()
        body = self.client.get(
            reverse("console:edit", args=["events", event.pk])
        ).content.decode()
        self.assertIn('name="starts_on"', body)
        self.assertIn('data-cns-pick="date"', body)
        self.assertIn('placeholder="yyyy-mm-dd"', body)
        self.assertNotIn('type="date"', body)
        self.assertIn(f'value="{event.starts_on:%Y-%m-%d}"', body)

    def test_a_time_field_is_marked_for_the_clock(self):
        from apps.content.models import Event

        event = Event.objects.exclude(start_time=None).first()
        body = self.client.get(
            reverse("console:edit", args=["events", event.pk])
        ).content.decode()
        self.assertIn('name="start_time"', body)
        self.assertIn('data-cns-pick="time"', body)
        self.assertIn(f'value="{event.start_time:%H:%M}"', body)

    def test_the_calendar_is_only_fetched_by_a_form_that_has_a_date(self):
        from apps.content.models import Event

        event = Event.objects.first()
        with_date = self.client.get(
            reverse("console:edit", args=["events", event.pk])
        ).content.decode()
        self.assertIn("flatpickr", with_date)

        album = Album.objects.create(
            title="No dates here", slug="no-dates-here",
            cover_photo="ics-phase-2", sort_order=90,
        )
        without = self.client.get(
            reverse("console:edit", args=["albums", album.pk])
        ).content.decode()
        self.assertNotIn("flatpickr", without)

    def test_what_the_calendar_posts_is_what_the_field_accepts(self):
        """The input writes YYYY-MM-DD; the field has to read it back."""
        from apps.content.models import Event

        event = Event.objects.first()
        response = self.client.post(
            reverse("console:edit", args=["events", event.pk]),
            {
                "kind": event.kind, "title": event.title,
                "notice_url": event.notice_url, "published_on": "2025-06-24",
                "starts_on": "2026-02-01", "start_time": "14:30",
                "ends_on": "", "feedback_starts_on": "", "feedback_ends_on": "",
                "location": event.location, "published": "on",
                "slug": event.slug, "layout": event.layout,
                # An event's form carries three inline tables now -- its agenda,
                # its ways to take part and its slides -- and a formset without its
                # management form is invalid, so the save never happens and
                # the screen comes back 200 instead of redirecting.
                "eventagendaitem-TOTAL_FORMS": "0",
                "eventagendaitem-INITIAL_FORMS": "0",
                "eventagendaitem-MIN_NUM_FORMS": "0",
                "eventagendaitem-MAX_NUM_FORMS": "1000",
                "eventstep-TOTAL_FORMS": "0",
                "eventstep-INITIAL_FORMS": "0",
                "eventstep-MIN_NUM_FORMS": "0",
                "eventstep-MAX_NUM_FORMS": "1000",
                "eventslide-TOTAL_FORMS": "0",
                "eventslide-INITIAL_FORMS": "0",
                "eventslide-MIN_NUM_FORMS": "0",
                "eventslide-MAX_NUM_FORMS": "1000",
            },
        )
        self.assertEqual(response.status_code, 302, getattr(response, "context", None))
        after = Event.objects.get(pk=event.pk)
        self.assertEqual(str(after.starts_on), "2026-02-01")
        self.assertEqual(after.start_time.hour, 14)


class TrashTests(TestCase):
    """A delete used to be final. Now there is a way back from one."""

    def setUp(self):
        self.publisher = make_user("binner", rank=roles.PUBLISHER)
        self.client.force_login(self.publisher)
        self.album = Album.objects.create(
            title="To be deleted", slug="to-be-deleted",
            cover_photo="ics-phase-2", sort_order=70,
        )

    def delete_it(self):
        return self.client.post(
            reverse("console:delete", args=["albums", self.album.pk])
        )

    def test_a_deleted_record_turns_up_in_the_trash(self):
        self.delete_it()
        self.assertFalse(Album.objects.filter(pk=self.album.pk).exists())
        body = self.client.get(reverse("console:trash")).content.decode()
        self.assertIn("To be deleted", body)
        self.assertIn("Put it back", body)

    def test_putting_it_back_brings_the_record_back(self):
        self.delete_it()
        revision = Revision.objects.filter(note="deleted").first()
        response = self.client.post(
            reverse("console:trash_restore", args=[revision.pk])
        )
        self.assertEqual(response.status_code, 302)
        album = Album.objects.get(pk=self.album.pk)
        self.assertEqual(album.title, "To be deleted")

    def test_a_record_that_is_back_is_no_longer_in_the_trash(self):
        self.delete_it()
        revision = Revision.objects.filter(note="deleted").first()
        self.client.post(reverse("console:trash_restore", args=[revision.pk]))
        self.assertNotIn("Put it back", self.client.get(reverse("console:trash")).content.decode())

    def test_an_editor_cannot_see_the_trash(self):
        self.client.force_login(make_user("just-an-editor", rank=roles.EDITOR))
        self.assertEqual(self.client.get(reverse("console:trash")).status_code, 403)

    def test_only_an_administrator_can_empty_it(self):
        self.delete_it()
        response = self.client.post(reverse("console:trash_empty"))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Revision.objects.filter(note="deleted").exists())

        self.client.force_login(make_user("the-boss", rank=roles.ADMINISTRATOR))
        response = self.client.post(reverse("console:trash_empty"))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Revision.objects.filter(note="deleted").exists())

    def test_emptying_it_is_post_only_and_logged(self):
        self.client.force_login(make_user("the-other-boss", rank=roles.ADMINISTRATOR))
        self.delete_it()
        self.assertEqual(self.client.get(reverse("console:trash_empty")).status_code, 405)
        self.client.post(reverse("console:trash_empty"))
        self.assertTrue(
            AuditEntry.objects.filter(module="trash", note__contains="emptied").exists()
        )


class WebsiteMarksTests(TestCase):
    """
    Website control marks every screen whose work is not on the website now,
    so nobody edits a page nobody can see thinking it is live.
    """

    def setUp(self):
        from apps.content.models import Event, Post, Section

        self.Event, self.Post, self.Section = Event, Post, Section
        self.client.force_login(make_user("marks-admin", rank=roles.ADMINISTRATOR))

    def marked(self) -> set[str]:
        from .onsite import not_on_site

        return not_on_site(registry.all())

    def test_what_is_offline_is_marked_and_what_is_live_is_not(self):
        marked = self.marked()
        # Why Green Spark and the FAQ are offline; News is, and its band on
        # the home page is switched off.
        for slug in ("why-page", "why-points", "faq-page", "posts"):
            self.assertIn(slug, marked)
        for slug in ("team-page", "privacy-page", "questions"):
            self.assertNotIn(slug, marked)

    def test_a_page_put_live_loses_its_mark(self):
        Page.objects.filter(name="why_gssl").update(status="live")
        self.assertNotIn("why-page", self.marked())

    def test_a_band_switched_on_counts_once_something_in_it_is_published(self):
        self.Section.objects.filter(page__name="home", key="news").update(visible=True)
        self.Post.objects.update(published=False)
        self.assertIn("posts", self.marked())
        self.Post.objects.create(
            title="On the home page", slug="on-the-home-page", published=True,
            published_on=datetime.date(2026, 1, 5),
        )
        self.assertNotIn("posts", self.marked())

    def test_nothing_published_is_nothing_on_the_site(self):
        self.Event.objects.update(published=False)
        self.assertIn("events", self.marked())

    def test_the_menu_shows_the_mark_and_says_what_it_means(self):
        body = self.client.get(reverse("console:dashboard")).content.decode()
        self.assertIn("cns-nav__off", body)
        self.assertIn("Not on the website now", body)
        body = self.client.get(registry.get("posts").url()).content.decode()
        self.assertIn("cns-offsite", body)


class ShellNamesTests(TestCase):
    """The names and the theme Green Spark asked for."""

    def test_the_menu_says_dashboard_and_the_team(self):
        self.client.force_login(make_user("names-admin", rank=roles.ADMINISTRATOR))
        body = self.client.get(reverse("console:dashboard")).content.decode()
        self.assertIn("Dashboard", body)
        self.assertIn("The Team", body)
        self.assertNotIn(">Overview<", body)
        self.assertIn("cns-nav__eyebrow--office", body)
        self.assertIn("cns-nav__eyebrow--web", body)

    def test_the_panel_is_light_unless_dark_is_chosen(self):
        css = (Path(settings.BASE_DIR) / "static/console/css/console.css").read_text(encoding="utf-8")
        self.assertNotIn("prefers-color-scheme", css)
        js = (Path(settings.BASE_DIR) / "static/console/js/console.js").read_text(encoding="utf-8")
        self.assertIn('chosen === "dark" ? "dark" : "light"', js)


class GuidePdfTests(TestCase):
    """
    The guide Green Spark asked for, linked from the console. It is built by
    tools/build_guide.py and committed, because it is served as a static file.
    """

    PDF = settings.BASE_DIR / "static" / "console" / "docs" / "green-spark-guide.pdf"

    def test_the_pdf_is_committed_and_is_a_pdf(self):
        self.assertTrue(self.PDF.exists(), "run tools/build_guide.py")
        body = self.PDF.read_bytes()
        self.assertTrue(body.startswith(b"%PDF-"))
        self.assertTrue(body.rstrip().endswith(b"%%EOF"))
        self.assertGreater(len(body), 2000)

    def test_it_is_linked_from_the_console(self):
        self.client.force_login(make_user("guide-reader", rank=roles.VIEWER))
        body = self.client.get(reverse("console:dashboard")).content.decode()
        self.assertIn("green-spark-guide", body)
        self.assertIn("User guide (PDF)", body)

    def test_the_generator_still_builds_it(self):
        """A guide nobody can rebuild goes stale and then wrong."""
        import subprocess
        import sys

        result = subprocess.run(
            [sys.executable, "tools/build_guide.py"],
            cwd=settings.BASE_DIR, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
