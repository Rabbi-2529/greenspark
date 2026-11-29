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
        self.assertIn("no column here", output)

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
        for slug in ("clients", "surveys", "products", "sales",
                     "divisions", "region-districts", "upazilas", "regions"):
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
