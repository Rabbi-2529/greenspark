"""
The office side of the console as Green Spark asked for it in December:
one Regions page, forms that pick places from the database, long forms one
step at a time, and roles an administrator makes -- Office admin, Field
officer and Validator to start with.
"""

from __future__ import annotations

import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.operations.models import Client as Household
from apps.operations.models import (
    District, Division, Region, Sale, Survey, SurveyImage, Upazila,
)

from . import roles
from .forms import RegionForm
from .models import Role
from .registry import registry
from .tests import make_user

User = get_user_model()


def holder_of(role_name: str, username: str):
    """A staff account holding one of the roles made in the console."""
    user = make_user(username, rank=roles.VIEWER)
    user.groups.add(Role.objects.get(name=role_name).group)
    return user


class RegionsPageTests(TestCase):
    """Divisions, districts, upazilas and regions on one page."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("regions-admin", rank=roles.ADMINISTRATOR)
        cls.rajshahi = Division.objects.create(name="Rajshahi")
        cls.dhaka = Division.objects.create(name="Dhaka")
        cls.bogura = District.objects.create(name="Bogura", division=cls.rajshahi)
        cls.shajahanpur = Upazila.objects.create(
            name="Shajahanpur", district=cls.bogura, division=cls.rajshahi,
        )
        cls.region = Region.objects.create(
            name="Bogura north", division=cls.rajshahi, district=cls.bogura,
            upazila=cls.shajahanpur,
        )
        Household.objects.create(name="A household", region=cls.region)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_everything_is_on_the_one_page_in_its_place(self):
        body = self.client.get(reverse("console:list", args=["regions"])).content.decode()
        for name in ("Rajshahi", "Dhaka", "Bogura", "Shajahanpur", "Bogura north"):
            self.assertIn(name, body)
        self.assertIn("No districts in this division yet.", body)   # Dhaka
        self.assertIn("1 household", body)
        self.assertIn(registry.get("upazilas").edit_url(self.shajahanpur.pk), body)
        self.assertIn(registry.get("divisions").delete_url(self.dhaka.pk), body)

    def test_a_search_keeps_the_places_around_what_it_found(self):
        body = self.client.get(
            reverse("console:list", args=["regions"]), {"q": "north"},
        ).content.decode()
        self.assertIn("Bogura north", body)
        self.assertIn("Rajshahi", body)        # the division it is in
        self.assertNotIn(">Dhaka<", body)

    def test_the_menu_has_regions_and_nothing_under_it(self):
        body = self.client.get(reverse("console:dashboard")).content.decode()
        self.assertIn("Regions list", body)
        self.assertIn("Create Region", body)
        self.assertNotIn("Divisions list", body)
        self.assertNotIn("Create Upazila", body)

    def test_a_district_saved_on_its_own_goes_back_to_regions(self):
        response = self.client.post(
            registry.get("region-districts").edit_url(self.bogura.pk),
            {"name": "Bogura", "division": self.rajshahi.pk},
        )
        self.assertRedirects(response, reverse("console:list", args=["regions"]),
                             fetch_redirect_response=False)


class RegionFormTests(TestCase):
    """Create Region: pick the places it is in, or add them with it."""

    @classmethod
    def setUpTestData(cls):
        cls.rajshahi = Division.objects.create(name="Rajshahi")
        cls.khulna = Division.objects.create(name="Khulna")
        cls.bogura = District.objects.create(name="Bogura", division=cls.rajshahi)

    def test_a_new_division_district_and_upazila_come_with_the_region(self):
        form = RegionForm(data={
            "name": "Satkhira south", "new_division": "Barishal",
            "new_district": "Patuakhali", "new_upazila": "Kalapara",
        })
        self.assertTrue(form.is_valid(), form.errors)
        region = form.save()
        self.assertEqual(region.upazila.name, "Kalapara")
        self.assertEqual(region.district.name, "Patuakhali")
        self.assertEqual(region.division.name, "Barishal")
        self.assertEqual(region.upazila.district, region.district)
        self.assertEqual(region.upazila.division, region.division)

    def test_picking_a_district_files_it_under_that_district_s_division(self):
        form = RegionForm(data={"name": "Bogura west", "district": self.bogura.pk})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().division, self.rajshahi)

    def test_a_district_from_another_division_is_refused(self):
        form = RegionForm(data={
            "name": "Mixed", "division": self.khulna.pk, "district": self.bogura.pk,
        })
        self.assertFalse(form.is_valid())
        self.assertIn("district", form.errors)

    def test_a_new_district_needs_a_division(self):
        form = RegionForm(data={"name": "Nowhere", "new_district": "Somewhere"})
        self.assertFalse(form.is_valid())
        self.assertIn("new_district", form.errors)

    def test_typing_a_division_that_exists_reuses_it(self):
        form = RegionForm(data={"name": "Again", "new_division": "rajshahi"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().division, self.rajshahi)
        self.assertEqual(Division.objects.filter(name__iexact="rajshahi").count(), 1)

    def test_each_district_says_which_division_it_belongs_to(self):
        html = str(RegionForm()["district"])
        self.assertIn(f'data-parent="{self.rajshahi.pk}"', html)
        self.assertIn('data-cns-parent="division"', html)


class PickFromTheDatabaseTests(TestCase):
    """A client's upazila is chosen from the ones in the database."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("pick-admin", rank=roles.ADMINISTRATOR)
        division = Division.objects.create(name="Rajshahi")
        district = District.objects.create(name="Bogura", division=division)
        Upazila.objects.create(name="Shajahanpur", district=district, division=division)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_the_client_form_offers_the_upazilas_by_district(self):
        body = self.client.get(registry.get("clients").create_url()).content.decode()
        self.assertIn('<optgroup label="Bogura">', body)
        self.assertIn('<option value="Shajahanpur">Shajahanpur</option>', body)
        self.assertNotIn("---------", body)
        self.assertIn("Choose…", body)

    def test_an_imported_upazila_not_in_the_list_stays_chosen(self):
        household = Household.objects.create(name="Imported", upazila="Sherpur")
        body = self.client.get(registry.get("clients").edit_url(household.pk)).content.decode()
        self.assertIn('<option value="Sherpur" selected>Sherpur</option>', body)


class SteppedFormTests(TestCase):
    """Long forms go one section at a time; short ones stay on one screen."""

    def setUp(self):
        self.client.force_login(make_user("steps-admin", rank=roles.ADMINISTRATOR))

    def test_the_client_form_is_in_steps(self):
        body = self.client.get(registry.get("clients").create_url()).content.decode()
        self.assertIn("data-cns-steps", body)
        self.assertIn("Step 1 of 7", body)
        self.assertIn('data-cns-step="Where they live"', body)
        self.assertIn("data-cns-next", body)

    def test_a_region_is_one_screen(self):
        body = self.client.get(registry.get("regions").create_url()).content.decode()
        self.assertNotIn("data-cns-steps", body)
        self.assertIn("Or add a new division", body)


class RoleTests(TestCase):
    """The three roles Green Spark asked for, and the means to make more."""

    def test_the_three_roles_are_ready(self):
        self.assertEqual(
            set(Role.objects.values_list("name", flat=True)),
            {"Office admin", "Field officer", "Validator"},
        )

    def test_office_admin_can_do_what_the_super_admin_can(self):
        user = holder_of("Office admin", "office-admin")
        self.assertEqual(roles.rank_of(user), roles.ADMINISTRATOR)
        self.assertEqual(roles.label_of(user), "Office admin")
        self.client.force_login(user)
        self.assertEqual(self.client.get(registry.get("roles").url()).status_code, 200)
        self.assertEqual(self.client.get(registry.get("staff").url()).status_code, 200)

    def test_a_field_officer_creates_clients_and_cannot_change_them(self):
        officer = holder_of("Field officer", "field-officer")
        self.client.force_login(officer)
        clients = registry.get("clients")

        response = self.client.post(clients.create_url(), {"name": "New household", "status": "created"})
        self.assertEqual(response.status_code, 302)
        household = Household.objects.get(name="New household")

        # Opening it gives the record to read, not the form.
        response = self.client.get(clients.edit_url(household.pk))
        self.assertRedirects(response, clients.view_url(household.pk), fetch_redirect_response=False)
        response = self.client.post(clients.edit_url(household.pk), {"name": "Changed"})
        household.refresh_from_db()
        self.assertEqual(household.name, "New household")
        self.assertEqual(self.client.get(clients.delete_url(household.pk)).status_code, 403)

    def test_a_field_officer_sees_surveys_and_clients_only(self):
        self.client.force_login(holder_of("Field officer", "field-officer-2"))
        body = self.client.get(reverse("console:dashboard")).content.decode()
        self.assertIn("Clients list", body)
        self.assertIn("Create Survey", body)
        self.assertNotIn("Sales list", body)
        self.assertNotIn("Home page", body)
        self.assertEqual(self.client.get(registry.get("sales").url()).status_code, 403)
        self.assertEqual(self.client.get(registry.get("projects").url()).status_code, 403)

    def test_a_validator_opens_on_the_validator_panel_and_reads_only(self):
        Survey.objects.create(name="Surveyed household")
        household = Household.objects.create(name="Checked household")
        validator = holder_of("Validator", "verifier")
        self.client.force_login(validator)

        body = self.client.get(reverse("console:dashboard")).content.decode()
        self.assertIn("Validator panel", body)
        self.assertIn("Records to check", body)
        self.assertIn(registry.get("clients").export_url(), body)
        self.assertNotIn("Pending work", body)

        clients = registry.get("clients")
        self.assertEqual(self.client.get(clients.view_url(household.pk)).status_code, 200)
        self.assertEqual(self.client.get(clients.create_url()).status_code, 403)
        self.assertEqual(self.client.get(clients.export_url()).status_code, 200)
        self.assertEqual(self.client.get(registry.get("enquiries").url()).status_code, 403)

    def test_an_administrator_makes_a_role_screen_by_screen(self):
        self.client.force_login(make_user("role-maker", rank=roles.ADMINISTRATOR))
        response = self.client.post(registry.get("roles").create_url(), {
            "name": "Stock keeper",
            "description": "Keeps the stove count right.",
            "can__products": ["view", "edit"],
            "can__sales": ["view"],
        })
        self.assertEqual(response.status_code, 302)
        role = Role.objects.get(name="Stock keeper")
        self.assertEqual(role.permissions, {"products": ["view", "edit"], "sales": ["view"]})
        self.assertTrue(Group.objects.filter(name="Stock keeper").exists())

        keeper = holder_of("Stock keeper", "keeper")
        products = registry.get("products")
        self.assertTrue(products.may_edit(keeper))
        self.assertFalse(products.may_create(keeper))
        self.assertFalse(registry.get("clients").may_view(keeper))

    def test_a_role_cannot_take_a_built_in_rank_s_name(self):
        self.client.force_login(make_user("role-maker-2", rank=roles.ADMINISTRATOR))
        response = self.client.post(registry.get("roles").create_url(), {"name": "Editors"})
        self.assertEqual(response.status_code, 400)

    def test_nobody_below_an_administrator_sees_roles(self):
        self.client.force_login(make_user("publisher", rank=roles.PUBLISHER))
        self.assertEqual(self.client.get(registry.get("roles").url()).status_code, 403)

    def test_the_staff_form_gives_an_account_a_role(self):
        self.client.force_login(make_user("staff-admin", rank=roles.ADMINISTRATOR))
        editor = make_user("becomes-officer", rank=roles.EDITOR)
        officer = Role.objects.get(name="Field officer")
        response = self.client.post(registry.get("staff").edit_url(editor.pk), {
            "username": "becomes-officer", "email": "o@example.test",
            "first_name": "", "last_name": "",
            "role": f"role-{officer.pk}", "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)
        editor = User.objects.get(pk=editor.pk)
        self.assertEqual(
            set(editor.groups.values_list("name", flat=True)), {"Field officer"},
        )
        self.assertEqual(roles.label_of(editor), "Field officer")

    def test_messages_are_website_control(self):
        self.assertEqual(registry.category_of("Messages"), registry.WEBSITE_CONTROL)


class RecordFilesTests(TestCase):
    """
    A survey's signed form and photographs are private: the form that edits
    it must still open, and the record shows them with a link that hands
    them over and logs it.
    """

    def setUp(self):
        self.private = tempfile.mkdtemp(prefix="gssl-private-")
        self.addCleanup(shutil.rmtree, self.private, True)
        self.settings = override_settings(PRIVATE_ROOT=self.private)
        self.settings.enable()
        self.addCleanup(self.settings.disable)
        self.client.force_login(make_user("files-admin", rank=roles.ADMINISTRATOR))
        self.survey = Survey.objects.create(name="Rahima Begum")
        self.survey.pdf_file.save("form.pdf", ContentFile(b"%PDF-1.4 signed"))
        self.photo = SurveyImage(survey=self.survey)
        self.photo.image.save("kitchen.jpg", ContentFile(b"a photograph"))

    def test_a_survey_with_private_files_opens_for_editing(self):
        response = self.client.get(registry.get("surveys").edit_url(self.survey.pk))
        self.assertEqual(response.status_code, 200)
        self.assertIn("form.pdf", response.content.decode())

    def test_the_record_lists_its_photographs(self):
        body = self.client.get(registry.get("surveys").view_url(self.survey.pk)).content.decode()
        self.assertIn("kitchen", body)
        self.assertIn(
            reverse("console:row_file", args=["surveys", self.survey.pk, self.photo.pk]), body,
        )

    def test_a_photograph_is_handed_over_and_logged(self):
        from .models import AuditEntry

        url = reverse("console:row_file", args=["surveys", self.survey.pk, self.photo.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"a photograph")
        self.assertTrue(
            AuditEntry.objects.filter(action="download", object_id=str(self.survey.pk)).exists()
        )

    def test_a_photograph_of_another_survey_is_not_found(self):
        other = Survey.objects.create(name="Someone else")
        url = reverse("console:row_file", args=["surveys", other.pk, self.photo.pk])
        self.assertEqual(self.client.get(url).status_code, 404)


class RelatedRecordsTests(TestCase):
    """A client's record lists the surveys and sales that point at it."""

    def test_a_client_shows_their_surveys_and_sales(self):
        self.client.force_login(make_user("related-admin", rank=roles.ADMINISTRATOR))
        household = Household.objects.create(name="Karim household")
        Survey.objects.create(name="Karim survey", client=household)
        Sale.objects.create(client=household)
        body = self.client.get(registry.get("clients").view_url(household.pk)).content.decode()
        self.assertIn("Karim survey", body)
        self.assertIn("Sales", body)
