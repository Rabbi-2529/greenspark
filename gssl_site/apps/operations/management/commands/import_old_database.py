"""
Load the old system's database, from the backup's rebuild of it.

The backup taken of the live system ("Green Spark Existing Backup") holds its
whole backend database in ``5-django-backend/db.sqlite3``: the places, the
clients, the two stoves, every sale and installation, the household surveys
and the staff accounts, each with the id it had on the live server. This
reads that file -- it never writes to it -- and loads it here:

    python manage.py import_old_database "…/5-django-backend/db.sqlite3" --dry-run
    python manage.py import_old_database "…/5-django-backend/db.sqlite3"

Like ``import_operations``, every row is matched on the id it had in the old
system, so a second run updates rather than duplicates, and anything that
does not come across is said out loud at the end.

What changes shape on the way:

* **Unions** belonged to a region there. Here they belong to the region's
  upazila. **Villages** stay under their union.
* **A client's** upazila, union, village, head office and field staff were
  links there. Here they are the names.
* **A sale** had no product, only "single" or "double", and the old dashboard
  counted it against the stove of that name. Here it gets that product.
* **Stock** was worked out there: what the stock deliveries brought in, less
  the stoves sold. The deliveries come across as raw material deliveries,
  their nine parts (burner, lid and strainer for each stove; chimney, ring
  and cap for both) as raw materials. The first time they do, each stove's
  and each part's "in stock" is set to the figure the old dashboard showed,
  less anything sold here since; a later run leaves the figures alone.
* **A survey dated after it was recorded** was typed with the year counting
  up, row after row (19.09.2027, 2028 … 2035 for households surveyed on one
  day). It gets the same day and month in the year it was recorded, and the
  date as it was written is kept with it.
* **Staff accounts** come without passwords, which the backup does not hold,
  and switched off. An administrator sets a password and switches on the
  ones still in use.
* **Photographs and signed forms** keep their addresses on the old server.
  With ``--media``, the files themselves are copied in as well, from the
  backup's media zips (``4-backend-media-files``) or a folder they were
  unpacked into:

      python manage.py import_old_database "…/db.sqlite3" --media "…/4-backend-media-files"

  Each signed form becomes the record's "signed form" and image 1, 2 and 3
  its photographs, in the console's private storage; a stove's photographs
  go on the product, and a staff member's picture on their profile. The website's own pictures in the zips are not
  touched. This part runs after the records are saved, one record at a
  time, so it can be stopped and run again, or given the media a few zips at
  a time: a record that already has its form, or a photograph in that place,
  keeps it.
"""

from __future__ import annotations

import sqlite3
import zipfile
from collections import Counter
from datetime import timezone as dt_timezone
from decimal import Decimal
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from apps.console.models import Role, StaffProfile
from apps.operations.models import (
    Client, ClientImage, District, Division, Product, ProductImage, RawMaterial,
    RawMaterialDelivery, RawMaterialDeliveryItem, Region, Sale, SaleImage, Survey,
    SurveyImage, Union, Upazila, Village,
)

from .import_operations import Command as FromTheApi

# Where the old server served its files from. Kept in front of each file's
# path, the same address import_operations keeps from the API.
OLD_MEDIA = "https://ics.greensparksolutions.com/media/"

# The old staff roles, and the console role each one becomes.
ROLE_OF = {
    "admin": "Office admin", "manager": "Manager",
    "field_supervisor": "Supervisor", "field_user": "Field officer",
}

# Stove parts, as the old stock deliveries counted them (with the old
# spelling of the chimney), the name each has here, and the stoves that use
# one of each. The burner is the stove: the old dashboard's stock of each
# stove was its burners on hand.
PARTS = (
    ("double_burner", "Double burner", ("double",)),
    ("double_lid", "Double lid", ("double",)),
    ("double_strainer", "Double strainer", ("double",)),
    ("single_burner", "Single burner", ("single",)),
    ("single_lid", "Single lid", ("single",)),
    ("single_strainer", "Single strainer", ("single",)),
    ("chimeny", "Chimney", ("single", "double")),
    ("ring", "Ring", ("single", "double")),
    ("cap", "Cap", ("single", "double")),
)
BURNER_OF = {"single": "single_burner", "double": "double_burner"}

CLIENT_TEXT = (
    "form_no", "representative_name", "representative_id", "area_manager",
    "name", "national_id", "sex", "address", "house_no", "word_no",
    "family_member_age_group", "contact_no_mobile", "email", "device_id",
    "cooking_device", "place_for_cooking", "type_of_fuel_used",
    "type_of_green_ics_offered", "status",
)
CLIENT_NUMBERS = (
    "total_family_members", "no_of_adult_household", "no_of_children",
    "age_group_count_0_14", "age_group_count_15_59", "age_group_count_60_plus",
    "times_cook_per_day",
)
CLIENT_DATES = ("introducer_date", "date_of_birth", "date_of_collection", "date_of_installation")

SALE_TEXT = (
    "form_no", "installer_name", "installer_id", "area_manager", "device_id",
    "installed_area", "green_ics_serial_no", "ics_code",
)
SALE_DATES = ("installation_date", "next_monitoring_date")

SURVEY_TEXT = (
    "name", "household_address", "union", "upazila", "cooking_device_types",
    "place_for_cooking", "type_of_fuel_used", "quantity_fuel_month",
    "baseline_fuel_procurement", "other_fuel", "quantity_other_fuel",
    "distance_to_collect_fuel", "time_spent_collecting_fuel", "enough_fuel",
    "stove_burning_hours", "purchase_frequency", "estimated_monthly_spending",
    "main_source_of_income", "family_members_age_group", "meals_cooked_per_day",
    "other_stove_usage", "ash_disposal_method",
)
SURVEY_NUMBERS = (
    "serial_no", "form_no", "total_family_members", "total_female_members",
    "total_male_members",
)


class OldFiles:
    """
    The old server's media folder: the backup's media-*.zip files, read in
    place, or a folder they were unpacked into. Files are found by the path
    the old database gives them ("client/0001_1.jpg").
    """

    def __init__(self, root: Path):
        self.where: dict[str, tuple] = {}
        self.archives: list[zipfile.ZipFile] = []
        archives = sorted(root.glob("media-*.zip"))
        if archives:
            for path in archives:
                archive = zipfile.ZipFile(path)
                self.archives.append(archive)
                for info in archive.infolist():
                    if not info.is_dir():
                        self.where[self.key(info.filename)] = (archive, info.filename)
        else:
            for path in root.rglob("*"):
                if path.is_file():
                    self.where[self.key(path.relative_to(root).as_posix())] = (None, path)

    @staticmethod
    def key(name: str) -> str:
        name = (name or "").lstrip("/")
        return name[len("media/"):] if name.startswith("media/") else name

    def __len__(self) -> int:
        return len(self.where)

    def __contains__(self, name) -> bool:
        return self.key(name) in self.where

    def read(self, name: str) -> bytes | None:
        found = self.where.get(self.key(name))
        if found is None:
            return None
        archive, member = found
        return archive.read(member) if archive else Path(member).read_bytes()

    def close(self) -> None:
        for archive in self.archives:
            archive.close()


class Command(BaseCommand):
    help = "Load the old system's database from the backup (5-django-backend/db.sqlite3)."

    def add_arguments(self, parser):
        parser.add_argument(
            "database", help="The backup's database: 5-django-backend/db.sqlite3.",
        )
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Read everything and report, without writing a row.",
        )
        parser.add_argument(
            "--media", metavar="FOLDER",
            help="Also copy in the signed forms and photographs: the backup's "
                 "4-backend-media-files folder, or a folder its zips were unpacked into.",
        )

    def handle(self, *args, **options):
        path = Path(options["database"])
        if not path.is_file():
            raise CommandError(f"{path} is not a file.")
        try:
            # Read-only: the backup is evidence, and stays as it was.
            self.old = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
            self.old.row_factory = sqlite3.Row
            self.rows("api_client")
        except sqlite3.Error as exc:
            raise CommandError(f"{path} is not the old system's database ({exc}).") from exc

        media = None
        if options["media"]:
            folder = Path(options["media"])
            if not folder.is_dir():
                raise CommandError(f"{folder} is not a folder.")
            media = OldFiles(folder)
            if not len(media):
                raise CommandError(f"There are no files in {folder}.")

        self.tally: dict[str, Counter] = {}
        self.left_out: list[str] = []
        self.stock_note = ""
        self.with_files = 0
        self.copying = media is not None
        with transaction.atomic():
            self.places()
            self.products()
            self.people()
            self.clients()
            self.sales()
            self.surveys()
            self.staff()
            self.report(options["dry_run"])
            if options["dry_run"]:
                transaction.set_rollback(True)
        if media is not None:
            # Outside the transaction above, on purpose: fifteen gigabytes is
            # a long copy, and the records should not wait on it. Each record
            # is finished on its own, so a stopped run picks up where it was.
            self.copy_files(media, options["dry_run"])
            media.close()
        self.old.close()

    # --- reading ---

    def rows(self, table: str) -> list[dict]:
        return [dict(row) for row in self.old.execute(f'SELECT * FROM "{table}" ORDER BY id')]

    @staticmethod
    def text(value) -> str:
        return "" if value is None else str(value).strip()

    @staticmethod
    def number(value):
        try:
            return None if value in (None, "") else int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def date(value):
        return parse_date(str(value)[:10]) if value else None

    @staticmethod
    def moment(value):
        """The old timestamps are UTC, written without a zone."""
        parsed = parse_datetime(str(value)) if value else None
        if parsed and timezone.is_naive(parsed):
            parsed = timezone.make_aware(parsed, dt_timezone.utc)
        return parsed

    @staticmethod
    def place(value):
        """A latitude or longitude, to the six places the columns here keep."""
        if value in (None, ""):
            return None
        return Decimal(str(round(float(value), 6)))

    @staticmethod
    def address(value) -> str:
        return f"{OLD_MEDIA}{value}" if value else ""

    def files(self, row) -> tuple[str, list[str]]:
        pdf = self.address(row.get("pdf_file"))
        pictures = [self.address(row.get(name)) for name in ("image1", "image2", "image3")]
        pictures = [picture for picture in pictures if picture]
        self.with_files += bool(pdf or pictures)
        return pdf, pictures

    # --- writing ---

    def keep(self, model, legacy_id, values, match=None):
        """
        The row this old id became here, brought up to date.

        A row already here with the same name and no old id -- a division
        somebody typed in before the import -- is taken over rather than
        doubled.
        """
        obj = model.objects.filter(legacy_id=legacy_id).first()
        if obj is None and match:
            obj = model.objects.filter(legacy_id=None, **match).first()
        created = obj is None
        if created:
            obj = model()
        for name, value in values.items():
            setattr(obj, name, value)
        obj.legacy_id = legacy_id
        obj.save()
        self.tally.setdefault(model._meta.verbose_name_plural, Counter())[
            "new" if created else "updated"
        ] += 1
        return obj

    def dated(self, model, obj, row) -> None:
        """Keep when the old system first recorded the row, so lists stay in its order."""
        stamps = {name: self.moment(row.get(name)) for name in ("created_at", "updated_at")}
        stamps = {name: value for name, value in stamps.items() if value}
        if stamps:
            model.objects.filter(pk=obj.pk).update(**stamps)

    def places(self) -> None:
        self.division, self.district, self.upazila, self.region = {}, {}, {}, {}
        for row in self.rows("api_division"):
            name = self.text(row["name"])
            self.division[row["id"]] = self.keep(Division, row["id"], {"name": name}, {"name": name})
        for row in self.rows("api_district"):
            values = {"name": self.text(row["name"]), "division": self.division[row["division_id"]]}
            self.district[row["id"]] = self.keep(District, row["id"], values, values)
        for row in self.rows("api_upazila"):
            values = {"name": self.text(row["name"]), "district": self.district[row["district_id"]]}
            self.upazila[row["id"]] = self.keep(
                Upazila, row["id"], {**values, "division": self.division[row["division_id"]]}, values,
            )
        for row in self.rows("api_region"):
            match = {"name": self.text(row["name"]), "upazila": self.upazila[row["upazila_id"]]}
            self.region[row["id"]] = self.keep(Region, row["id"], {
                **match,
                "division": self.division[row["division_id"]],
                "district": self.district[row["district_id"]],
                "latitude": self.place(row["latitude"]),
                "longitude": self.place(row["longitude"]),
            }, match)

        self.union_name, union = {}, {}
        for row in self.rows("api_union"):
            values = {"name": self.text(row["name"]), "upazila": self.region[row["region_id"]].upazila}
            union[row["id"]] = self.keep(Union, row["id"], values, values)
            self.union_name[row["id"]] = values["name"]
        self.village_name = {}
        for row in self.rows("api_village"):
            values = {"name": self.text(row["name"]), "union": union[row["union_id"]]}
            self.keep(Village, row["id"], values, values)
            self.village_name[row["id"]] = values["name"]

    def products(self) -> None:
        self.old_sales = self.rows("api_saleinstallation")
        sold = Counter(self.text(row["type_of_green_ics_offered"]) for row in self.old_sales)
        deliveries = self.rows("api_inventorytransaction")
        received = Counter()
        for row in deliveries:
            for code, _name, _kinds in PARTS:
                received[code] += row[code] or 0
        # The stock figures come across with the deliveries, the first time.
        first_time = not RawMaterialDelivery.objects.filter(legacy_id__isnull=False).exists()

        self.product_of: dict[str, Product] = {}
        product_by_id: dict[int, Product] = {}
        for row in self.rows("api_product"):
            title = self.text(row["title"])
            kind = next((kind for kind in BURNER_OF if kind in title.lower()), None)
            product = self.keep(Product, row["id"], {"title": title}, {"title": title})
            product_by_id[row["id"]] = product
            if kind:
                self.product_of[kind] = product

        # A product's pictures are rows of their own on the old system. Without
        # --media the files stay there, so the product keeps the addresses and
        # the panel shows them from that server; the copy below clears them.
        pictures: dict[int, list[str]] = {}
        for row in self.rows("api_productimage"):
            where = self.address(self.text(row.get("image")))
            if where:
                pictures.setdefault(row["product_id"], []).append(where)
        for legacy_id, shots in pictures.items():
            product = product_by_id.get(legacy_id)
            if product is not None and not product.images.exists():
                product.legacy_images = shots
                product.save(update_fields=["legacy_images"])

        material: dict[str, RawMaterial] = {}
        counts = Counter()
        for order, (code, name, kinds) in enumerate(PARTS, start=1):
            part = (
                RawMaterial.objects.filter(code=code).first()
                or RawMaterial.objects.filter(name__iexact=name).first()
            )
            counts["new" if part is None else "updated"] += 1
            if part is None:
                part = RawMaterial(name=name, sort_order=order)
            part.code = code
            part.save()
            part.products.add(*(self.product_of[kind] for kind in kinds if kind in self.product_of))
            material[code] = part
        self.tally["raw materials"] = counts

        for row in deliveries:
            delivery = self.keep(RawMaterialDelivery, row["id"], {
                "received_on": self.date(row["date"]),
                "product": product_by_id.get(row["product_id"]),
                "region": self.region.get(row["warehouse_id"]),
                "remarks": self.text(row["remarks"]),
            })
            for code, _name, _kinds in PARTS:
                if row[code]:
                    RawMaterialDeliveryItem.objects.update_or_create(
                        delivery=delivery, material=material[code],
                        defaults={"quantity": row[code]},
                    )

        if not (first_time and deliveries):
            return
        # What sales recorded here have already taken, which the old figures
        # do not know about.
        held = Counter()
        for product_id, quantity in Sale.objects.filter(legacy_id=None, product__isnull=False).exclude(
            status="rejected",
        ).values_list("product_id", "quantity"):
            held[product_id] += quantity or 0
        for kind, product in self.product_of.items():
            Product.objects.filter(pk=product.pk).update(
                quantity=received[BURNER_OF[kind]] - sold[kind] - held[product.pk],
            )
        for code, _name, kinds in PARTS:
            used = sum(sold[kind] + held[self.product_of[kind].pk]
                       for kind in kinds if kind in self.product_of)
            RawMaterial.objects.filter(pk=material[code].pk).update(quantity=received[code] - used)
        figures = ", ".join(
            f"{product.title} {Product.objects.get(pk=product.pk).quantity}"
            for product in self.product_of.values()
        )
        self.stock_note = f"In stock, as the old dashboard showed it: {figures}; and the raw materials."

    def people(self) -> None:
        """Who each old account was, by name, for the clients that name them."""
        self.person = {}
        for row in self.rows("accounts_user"):
            name = f"{self.text(row['first_name'])} {self.text(row['last_name'])}".strip()
            self.person[row["id"]] = name or self.text(row["username"])

    def clients(self) -> None:
        upazila_name = {pk: obj.name for pk, obj in self.upazila.items()}
        # The old client had no monitoring date of its own; its sale did.
        due = {}
        for row in self.old_sales:
            when = self.date(row["next_monitoring_date"])
            if row["client_id"] and when:
                due[row["client_id"]] = max(when, due.get(row["client_id"], when))

        self.client = {}
        for row in self.rows("api_client"):
            pdf, pictures = self.files(row)
            values = {name: self.text(row[name]) for name in CLIENT_TEXT}
            values.update({name: self.number(row[name]) for name in CLIENT_NUMBERS})
            values.update({name: self.date(row[name]) for name in CLIENT_DATES})
            values.update({
                "head_office_location": upazila_name.get(row["head_office_location_id"], ""),
                "field_supervisor": self.person.get(row["field_supervisor_id"], ""),
                "field_user": self.person.get(row["field_user_id"], ""),
                "village": self.village_name.get(row["village_id"], ""),
                "union": self.union_name.get(row["union_id"], ""),
                "upazila": upazila_name.get(row["upazila_id"], ""),
                "region": self.region.get(row["region_id"]),
                "home_location_latitude": self.place(row["home_location_latitude"]),
                "home_location_longitude": self.place(row["home_location_longitude"]),
                "date_of_scheduled_monitoring": due.get(row["id"]),
                "is_active": bool(row["is_active"]),
                "status": values["status"] or "created",
                "legacy_pdf": pdf,
                "legacy_images": pictures,
            })
            client = self.keep(Client, row["id"], values)
            self.dated(Client, client, row)
            self.client[row["id"]] = client

    def sales(self) -> None:
        upazila_name = {str(pk): obj.name for pk, obj in self.upazila.items()}
        for row in self.old_sales:
            pdf, pictures = self.files(row)
            values = {name: self.text(row[name]) for name in SALE_TEXT}
            values.update({name: self.date(row[name]) for name in SALE_DATES})
            values.update({
                "client": self.client.get(row["client_id"]),
                "region": self.region.get(row["region_id"]),
                "product": self.product_of.get(self.text(row["type_of_green_ics_offered"])),
                "quantity": 1,
                "sold_on": self.date(row["date_of_installation"]) or self.date(row["installation_date"]),
                "status": self.text(row["status"]) or "pending",
                "head_office_location": upazila_name.get(
                    self.text(row["head_office_location_id"]), self.text(row["head_office_location_id"]),
                ),
                "location_latitude": self.place(row["location_latitude"]),
                "location_longitude": self.place(row["location_longitude"]),
                "legacy_pdf": pdf,
                "legacy_images": pictures,
            })
            self.keep(Sale, row["id"], values)

    @staticmethod
    def year_it_was_recorded(when, recorded):
        """The same day and month, in the latest year not after ``recorded``."""
        for year in (recorded.year, recorded.year - 1):
            try:
                moved = when.replace(year=year)
            except ValueError:           # 29 February
                moved = when.replace(year=year, day=28)
            if moved <= recorded:
                return moved
        return moved

    def surveys(self) -> None:
        self.redated = 0
        for row in self.rows("survey_surveydata"):
            pdf, pictures = self.files(row)
            values = {name: self.text(row[name]) for name in SURVEY_TEXT}
            values.update({name: self.number(row[name]) for name in SURVEY_NUMBERS})
            written = self.text(row["survey_date"])
            when = FromTheApi.as_date(written)
            recorded = self.moment(row["created_at"])
            if when and recorded and when > recorded.date():
                when = self.year_it_was_recorded(when, recorded.date())
                self.redated += 1
            values.update({
                "survey_date": when,
                "latitude": self.place(row["latitude"]),
                "longitude": self.place(row["longitude"]),
                "legacy_pdf": pdf,
                "legacy_images": pictures,
            })
            survey = self.keep(Survey, row["id"], values)
            self.dated(Survey, survey, row)
            if written and (when is None or when != FromTheApi.as_date(written)):
                # Not the date as written, or not a date at all: what was
                # written is kept beside whatever else the survey carries.
                extra = dict(survey.extra or {})
                extra["survey_date"] = written
                Survey.objects.filter(pk=survey.pk).update(extra=extra)

        batches = self.old.execute("SELECT COUNT(*) FROM survey_survey").fetchone()[0]
        if batches:
            self.left_out.append(
                f"Survey batches ({batches}): no survey record points at one, and they "
                "hold only a project code, a surveyor and dates."
            )

    def staff(self) -> None:
        User = get_user_model()
        roles = {role.name: role for role in Role.objects.select_related("group")}
        counts = Counter()
        for row in self.rows("accounts_user"):
            username = self.text(row["username"])
            if User.objects.filter(username__iexact=username).exists():
                counts["already here, left as they are"] += 1
                continue
            user = User(
                username=username,
                first_name=self.text(row["first_name"]),
                last_name=self.text(row["last_name"]),
                email=self.text(row["email"]),
                is_staff=True,
                is_active=False,
                date_joined=self.moment(row["created_at"]) or timezone.now(),
            )
            user.set_unusable_password()
            user.save()
            role = roles.get(ROLE_OF.get(row["role"], ""))
            if role is not None:
                user.groups.add(role.group)
            phone = self.text(row.get("phone"))
            if phone:
                StaffProfile.objects.create(user=user, phone=phone)
            counts["new, switched off"] += 1
        if counts:
            self.tally["staff accounts"] = counts
            self.left_out.append(
                "Staff regions: a staff account here is not tied to a region."
            )

    # --- the files ---

    # Each old table, the records it became, and where its photographs go.
    WITH_FILES = (
        ("api_client", Client, ClientImage, "client"),
        ("api_saleinstallation", Sale, SaleImage, "sale"),
        ("survey_surveydata", Survey, SurveyImage, "survey"),
    )

    def copy_files(self, media: OldFiles, dry_run: bool) -> None:
        """
        Copy each record's signed form and photographs from the old server's
        media into this one's private storage.
        """
        counts = Counter()
        missing: list[str] = []

        if dry_run:
            # The records were not kept, so there is nothing to copy onto:
            # say what the media holds of what the old database names.
            for table, *_rest in self.WITH_FILES:
                for row in self.rows(table):
                    for column in ("pdf_file", "image1", "image2", "image3"):
                        name = self.text(row.get(column))
                        if not name:
                            continue
                        if name in media:
                            counts["signed forms" if column == "pdf_file" else "photographs"] += 1
                        else:
                            missing.append(name)
            for row in self.rows("api_productimage"):
                name = self.text(row.get("image"))
                if name in media:
                    counts["product photographs"] += 1
                elif name:
                    missing.append(name)
            for row in self.rows("accounts_user"):
                name = self.text(row.get("profile_picture"))
                if name in media:
                    counts["staff photographs"] += 1
                elif name:
                    missing.append(name)
            self.files_report(counts, missing, dry_run)
            return

        def take(name: str):
            if name not in media:
                missing.append(name)
                return None
            return media.read(name)

        next_report = 500
        for table, model, photo_model, link in self.WITH_FILES:
            here = dict(model.objects.filter(legacy_id__isnull=False).values_list("legacy_id", "pk"))
            # Photograph 1, 2 and 3 each on their own: the media can come in
            # parts, and one record's pictures can be in two of them.
            has_photo = set(photo_model.objects.values_list(f"{link}_id", "sort_order"))
            for row in self.rows(table):
                pk = here.get(row["id"])
                if pk is None:
                    continue
                obj = model.objects.get(pk=pk)
                form = self.text(row.get("pdf_file"))
                if form and not obj.pdf_file:
                    data = take(form)
                    if data is not None:
                        counts["signed forms"] += 1
                        field = model._meta.get_field("pdf_file")
                        stored = field.storage.save(
                            field.generate_filename(obj, Path(form).name), ContentFile(data),
                        )
                        # Not obj.save(): that would stamp it changed today
                        # and, for a sale, wake the stock signals.
                        model.objects.filter(pk=pk).update(pdf_file=stored)
                for number, column in enumerate(("image1", "image2", "image3"), start=1):
                    picture = self.text(row.get(column))
                    if not picture or (pk, number) in has_photo:
                        continue
                    data = take(picture)
                    if data is None:
                        continue
                    counts["photographs"] += 1
                    photo = photo_model(**{link: obj}, sort_order=number)
                    photo.image.save(Path(picture).name, ContentFile(data), save=False)
                    photo.save()
                copied = counts["signed forms"] + counts["photographs"]
                if copied >= next_report:
                    self.stdout.write(f"  … {copied} files so far")
                    next_report += 500

        User = get_user_model()
        for row in self.rows("accounts_user"):
            picture = self.text(row.get("profile_picture"))
            user = User.objects.filter(username__iexact=self.text(row["username"])).first()
            if not picture or user is None:
                continue
            profile = StaffProfile.of(user)
            if profile.photo:
                continue
            data = take(picture)
            if data is None:
                continue
            counts["staff photographs"] += 1
            profile.photo.save(Path(picture).name, ContentFile(data))

        products = dict(Product.objects.filter(legacy_id__isnull=False).values_list("legacy_id", "pk"))
        pictured = set(ProductImage.objects.values_list("product_id", flat=True))
        for row in self.rows("api_productimage"):
            pk = products.get(row["product_id"])
            picture = self.text(row.get("image"))
            if pk is None or pk in pictured or not picture:
                continue
            data = take(picture)
            if data is None:
                continue
            counts["product photographs"] += 1
            product = Product.objects.get(pk=pk)
            photo = ProductImage(product=product, alt=product.title, sort_order=row["id"])
            photo.image.save(Path(picture).name, ContentFile(data), save=False)
            photo.save()
            if product.legacy_images:
                product.legacy_images = []
                product.save(update_fields=["legacy_images"])
        self.files_report(counts, missing, dry_run)

    def files_report(self, counts: Counter, missing: list[str], dry_run: bool) -> None:
        self.stdout.write("")
        verb = "Would copy" if dry_run else "Copied"
        parts = ", ".join(f"{count} {what}" for what, count in counts.items()) or "nothing new"
        self.stdout.write(self.style.SUCCESS(f"{verb} from the old server's media: {parts}."))
        if missing:
            self.stdout.write(self.style.WARNING(
                f"{len(missing)} file(s) the old database names are not in the media given "
                "(expected when it is given a part at a time), "
                f"for example: {', '.join(missing[:5])}."
            ))

    # --- saying what happened ---

    def report(self, dry_run: bool) -> None:
        for name, counts in self.tally.items():
            parts = ", ".join(f"{count} {what}" for what, count in counts.items())
            self.stdout.write(f"{name.capitalize():18} {parts}")

        unsold = sum(1 for row in self.old_sales if not row["client_id"])
        if self.stock_note:
            self.stdout.write("")
            self.stdout.write(self.stock_note)
        if self.redated:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING(
                f"{self.redated} survey(s) were dated after they were recorded, with the "
                "year typed counting up. Each now has the year it was recorded in; the "
                "date as written is kept under “Anything else the questionnaire asked”."
            ))

        self.stdout.write("")
        self.stdout.write(self.style.WARNING("Not brought across as rows of their own:"))
        for line in self.left_out:
            self.stdout.write(f"  {line}")
        if self.with_files and not self.copying:
            self.stdout.write(
                f"  Signed forms and photographs: {self.with_files} records keep their addresses on "
                "the old server. The files are in the backup's media zips: run again with "
                "--media to copy them in."
            )
        if unsold:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING(
                f"{unsold} sale(s) had no client in the old system, and have none here."
            ))

        FromTheApi(stdout=self.stdout, stderr=self.stderr).doubtful()
        if dry_run:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("Dry run: nothing was written."))
