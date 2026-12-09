"""
import_old_database: the backup's rebuild of the old system's database,
loaded into the console.

Each test builds a small stand-in for that database -- the same tables and
column names, a handful of rows -- rather than reading the real one, which
holds people's names and national IDs and is not in this repository.
"""

from __future__ import annotations

import hashlib
import shutil
import sqlite3
import tempfile
import zipfile
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings

from .management.commands import import_old_database as command
from .models import (
    Client,
    ClientImage,
    Division,
    Product,
    ProductImage,
    RawMaterial,
    RawMaterialDelivery,
    Region,
    Sale,
    SaleImage,
    Survey,
    SurveyImage,
    Union,
    Village,
)

TABLES = {
    "api_division": ("name",),
    "api_district": ("name", "division_id"),
    "api_upazila": ("name", "district_id", "division_id"),
    "api_region": ("name", "latitude", "longitude", "division_id", "district_id", "upazila_id"),
    "api_union": ("name", "region_id"),
    "api_village": ("name", "union_id"),
    "api_product": ("title", "quantity"),
    "api_productimage": ("image", "product_id"),
    "api_inventorytransaction": (
        "date", "double_burner", "double_lid", "double_strainer", "single_burner",
        "single_lid", "single_strainer", "chimeny", "ring", "cap", "remarks", "product_id",
        "warehouse_id",
    ),
    "accounts_user": (
        "username", "first_name", "last_name", "email", "role", "created_at", "phone",
        "profile_picture",
    ),
    "api_client": command.CLIENT_TEXT + command.CLIENT_NUMBERS + command.CLIENT_DATES + (
        "head_office_location_id", "field_supervisor_id", "field_user_id", "village_id",
        "union_id", "upazila_id", "region_id", "home_location_latitude",
        "home_location_longitude", "is_active", "pdf_file", "image1", "image2", "image3",
        "created_at", "updated_at",
    ),
    "api_saleinstallation": command.SALE_TEXT + command.SALE_DATES + (
        "client_id", "region_id", "type_of_green_ics_offered", "date_of_installation",
        "status", "head_office_location_id", "location_latitude", "location_longitude",
        "pdf_file", "image1", "image2", "image3",
    ),
    "survey_surveydata": command.SURVEY_TEXT + command.SURVEY_NUMBERS + (
        "survey_date", "latitude", "longitude", "pdf_file", "image1", "image2", "image3",
        "created_at", "updated_at",
    ),
    "survey_survey": ("title_of_project",),
}

ROWS = {
    "api_division": [{"id": 11, "name": "Dhaka"}],
    "api_district": [{"id": 18, "name": "Manikganj", "division_id": 11}],
    "api_upazila": [
        {"id": 15, "name": "Manikganj Sadar", "district_id": 18, "division_id": 11},
        {"id": 16, "name": "Ghior", "district_id": 18, "division_id": 11},
    ],
    "api_region": [
        {"id": 9, "name": "Manikganj Sadar", "division_id": 11, "district_id": 18, "upazila_id": 15},
        {"id": 12, "name": "Ghior", "division_id": 11, "district_id": 18, "upazila_id": 16},
    ],
    "api_union": [{"id": 2, "name": "Nali", "region_id": 12}],
    "api_village": [{"id": 2, "name": "Ramdiya Nali", "union_id": 2}],
    "api_product": [
        {"id": 10, "title": "Single Burner Stove"},
        {"id": 11, "title": "Double Burner Stove"},
    ],
    "api_productimage": [{"id": 14, "image": "product_images/single.jpg", "product_id": 10}],
    "api_inventorytransaction": [
        {"id": 4, "date": "2025-02-01", "single_burner": 30, "double_burner": 169,
         "double_lid": 169, "chimeny": 178, "ring": 169, "cap": 169, "remarks": "All Ok",
         "product_id": 11, "warehouse_id": 9},
        {"id": 8, "date": "2025-07-10", "single_burner": 30, "double_burner": None,
         "single_lid": 30, "chimeny": 30, "product_id": 10, "warehouse_id": 12},
    ],
    "accounts_user": [
        {"id": 48, "username": "old-admin", "first_name": "Office", "last_name": "Admin",
         "email": "admin@example.test", "role": "admin", "created_at": "2024-11-02 06:25:20"},
        {"id": 62, "username": "officer1", "first_name": "Field", "last_name": "Officer",
         "email": "officer@example.test", "role": "field_user", "created_at": "2024-12-01 09:00:00"},
        {"id": 61, "username": "supervisor", "first_name": "Field", "last_name": "Supervisor",
         "email": "", "role": "field_supervisor", "created_at": None, "phone": "01700000000",
         "profile_picture": "profile_pic/supervisor.jpg"},
    ],
    "api_client": [{
        "id": 93, "form_no": "1", "name": "Sample Household", "sex": "female",
        "national_id": "0000000000", "address": "Ramdiya Nali, Ghior", "word_no": "4",
        "representative_name": "Field Officer", "area_manager": "Area Manager",
        "cooking_device": "traditional", "place_for_cooking": "semi_indoor",
        "type_of_fuel_used": "wood_bio_mixed", "type_of_green_ics_offered": "double",
        "status": "created", "times_cook_per_day": "3", "no_of_children": 2,
        "introducer_date": "2024-11-15", "date_of_installation": "2025-02-07",
        "head_office_location_id": 16, "field_supervisor_id": 48, "field_user_id": 62,
        "village_id": 2, "union_id": 2, "upazila_id": 16, "region_id": 12,
        "home_location_latitude": 23.84791294, "home_location_longitude": 89.9772655,
        "is_active": 1, "pdf_file": "0001_CAF.pdf", "image1": "client/0001_1.jpg",
        "created_at": "2025-10-20 10:41:03.361686", "updated_at": "2025-10-20 10:41:03.361695",
    }],
    "api_saleinstallation": [
        {"id": 34, "client_id": 93, "region_id": 9, "type_of_green_ics_offered": "double",
         "form_no": "1", "installation_date": "2025-02-07", "date_of_installation": "2025-02-08",
         "installer_name": "Field Officer", "installer_id": "GSSL005", "installed_area": "indoor",
         "green_ics_serial_no": "1", "next_monitoring_date": "2025-05-07", "status": "pending",
         "head_office_location_id": "15", "location_latitude": 23.8107193,
         "location_longitude": 89.9553384, "pdf_file": "SLS_1.pdf",
         "image1": "installation/1_1.jpg", "image2": "installation/1_2.jpg"},
        {"id": 35, "client_id": None, "region_id": 9, "type_of_green_ics_offered": "single",
         "form_no": "66", "date_of_installation": "2025-02-22", "status": "pending"},
    ],
    "survey_surveydata": [
        {"id": 1394, "serial_no": 1, "form_no": 1, "name": "Sample Survey",
         "union": "Manikganj Municipality", "upazila": "Manikganj Sadar",
         "survey_date": "8/6/24", "meals_cooked_per_day": "2-3", "enough_fuel": "true",
         "total_family_members": 4, "latitude": 23.848611, "longitude": 89.978776,
         "pdf_file": "001-Form.pdf", "image1": "survey_image/0001-1pic.jpg",
         "created_at": "2024-11-03 04:43:13.631397", "updated_at": "2024-11-03 04:43:13.631403"},
        {"id": 2615, "form_no": 2, "name": "Undated", "survey_date": "Surver Data of Sample"},
        {"id": 1832, "form_no": 3, "name": "Year counted up", "survey_date": "19.09.2035",
         "created_at": "2024-11-07 07:29:48.898621"},
    ],
    "survey_survey": [{"id": 3, "title_of_project": "vpa"}],
}


def build_old_database(folder: Path) -> Path:
    path = folder / "db.sqlite3"
    db = sqlite3.connect(path)
    for table, columns in TABLES.items():
        # Quoted: one of the old columns is called "union".
        quoted = ", ".join(f'"{name}"' for name in columns)
        db.execute(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY, {quoted})')
        for row in ROWS[table]:
            names = ", ".join(f'"{name}"' for name in row)
            db.execute(
                f'INSERT INTO "{table}" ({names}) VALUES ({", ".join("?" for _ in row)})',
                list(row.values()),
            )
    db.commit()
    db.close()
    return path


class ImportOldDatabaseTests(TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp(prefix="gssl-old-database-"))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.path = build_old_database(folder)

    def run_import(self, *args) -> str:
        out = StringIO()
        call_command("import_old_database", str(self.path), *args, stdout=out)
        return out.getvalue()

    def test_places_come_across_with_unions_under_their_upazila(self):
        self.run_import()
        self.assertEqual(Division.objects.get().name, "Dhaka")
        self.assertEqual(Region.objects.count(), 2)
        self.assertEqual(Union.objects.get().upazila.name, "Ghior")
        self.assertEqual(Village.objects.get().union.name, "Nali")

    def test_a_client_s_links_become_names(self):
        self.run_import()
        client = Client.objects.get(legacy_id=93)
        self.assertEqual(
            (client.village, client.union, client.upazila, client.head_office_location),
            ("Ramdiya Nali", "Nali", "Ghior", "Ghior"),
        )
        self.assertEqual((client.field_user, client.field_supervisor), ("Field Officer", "Office Admin"))
        self.assertEqual(client.region.name, "Ghior")
        self.assertEqual(client.get_times_cook_per_day_display(), "3-4")
        self.assertEqual(client.get_place_for_cooking_display(), "Semi indoor")
        self.assertEqual(str(client.home_location_latitude), "23.847913")
        self.assertEqual(client.created_at.year, 2025)

    def test_a_client_s_monitoring_date_comes_from_its_sale(self):
        self.run_import()
        self.assertEqual(str(Client.objects.get(legacy_id=93).date_of_scheduled_monitoring), "2025-05-07")

    def test_a_sale_gets_the_stove_it_was_counted_against(self):
        self.run_import()
        sale = Sale.objects.get(legacy_id=34)
        self.assertEqual(sale.product.title, "Double Burner Stove")
        self.assertEqual(str(sale.sold_on), "2025-02-08")
        self.assertEqual(str(sale.installation_date), "2025-02-07")
        self.assertEqual((sale.installer_name, sale.green_ics_serial_no), ("Field Officer", "1"))
        self.assertEqual(sale.head_office_location, "Manikganj Sadar")
        self.assertEqual(sale.legacy_pdf, command.OLD_MEDIA + "SLS_1.pdf")
        self.assertEqual(len(sale.legacy_images), 2)
        self.assertIsNone(Sale.objects.get(legacy_id=35).client)

    def test_stock_starts_at_what_the_old_dashboard_showed(self):
        self.run_import()
        # Received 60 single and 169 double burners; 1 of each sold.
        self.assertEqual(Product.objects.get(legacy_id=10).quantity, 59)
        self.assertEqual(Product.objects.get(legacy_id=11).quantity, 168)

    def test_the_stock_deliveries_become_raw_materials(self):
        self.run_import()
        stock = dict(RawMaterial.objects.values_list("name", "quantity"))
        # Received less one for each stove sold that uses the part: one
        # single and one double were sold.
        self.assertEqual(stock["Double burner"], 168)
        self.assertEqual(stock["Double lid"], 168)
        self.assertEqual(stock["Single burner"], 59)
        self.assertEqual(stock["Chimney"], 206)
        self.assertEqual(stock["Cap"], 167)
        chimney = RawMaterial.objects.get(name="Chimney")
        self.assertEqual(chimney.used_in, "Double Burner Stove, Single Burner Stove")
        delivery = RawMaterialDelivery.objects.get(legacy_id=4)
        self.assertEqual((delivery.product.title, delivery.region.name, delivery.remarks),
                         ("Double Burner Stove", "Manikganj Sadar", "All Ok"))
        self.assertIn("Double burner 169", delivery.contents)

    def test_stock_comes_across_onto_products_already_here(self):
        # The API importer ran first and left both stoves at nought.
        Product.objects.create(legacy_id=10, title="Single Burner Stove")
        Product.objects.create(legacy_id=11, title="Double Burner Stove")
        self.run_import()
        self.assertEqual(Product.objects.get(legacy_id=10).quantity, 59)
        self.assertEqual(Product.objects.get(legacy_id=11).quantity, 168)

    def test_a_survey_dated_after_it_was_recorded_gets_that_year(self):
        self.run_import()
        survey = Survey.objects.get(legacy_id=1832)
        self.assertEqual(str(survey.survey_date), "2024-09-19")
        self.assertEqual(survey.extra, {"survey_date": "19.09.2035"})
        # A second run does not move it again.
        self.run_import()
        self.assertEqual(str(Survey.objects.get(legacy_id=1832).survey_date), "2024-09-19")

    def test_a_second_run_updates_rather_than_doubles(self):
        self.run_import()
        Product.objects.filter(legacy_id=10).update(quantity=12)
        out = self.run_import()
        self.assertIn("1 updated", out)
        self.assertEqual(Client.objects.count(), 1)
        self.assertEqual(Sale.objects.count(), 2)
        self.assertEqual(Survey.objects.count(), 3)
        self.assertEqual(RawMaterial.objects.count(), 9)
        self.assertEqual(RawMaterialDelivery.objects.count(), 2)
        # Stock counted since the first run is not put back.
        self.assertEqual(Product.objects.get(legacy_id=10).quantity, 12)

    def test_a_survey_date_nobody_can_read_is_kept_as_written(self):
        self.run_import()
        self.assertEqual(str(Survey.objects.get(legacy_id=1394).survey_date), "2024-06-08")
        undated = Survey.objects.get(legacy_id=2615)
        self.assertIsNone(undated.survey_date)
        self.assertEqual(undated.extra, {"survey_date": "Surver Data of Sample"})

    def test_staff_come_switched_off_and_without_a_password(self):
        User = get_user_model()
        User.objects.create_user("officer1", password="kept-as-it-is-1")
        self.run_import()
        admin = User.objects.get(username="old-admin")
        self.assertFalse(admin.is_active)
        self.assertFalse(admin.has_usable_password())
        self.assertEqual([g.name for g in admin.groups.all()], ["Office admin"])
        supervisor = User.objects.get(username="supervisor")
        self.assertEqual([g.name for g in supervisor.groups.all()], ["Supervisor"])
        self.assertEqual(supervisor.console_profile.phone, "01700000000")
        # An account already here is not touched.
        self.assertTrue(User.objects.get(username="officer1").check_password("kept-as-it-is-1"))

    def test_a_dry_run_writes_nothing(self):
        out = self.run_import("--dry-run")
        self.assertIn("Dry run", out)
        self.assertFalse(Client.objects.exists())
        self.assertFalse(get_user_model().objects.filter(username="old-admin").exists())

    def test_it_says_what_did_not_come_across(self):
        out = self.run_import()
        self.assertNotIn("Villages (1)", out)
        self.assertIn("Villages           1 new", out)
        for words in ("Raw material deliveries 2 new", "Survey batches (1)",
                      "1 sale(s) had no client", "1 survey(s) were dated after"):
            self.assertIn(words, out)

    def test_the_backup_is_not_changed(self):
        before = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.run_import()
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), before)

    def test_anything_but_the_old_database_is_refused(self):
        with self.assertRaises(CommandError):
            call_command("import_old_database", str(self.path.with_name("nowhere.sqlite3")))
        other = self.path.with_name("other.sqlite3")
        sqlite3.connect(other).close()
        with self.assertRaises(CommandError):
            call_command("import_old_database", str(other), stdout=StringIO())


class ImportOldFilesTests(TestCase):
    """
    --media: the signed forms and photographs, read from the backup's media
    zips and stored against the records they belong to.
    """

    # What the stand-in database names, as the old server's zip held it.
    FILES = {
        "media/0001_CAF.pdf": b"%PDF-1.4 client form",
        "media/client/0001_1.jpg": b"client photo",
        "media/SLS_1.pdf": b"%PDF-1.4 sale form",
        "media/installation/1_1.jpg": b"stove photo one",
        "media/installation/1_2.jpg": b"stove photo two",
        "media/001-Form.pdf": b"%PDF-1.4 survey form",
        # survey_image/0001-1pic.jpg is missing, as some were on the old server.
        "media/product_images/single.jpg": b"product photo",
        "media/profile_pic/supervisor.jpg": b"staff photo",
    }

    def setUp(self):
        folder = Path(tempfile.mkdtemp(prefix="gssl-old-files-"))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.path = build_old_database(folder)
        self.media = folder / "4-backend-media-files"
        self.media.mkdir()
        with zipfile.ZipFile(self.media / "media-1.zip", "w") as archive:
            for name, data in self.FILES.items():
                archive.writestr(name, data)
        storage = folder / "storage"
        self.settings = override_settings(
            PRIVATE_ROOT=str(storage / "private"), MEDIA_ROOT=str(storage / "public"),
        )
        self.settings.enable()
        self.addCleanup(self.settings.disable)

    def run_import(self, *args) -> str:
        out = StringIO()
        call_command(
            "import_old_database", str(self.path), "--media", str(self.media), *args, stdout=out,
        )
        return out.getvalue()

    def test_forms_and_photographs_go_on_their_records(self):
        out = self.run_import()
        client = Client.objects.get(legacy_id=93)
        with client.pdf_file.open("rb") as handle:
            self.assertEqual(handle.read(), b"%PDF-1.4 client form")
        self.assertEqual(ClientImage.objects.get(client=client).sort_order, 1)

        sale = Sale.objects.get(legacy_id=34)
        self.assertTrue(sale.pdf_file.name.endswith("SLS_1.pdf"))
        with SaleImage.objects.get(sale=sale, sort_order=2).image.open("rb") as handle:
            self.assertEqual(handle.read(), b"stove photo two")

        survey = Survey.objects.get(legacy_id=1394)
        self.assertTrue(survey.pdf_file)
        self.assertFalse(SurveyImage.objects.exists())
        self.assertEqual(ProductImage.objects.get().product.legacy_id, 10)

        self.assertIn("3 signed forms, 3 photographs, 1 staff photographs, 1 product photographs", out)
        supervisor = get_user_model().objects.get(username="supervisor")
        with supervisor.console_profile.photo.open("rb") as handle:
            self.assertEqual(handle.read(), b"staff photo")
        self.assertIn("survey_image/0001-1pic.jpg", out)

    def test_a_second_run_copies_nothing_twice(self):
        self.run_import()
        out = self.run_import()
        self.assertIn("nothing new", out)
        self.assertEqual(ClientImage.objects.count(), 1)
        self.assertEqual(SaleImage.objects.count(), 2)
        self.assertEqual(ProductImage.objects.count(), 1)

    def test_media_given_a_part_at_a_time(self):
        # The sale's second photograph is in another zip, given later.
        second = "media/installation/1_2.jpg"
        (self.media / "media-1.zip").unlink()
        with zipfile.ZipFile(self.media / "media-1.zip", "w") as archive:
            for name, data in self.FILES.items():
                if name != second:
                    archive.writestr(name, data)
        self.run_import()
        self.assertEqual(SaleImage.objects.count(), 1)
        later = self.media.with_name("later")
        later.mkdir()
        with zipfile.ZipFile(later / "media-2.zip", "w") as archive:
            archive.writestr(second, self.FILES[second])
        call_command(
            "import_old_database", str(self.path), "--media", str(later), stdout=StringIO(),
        )
        self.assertEqual(
            list(SaleImage.objects.order_by("sort_order").values_list("sort_order", flat=True)),
            [1, 2],
        )

    def test_a_dry_run_counts_and_copies_nothing(self):
        out = self.run_import("--dry-run")
        self.assertIn("Would copy", out)
        self.assertIn("3 signed forms, 3 photographs", out)
        self.assertFalse(Client.objects.exists())
        self.assertFalse(ProductImage.objects.exists())

    def test_a_media_folder_with_nothing_in_it_is_refused(self):
        empty = self.media.with_name("empty")
        empty.mkdir()
        with self.assertRaises(CommandError):
            call_command(
                "import_old_database", str(self.path), "--media", str(empty), stdout=StringIO(),
            )


class UploadDirectoryCheckTests(SimpleTestCase):
    """
    A read-only upload directory used to show up as a 500 on somebody's
    first photograph. It shows up as a failed deploy now.
    """

    def run_check(self):
        from apps.operations.checks import uploads_are_writable

        return uploads_are_writable(None)

    def test_a_writable_pair_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            here = Path(tmp)
            with override_settings(
                MEDIA_ROOT=here / "public", PRIVATE_ROOT=here / "private"
            ):
                self.assertEqual(self.run_check(), [])

    def test_it_leaves_nothing_behind(self):
        with tempfile.TemporaryDirectory() as tmp:
            here = Path(tmp)
            with override_settings(
                MEDIA_ROOT=here / "public", PRIVATE_ROOT=here / "private"
            ):
                self.run_check()
            self.assertEqual(list((here / "public").iterdir()), [])

    def test_an_unwritable_directory_is_reported_with_the_reason(self):
        import errno
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            here = Path(tmp)
            with override_settings(
                MEDIA_ROOT=here / "public", PRIVATE_ROOT=here / "private"
            ):
                blow_up = OSError(errno.EROFS, "Read-only file system")
                with mock.patch.object(Path, "write_bytes", side_effect=blow_up):
                    found = self.run_check()
        self.assertTrue(found)
        self.assertIn("read-only", found[0].msg)
        self.assertEqual(found[0].id, "gssl.E001")
