"""
Tests for the programme's own records.

Two things are worth holding down here. The first is that this is **not**
website content: nothing in it reaches a page, and the 26 pages the golden
harness holds cannot move because of anything in this app. The second is the
importer, which is the only way the old panel's records get here — and an
importer that drops a column quietly is worse than no importer, because
nobody finds out until someone goes looking for a national ID that is not
there any more.
"""

import json
import tempfile
from datetime import date
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from apps.console import roles
from apps.console.registry import registry

from .models import (
    Client as HouseholdClient,
    District, Division, Product, Region, Sale, Survey, Upazila,
)

User = get_user_model()


def write(folder: Path, name: str, rows) -> None:
    (folder / name).write_text(json.dumps(rows), encoding="utf-8")


def old_panel_files(folder: Path) -> None:
    """What the old panel's endpoints answer, in the shape they answer it."""
    write(folder, "divisions.json", [{"id": 1, "name": "Dhaka"}])
    write(folder, "districts.json", [{"id": 7, "name": "Manikganj", "division": 1}])
    write(folder, "upazilas.json", [{"id": 70, "name": "Shibalaya", "district": 7}])
    # DRF's paginated shape, which half the endpoints use.
    write(folder, "regions.json", {"count": 1, "next": None, "results": [
        {"id": 3, "name": "Manikganj West", "division": 1, "district": 7, "upazila": 70},
    ]})
    write(folder, "clients.json", [{
        "id": 101,
        "introducer_date": "2024-08-22",
        "representative_name": "Abdul Ahad",
        "representative_id": "REP12345",
        "head_office_location": "123 Main St, City, Country",
        "area_manager": "Robi Gosh",
        "name": "Malela Begum",
        "date_of_birth": "1990-01-01",
        "national_id": "NID123456789",
        "sex": "female",
        "address": "udaypur, nathpara, khulna",
        "house_no": "10",
        "village": "Village Name",
        "union": "Union Name",
        "upazila": "Upazila Name",
        "no_of_adult_household": 2,
        "no_of_children": 3,
        "home_location_latitude": 23.8103,
        "home_location_longitude": 90.4125,
        "contact_no_mobile": "01234567890",
        "email": "alice.johnson@example.com",
        "cooking_device": "gas",
        "place_for_cooking": "indoor",
        "type_of_fuel_used": "gas",
        "times_cook_per_day": 3,
        "type_of_green_ics_offered": "single",
        "date_of_collection": "2024-08-25",
        "date_of_installation": "2024-08-26",
        "date_of_scheduled_monitoring": "2024-09-01",
        "region": 3,
        "status": "approved",
        "loyalty_points": 40,          # not a column here
    }])
    write(folder, "products.json", [{
        "id": 5, "title": "Green ICS double burner", "quantity": 120,
        "images": [{"image": "/media/products/one.jpg"}],
    }])
    write(folder, "sales.json", [{
        "id": 9, "client": 101, "product": 5, "region": 3,
        "quantity": 1, "sold_on": "2024-09-02", "status": "approved",
    }])
    write(folder, "surveys.json", [{
        "id": 44, "name": "Malela Begum", "household_address": "Nathpara",
        "union": "Union Name", "upazila": "Shibalaya", "survey_date": "2024-07-01",
        "latitude": 23.81, "longitude": 90.41,
        "total_family_members": 5, "total_female_members": 3, "total_male_members": 2,
        "type_of_fuel_used": "wood", "meals_cooked_per_day": 3,
        "region": 3,
        "pdf_file": "/media/surveys/44.pdf",
        # The questionnaire asks far more than the list shows.
        "name_bengali": "মালেলা",
        "level_of_education": "Class 5",
        "smoke_indoors": "yes",
    }])


class ImportTests(TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="gssl-old-panel-"))
        old_panel_files(self.folder)

    def run_import(self, *args) -> str:
        out = StringIO()
        call_command("import_operations", str(self.folder), *args, stdout=out)
        return out.getvalue()

    def test_it_loads_the_old_panels_own_json(self):
        self.run_import()
        self.assertEqual(Division.objects.get().name, "Dhaka")
        self.assertEqual(District.objects.get().division.name, "Dhaka")
        self.assertEqual(Upazila.objects.get().district.name, "Manikganj")
        self.assertEqual(Region.objects.get().upazila.name, "Shibalaya")

    def test_a_client_keeps_every_field_it_had(self):
        self.run_import()
        client = HouseholdClient.objects.get()
        self.assertEqual(client.name, "Malela Begum")
        self.assertEqual(client.national_id, "NID123456789")
        self.assertEqual(client.date_of_installation, date(2024, 8, 26))
        self.assertEqual(client.no_of_children, 3)
        self.assertEqual(str(client.home_location_latitude), "23.810300")
        self.assertEqual(client.region.name, "Manikganj West")
        self.assertEqual(client.status, "approved")
        self.assertEqual(client.legacy_id, 101)

    def test_links_follow_the_ids_the_old_system_used(self):
        self.run_import()
        sale = Sale.objects.get()
        self.assertEqual(sale.client.name, "Malela Begum")
        self.assertEqual(sale.product.title, "Green ICS double burner")
        self.assertEqual(sale.sold_on, date(2024, 9, 2))

    def test_running_it_twice_updates_rather_than_duplicates(self):
        self.run_import()
        write(self.folder, "clients.json", [{
            "id": 101, "name": "Malela Begum", "contact_no_mobile": "01999999999",
            "region": 3, "status": "approved",
        }])
        output = self.run_import()
        self.assertEqual(HouseholdClient.objects.count(), 1)
        self.assertEqual(HouseholdClient.objects.get().contact_no_mobile, "01999999999")
        self.assertIn("1 updated", output)

    def test_a_field_with_no_column_here_is_reported_not_dropped_quietly(self):
        output = self.run_import()
        self.assertIn("loyalty_points", output)
        self.assertIn("no column of their own", output)

    def test_a_surveys_extra_answers_are_kept(self):
        """Its questionnaire asks more than its own list shows, and the answers
        are the point of it."""
        self.run_import()
        survey = Survey.objects.get()
        self.assertEqual(survey.total_family_members, 5)
        self.assertEqual(survey.extra["level_of_education"], "Class 5")
        self.assertEqual(survey.extra["smoke_indoors"], "yes")

    def test_files_are_reported_rather_than_pretended_about(self):
        output = self.run_import()
        self.assertIn("Files were not fetched", output)
        self.assertEqual(Survey.objects.get().pdf_file.name or "", "")

    def test_a_dry_run_writes_nothing(self):
        output = self.run_import("--dry-run")
        self.assertIn("nothing was written", output.lower())
        self.assertEqual(HouseholdClient.objects.count(), 0)
        self.assertEqual(Division.objects.count(), 0)

    def test_a_missing_directory_is_an_error_not_a_silent_success(self):
        with self.assertRaises(CommandError):
            call_command("import_operations", str(self.folder / "nowhere"))

    def test_an_empty_directory_says_so(self):
        empty = Path(tempfile.mkdtemp(prefix="gssl-empty-"))
        with self.assertRaises(CommandError):
            call_command("import_operations", str(empty), stdout=StringIO())


class SeparationTests(TestCase):
    """This app is records, not content."""

    def test_nothing_here_ships_with_the_site(self):
        for model in (Division, District, Upazila, Region, HouseholdClient,
                      Product, Sale, Survey):
            with self.subTest(model=model.__name__):
                self.assertEqual(model.objects.count(), 0)

    def test_the_programmes_districts_are_not_the_maps_districts(self):
        """
        apps.content.District is the ten the home page's map lights up.
        This one is where a household is. Two tables on purpose.
        """
        from apps.content.models import District as MapDistrict

        self.assertNotEqual(District._meta.db_table, MapDistrict._meta.db_table)
        self.assertNotEqual(
            registry.get("region-districts").model, MapDistrict,
        )
        self.assertEqual(registry.get("districts").model, MapDistrict)


class ConsoleTests(TestCase):
    """Who may see a household's national ID, and who may not."""

    def setUp(self):
        from django.contrib.auth.models import Group

        self.editor = User.objects.create_user(
            username="ops-editor", password="Pw-console-7781", is_staff=True,
        )
        self.editor.groups.add(Group.objects.get_or_create(name=roles.EDITOR_GROUP)[0])
        self.publisher = User.objects.create_user(
            username="ops-publisher", password="Pw-console-7781", is_staff=True,
        )
        self.publisher.groups.add(
            Group.objects.get_or_create(name=roles.PUBLISHER_GROUP)[0]
        )

    def test_the_menus_the_old_panel_had_are_here(self):
        self.client.force_login(self.publisher)
        body = self.client.get(reverse("console:dashboard")).content.decode()
        for group in ("Clients", "Survey", "Product", "Sales", "Region"):
            with self.subTest(group=group):
                self.assertIn(f">{group}</span>", body)
        # Divisions, districts and upazilas are on the Regions page now,
        # not four menus of their own.
        for slug in ("clients", "surveys", "products", "sales", "regions"):
            with self.subTest(slug=slug):
                self.assertIn(registry.get(slug).url(), body)

    def test_personal_records_are_kept_above_an_editors_rank(self):
        """A website editor has no business reading a household's NID."""
        self.client.force_login(self.editor)
        for slug in ("clients", "surveys", "sales"):
            with self.subTest(slug=slug):
                response = self.client.get(registry.get(slug).url())
                self.assertEqual(response.status_code, 403)

    def test_a_publisher_can_open_them(self):
        self.client.force_login(self.publisher)
        for slug in ("clients", "surveys", "sales", "products", "regions"):
            with self.subTest(slug=slug):
                self.assertEqual(
                    self.client.get(registry.get(slug).url()).status_code, 200,
                )

    def test_nobody_below_an_administrator_can_delete_a_household(self):
        client = HouseholdClient.objects.create(name="A household")
        self.client.force_login(self.publisher)
        response = self.client.get(
            reverse("console:delete", args=["clients", client.pk])
        )
        self.assertEqual(response.status_code, 403)

    def test_a_signed_survey_form_is_not_on_the_public_web(self):
        survey = Survey.objects.create(name="A household")
        survey.pdf_file.name = "surveys/2026/11/form.pdf"
        with self.assertRaises(ValueError):
            survey.pdf_file.url


class FetchTests(TestCase):
    """
    Signing in to the old panel and pulling what it holds.

    The network is not touched here: `request` is the one place that reaches
    out, so the tests replace it and check everything around it -- the token,
    the paging, and the refusal that comes back as a sentence rather than a
    stack trace.
    """

    def command(self, answers):
        """The command with its one networking method replaced."""
        from apps.operations.management.commands import import_operations

        cmd = import_operations.Command()
        cmd.stdout = StringIO()
        calls = []

        def fake_request(url, token="", data=None):
            calls.append((url, token, data))
            answer = answers[url]
            return answer() if callable(answer) else answer

        cmd.request = fake_request
        cmd.calls = calls
        return cmd

    def test_it_reads_the_token_out_of_the_sign_in(self):
        cmd = self.command({
            "https://old.test/auth/login/": {
                "access": "the-token", "refresh": "r", "user": {"username": "x"},
            },
        })
        self.assertEqual(cmd.sign_in("https://old.test", "x", "pw"), "the-token")
        url, token, data = cmd.calls[0]
        self.assertIn(b'"username": "x"', data)

    def test_a_sign_in_with_no_token_in_it_says_so(self):
        cmd = self.command({"https://old.test/auth/login/": {"detail": "ok"}})
        with self.assertRaises(CommandError):
            cmd.sign_in("https://old.test", "x", "pw")

    def test_it_follows_every_page_of_a_long_list(self):
        cmd = self.command({
            "https://old.test/api/clients/": {
                "count": 3, "next": "https://old.test/api/clients/?page=2",
                "results": [{"id": 1}, {"id": 2}],
            },
            "https://old.test/api/clients/?page=2": {
                "count": 3, "next": None, "results": [{"id": 3}],
            },
        })
        rows = cmd.get_all("https://old.test/api/clients/", "the-token")
        self.assertEqual([row["id"] for row in rows], [1, 2, 3])

    def test_a_list_that_is_not_paginated_is_read_as_it_comes(self):
        cmd = self.command({"https://old.test/api/products/": [{"id": 5}]})
        self.assertEqual(cmd.get_all("https://old.test/api/products/", "t"),
                         [{"id": 5}])

    def test_the_password_is_never_an_argument(self):
        """It would be in the shell's history and in the process list."""
        from apps.operations.management.commands import import_operations

        parser = import_operations.Command().create_parser("manage.py",
                                                           "import_operations")
        flags = {flag for action in parser._actions
                 for flag in action.option_strings}
        self.assertIn("--username", flags)
        self.assertNotIn("--password", flags)
        self.assertNotIn("--token", flags)

    def test_a_refusal_comes_back_as_a_sentence(self):
        import urllib.error

        from apps.operations.management.commands import import_operations

        cmd = import_operations.Command()
        cmd.stdout = StringIO()

        def refuse(*args, **kwargs):
            raise urllib.error.HTTPError(
                "https://old.test/api/clients/", 401, "Unauthorized", {}, None,
            )

        with mock.patch("urllib.request.urlopen", refuse):
            with self.assertRaises(CommandError) as caught:
                cmd.request("https://old.test/api/clients/", token="t")
        self.assertIn("sign-in was refused", str(caught.exception))

    def test_what_it_fetches_is_what_it_imports(self):
        cmd = self.command({
            "https://old.test/auth/login/": {"access": "t"},
            "https://old.test/api/divisions/": [{"id": 1, "name": "Dhaka"}],
            "https://old.test/api/districts/": [],
            "https://old.test/api/upazilas/": [],
            "https://old.test/api/regions/": [],
            "https://old.test/api/clients/": [{"id": 2, "name": "A household"}],
            "https://old.test/api/products/": [],
            "https://old.test/api/sales/": [],
            "https://old.test/survey/survey-data/": [],
        })
        folder = Path(tempfile.mkdtemp(prefix="gssl-fetched-"))
        with mock.patch.dict("os.environ", {"OLD_PANEL_PASSWORD": "pw"}):
            cmd.fetch("https://old.test", "someone", folder)
        self.assertEqual(
            json.loads((folder / "divisions.json").read_text(encoding="utf-8")),
            [{"id": 1, "name": "Dhaka"}],
        )
        # And it says what it has just written to disk.
        self.assertIn("national IDs", cmd.stdout.getvalue())

        out = StringIO()
        call_command("import_operations", str(folder), stdout=out)
        self.assertEqual(Division.objects.get().name, "Dhaka")
        self.assertEqual(HouseholdClient.objects.get().name, "A household")


class PrivacyOfTheImportTests(TestCase):
    """
    What the importer writes is personal data, and it lands in a folder
    somebody named on the command line -- quite possibly inside this
    repository.
    """

    def test_the_folder_is_made_to_ignore_itself(self):
        folder = Path(tempfile.mkdtemp(prefix="gssl-sealed-"))
        write(folder, "divisions.json", [{"id": 1, "name": "Dhaka"}])
        call_command("import_operations", str(folder), stdout=StringIO())
        marker = folder / ".gitignore"
        self.assertTrue(marker.is_file())
        self.assertIn("*", marker.read_text(encoding="utf-8"))

    def test_a_gitignore_that_is_already_there_is_left_alone(self):
        folder = Path(tempfile.mkdtemp(prefix="gssl-sealed-"))
        (folder / ".gitignore").write_text("mine\n", encoding="utf-8")
        write(folder, "divisions.json", [])
        call_command("import_operations", str(folder), stdout=StringIO())
        self.assertEqual(
            (folder / ".gitignore").read_text(encoding="utf-8"), "mine\n",
        )

    def test_the_private_upload_directory_is_not_in_git(self):
        """Feedback attachments and signed survey forms live there."""
        from django.conf import settings

        rules = (Path(settings.BASE_DIR).parent / ".gitignore").read_text(
            encoding="utf-8"
        )
        self.assertIn("gssl_site/private/", rules)
        self.assertIn("gssl_site/media/", rules)


class RealRecordTests(TestCase):
    """
    What the first real import taught the importer.

    Every case here is a row the old panel actually holds, found by running
    it against 200 clients and 1383 surveys. They are the difference between
    "the command works" and "the records are here".
    """

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="gssl-real-"))

    def load(self, name, rows):
        write(self.folder, name, rows)
        out = StringIO()
        call_command("import_operations", str(self.folder), stdout=out)
        return out.getvalue()

    def test_a_date_typed_on_a_tablet_is_read(self):
        """All 1383 surveys are dd.mm.yyyy or dd.mm.yy, not ISO."""
        self.load("surveys.json", [
            {"id": 1, "name": "A", "survey_date": "19.08.2024"},
            {"id": 2, "name": "B", "survey_date": "15.08.24"},
            {"id": 3, "name": "C", "survey_date": "2024-08-19"},
        ])
        self.assertEqual(
            [s.survey_date for s in Survey.objects.order_by("legacy_id")],
            [date(2024, 8, 19), date(2024, 8, 15), date(2024, 8, 19)],
        )

    def test_a_date_written_the_american_way_round_is_still_read(self):
        """One row of 1383 says 6/26/24. Day-first is tried first, so this
        only catches the ones day-first cannot be."""
        self.load("surveys.json", [{"id": 1, "name": "A", "survey_date": "6/26/24"}])
        self.assertEqual(Survey.objects.get().survey_date, date(2024, 6, 26))

    def test_something_that_is_not_a_date_leaves_the_column_empty(self):
        output = self.load("surveys.json", [
            {"id": 1, "name": "A", "survey_date": "Surver Data of Sample"},
        ])
        self.assertIsNone(Survey.objects.get().survey_date)
        self.assertIn("no readable date", output)

    def test_an_answer_that_is_a_range_is_kept_as_written(self):
        """meals_cooked_per_day is "2-3" in 1113 of them."""
        self.load("surveys.json", [
            {"id": 1, "name": "A", "meals_cooked_per_day": "2-3"},
        ])
        self.assertEqual(Survey.objects.get().meals_cooked_per_day, "2-3")

    def test_a_whole_object_in_a_name_column_becomes_the_name(self):
        """A client's upazila, union and village come back as objects."""
        self.load("clients.json", [{
            "id": 1, "name": "A household",
            "upazila": {"id": 3, "name": "Shibalaya", "district": 1},
            "union": {"id": 2, "name": "Aruya"},
            "village": {"id": 7, "name": "Nathpara"},
            "field_user": {"id": 4, "first_name": "Field", "last_name": "Officer",
                           "username": "fo1"},
        }])
        client = HouseholdClient.objects.get()
        self.assertEqual(client.upazila, "Shibalaya")
        self.assertEqual(client.union, "Aruya")
        self.assertEqual(client.village, "Nathpara")
        self.assertEqual(client.field_user, "Field Officer")

    def test_a_missing_number_falls_back_to_the_column_default(self):
        """Both products come across with no quantity at all."""
        output = self.load("products.json", [
            {"id": 10, "title": "Single Burner Stove", "quantity": None},
        ])
        self.assertEqual(Product.objects.get().quantity, 0)
        self.assertNotIn("refused", output)

    def test_a_row_the_database_refuses_does_not_stop_the_others(self):
        """
        A negative count is what stopped the first real run: one client of
        two hundred, and the other 199 were lost with it.
        """
        output = self.load("surveys.json", [
            {"id": 1, "name": "A"},
            {"id": 2, "name": "B", "total_family_members": -5},
            {"id": 3, "name": "C"},
        ])
        self.assertEqual(Survey.objects.count(), 2)
        self.assertIn("would not go in", output)
        self.assertIn("2:", output)

    def test_a_file_on_the_old_server_keeps_its_address(self):
        self.load("surveys.json", [{
            "id": 1, "name": "A", "pdf_file": "/media/surveys/44.pdf",
            "image1": "/media/surveys/44-1.jpg", "image2": None,
        }])
        survey = Survey.objects.get()
        self.assertEqual(survey.legacy_pdf, "/media/surveys/44.pdf")
        self.assertEqual(survey.legacy_images, ["/media/surveys/44-1.jpg"])
        # And the field for a file held here is still empty, because it is.
        self.assertFalse(survey.pdf_file)

    def test_what_cannot_be_right_is_said_out_loud(self):
        self.load("clients.json", [{"id": 1, "name": "A", "no_of_children": -1}])
        output = self.load("surveys.json", [
            {"id": 1, "name": "A", "survey_date": "19.09.2035"},
            {"id": 2, "name": "B", "longitude": 8999476.0, "latitude": 23.8},
        ])
        self.assertIn("dated in the future", output)
        self.assertIn("outside Bangladesh", output)
        self.assertIn("negative number of children", output)
        # Reported, not corrected: it is Green Spark's data.
        self.assertEqual(HouseholdClient.objects.get().no_of_children, -1)
        self.assertEqual(Survey.objects.get(legacy_id=1).survey_date, date(2035, 9, 19))
