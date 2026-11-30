"""
Load the old panel's records into this one.

The programme's clients, stoves, sales and surveys live behind the Next.js
admin's API, served by the Django app on the droplet. This command takes what
those endpoints answer -- saved as files -- and loads it here.

There are two ways to use it. The short one signs in and fetches everything
itself -- the password is typed at the prompt, never passed as an argument,
because an argument is in the shell's history and in the process list:

    python manage.py import_operations old/ \\
        --api https://ics.greensparksolutions.com --username NAME --dry-run
    python manage.py import_operations old/ \\
        --api https://ics.greensparksolutions.com --username NAME

The long one is for when the server can only be reached from somewhere else:
save each endpoint by hand and point the command at the folder.

    curl -H "Authorization: Bearer $TOKEN" https://HOST/api/divisions/  > old/divisions.json
    curl -H "Authorization: Bearer $TOKEN" https://HOST/api/districts/  > old/districts.json
    curl -H "Authorization: Bearer $TOKEN" https://HOST/api/upazilas/   > old/upazilas.json
    curl -H "Authorization: Bearer $TOKEN" https://HOST/api/regions/    > old/regions.json
    curl -H "Authorization: Bearer $TOKEN" https://HOST/api/clients/    > old/clients.json
    curl -H "Authorization: Bearer $TOKEN" https://HOST/api/products/   > old/products.json
    curl -H "Authorization: Bearer $TOKEN" https://HOST/api/sales/      > old/sales.json
    curl -H "Authorization: Bearer $TOKEN" https://HOST/survey/survey-data/ > old/surveys.json

    python manage.py import_operations old/ --dry-run
    python manage.py import_operations old/

Three things it is careful about:

* **It can be run twice.** Every record is matched on the id it had in the old
  system, so a second run updates rather than duplicates.
* **It never drops a field quietly.** Anything in the data with no column here
  is reported, with a count and the field's name. For a survey they are also
  kept, in ``extra`` -- that questionnaire asks more than its own list shows,
  and the answers are the point of it.
* **It does not fetch files.** Photographs and signed forms are URLs on the
  old server; they are reported and their addresses kept, because copying
  files between servers is a separate job with its own permissions.
"""

from __future__ import annotations

import getpass
import json
import os
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction
from django.utils.dateparse import parse_date

from apps.operations.models import (
    Client, Division, District, Product, Region, Sale, Survey, Upazila,
)

# Which models keep what they do not recognise, rather than letting it go.
KEPT_IN_EXTRA = {"Client": Client, "Survey": Survey}

# file name -> (model, {field in the data: field here}, {field: the model it points at})
PLAN = [
    ("divisions.json", Division, {"name": "name"}, {}),
    ("districts.json", District, {"name": "name"}, {"division": Division}),
    ("upazilas.json", Upazila, {"name": "name"},
     {"district": District, "division": Division}),
    ("regions.json", Region, {"name": "name", "latitude": "latitude",
                              "longitude": "longitude"},
     {"division": Division, "district": District, "upazila": Upazila}),
    ("clients.json", Client, "same", {"region": Region}),
    ("products.json", Product, {"title": "title", "quantity": "quantity",
                                "description": "description"}, {}),
    ("sales.json", Sale, {"quantity": "quantity", "price": "price",
                          "sold_on": "sold_on", "status": "status"},
     {"client": Client, "product": Product, "region": Region}),
    ("surveys.json", Survey, "same", {"region": Region, "client": Client}),
]

# file name -> the path that answers it on the old server.
ENDPOINTS = {
    "divisions.json": "/api/divisions/",
    "districts.json": "/api/districts/",
    "upazilas.json": "/api/upazilas/",
    "regions.json": "/api/regions/",
    "clients.json": "/api/clients/",
    "products.json": "/api/products/",
    "sales.json": "/api/sales/",
    "surveys.json": "/survey/survey-data/",
}
LOGIN_PATH = "/auth/login/"
TIMEOUT = 60

# Keys that are bookkeeping in the old system and mean nothing here.
IGNORED = {"id", "created_at", "updated_at", "created", "modified", "url"}
# Keys whose value is a file on the old server. The file stays there; the
# address comes across, so that whoever copies them later knows where from.
FILE_KEYS = {"pdf_file", "images", "image", "image1", "image2", "image3",
             "image4", "image5", "photo", "photos", "profile_picture"}
DOCUMENT_KEYS = {"pdf_file"}

# The old panel writes dates four ways: ISO from the API, and whatever the
# field teams typed on a tablet -- 19.08.2024, 15.08.24, 19/08/2024. All
# 1383 surveys use one of the last three, so a parser that only reads ISO
# empties the column.
# Day first, because that is how the field teams wrote them; month first
# only as a fallback, which catches the one row typed as 6/26/24 without
# turning 6/7/24 into the wrong day.
DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y", "%d/%m/%Y", "%d/%m/%y",
                "%d-%m-%Y", "%d %b %Y", "%d %B %Y", "%m/%d/%Y", "%m/%d/%y")

# Bangladesh, generously. A point outside this is a typo, not a location.
BOUNDS = {"lat": (20.0, 27.0), "lon": (88.0, 93.0)}


class Command(BaseCommand):
    help = "Load the old panel's clients, products, sales and surveys from its own JSON."

    def add_arguments(self, parser):
        parser.add_argument(
            "directory",
            help="Where the JSON files are — or, with --api, where to save them.",
        )
        parser.add_argument(
            "--api", metavar="URL",
            help="Fetch from the old panel instead of reading files, e.g. "
                 "--api https://ics.greensparksolutions.com. What comes back is "
                 "saved into the directory as well as imported.",
        )
        parser.add_argument(
            "--username", help="The account to sign in with, for --api.",
        )
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Read everything and report, without writing a row.",
        )

    def handle(self, *args, **options):
        folder = Path(options["directory"])
        if options["api"]:
            folder.mkdir(parents=True, exist_ok=True)
        if not folder.is_dir():
            raise CommandError(f"{folder} is not a directory.")
        self.seal(folder)

        self.dry_run = options["dry_run"]
        if options["api"]:
            self.fetch(options["api"], options["username"], folder)
        self.unknown: dict[str, set[str]] = defaultdict(set)
        self.files: dict[str, int] = defaultdict(int)
        self.refused: dict[str, list[str]] = defaultdict(list)
        found_any = False

        with transaction.atomic():
            for name, model, mapping, links in PLAN:
                path = folder / name
                if not path.is_file():
                    self.stdout.write(f"{name:16} not here, skipped")
                    continue
                found_any = True
                rows = self.read(path)
                created, updated = self.load(model, rows, mapping, links)
                self.stdout.write(
                    f"{name:16} {len(rows):5} read, {created} new, {updated} updated"
                )
            if self.dry_run:
                transaction.set_rollback(True)

        if not found_any:
            raise CommandError(
                "No files to import. The command's own help says what to fetch "
                "and what to call each file."
            )

        self.report()

    @staticmethod
    def seal(folder: Path) -> None:
        """
        Make the folder ignore itself.

        What lands in it is names, phone numbers, national IDs and the
        locations of people's homes. The folder is wherever somebody typed,
        which may well be inside this repository, and one `git add -A` later
        it would be on a public remote for good. A .gitignore holding `*`
        costs nothing and closes that off wherever the folder is.
        """
        marker = folder / ".gitignore"
        if marker.exists():
            return
        try:
            marker.write_text(
                "# Written by manage.py import_operations.\n"
                "# What is in here is personal data from the old panel: names,\n"
                "# phone numbers, national IDs. It is never committed.\n"
                "*\n",
                encoding="utf-8",
            )
        except OSError:
            pass          # a read-only folder is not a reason to refuse

    # --- fetching ---

    def fetch(self, base: str, username: str, folder: Path) -> None:
        """
        Sign in to the old panel and save what each endpoint answers.

        The password is never an argument: it would be in the shell's history
        and in the process list. It is typed at the prompt, or put in
        OLD_PANEL_PASSWORD for a run nobody is watching.
        """
        base = base.rstrip("/")
        if not username:
            raise CommandError("--api needs --username as well.")
        password = os.environ.get("OLD_PANEL_PASSWORD") or getpass.getpass(
            f"Password for {username} on {base}: "
        )
        if not password:
            raise CommandError("No password given.")

        token = self.sign_in(base, username, password)
        for name, path in ENDPOINTS.items():
            try:
                rows = self.get_all(f"{base}{path}", token)
            except CommandError as exc:
                self.stdout.write(self.style.WARNING(f"{name:16} {exc}"))
                continue
            (folder / name).write_text(json.dumps(rows, indent=1), encoding="utf-8")
            self.stdout.write(f"{name:16} {len(rows):5} fetched")

        self.stdout.write("")
        self.stdout.write(self.style.WARNING(
            f"{folder} now holds names, phone numbers and national IDs. Keep it "
            "off version control and delete it when the import is done."
        ))
        self.stdout.write("")

    def sign_in(self, base: str, username: str, password: str) -> str:
        answer = self.post(f"{base}{LOGIN_PATH}",
                           {"username": username, "password": password})
        for key in ("access", "token", "accessToken", "access_token"):
            if isinstance(answer.get(key), str):
                return answer[key]
        data = answer.get("data") or {}
        for key in ("access", "token", "accessToken", "access_token"):
            if isinstance(data.get(key), str):
                return data[key]
        raise CommandError(
            "Signed in, but the answer carried no token. It was: "
            + ", ".join(sorted(answer)[:8])
        )

    def get_all(self, url: str, token: str) -> list[dict]:
        """Every page of one endpoint, following DRF's own "next"."""
        rows: list[dict] = []
        seen = 0
        while url and seen < 500:          # a cap, not an expectation
            answer = self.request(url, token=token)
            if isinstance(answer, list):
                rows += [row for row in answer if isinstance(row, dict)]
                break
            rows += [row for row in answer.get("results", []) if isinstance(row, dict)]
            url = answer.get("next")
            seen += 1
        return rows

    def post(self, url: str, payload: dict):
        return self.request(url, data=json.dumps(payload).encode())

    def request(self, url: str, token: str = "", data: bytes | None = None):
        headers = {"Accept": "application/json", "User-Agent": "gssl-import/1.0"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
                return json.loads(answer.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = {401: "the sign-in was refused", 403: "that account may not read this",
                      404: "there is nothing at that address"}.get(
                          exc.code, f"HTTP {exc.code}")
            raise CommandError(f"{url}: {detail}.") from exc
        except urllib.error.URLError as exc:
            raise CommandError(f"{url}: could not be reached ({exc.reason}).") from exc
        except json.JSONDecodeError as exc:
            raise CommandError(f"{url}: did not answer with JSON.") from exc

    # --- reading ---

    def read(self, path: Path) -> list[dict]:
        data = json.loads(path.read_text(encoding="utf-8"))
        # DRF answers either a list or {"count", "next", "results"}.
        if isinstance(data, dict):
            data = data.get("results", [])
        if not isinstance(data, list):
            raise CommandError(f"{path.name} is not a list of records.")
        return [row for row in data if isinstance(row, dict)]

    # --- writing ---

    def load(self, model, rows, mapping, links) -> tuple[int, int]:
        fields = {f.name: f for f in model._meta.get_fields() if hasattr(f, "attname")}
        if mapping == "same":
            mapping = {name: name for name in fields}
        created = updated = 0

        has_extra = "extra" in fields
        has_legacy_files = "legacy_pdf" in fields

        for row in rows:
            legacy_id = row.get("id")
            values = {}
            documents, pictures = "", []
            for key, value in row.items():
                if key in IGNORED:
                    continue
                if key in FILE_KEYS:
                    if value:
                        self.files[model.__name__] += 1
                        if key in DOCUMENT_KEYS:
                            documents = self.as_text(value)[:300]
                        elif isinstance(value, list):
                            pictures += [self.as_text(item) for item in value]
                        else:
                            pictures.append(self.as_text(value))
                    continue
                if key in links:
                    values[f"{key}_id"] = self.linked(links[key], value)
                    continue
                target = mapping.get(key)
                if target is None or target not in fields:
                    self.unknown[model.__name__].add(key)
                    continue
                cleaned = self.clean(fields[target], value)
                if cleaned is None and not fields[target].null:
                    # Two products come across with no quantity at all. The
                    # column does not take a null and the field has a
                    # default, so let the default stand rather than refuse
                    # the row.
                    continue
                values[target] = cleaned

            # Anything with no column of its own is kept rather than lost.
            if has_extra:
                keep = {
                    key: value for key, value in row.items()
                    if key not in IGNORED and key not in FILE_KEYS
                    and key not in links and mapping.get(key) not in fields
                }
                if keep:
                    values["extra"] = keep
            if has_legacy_files:
                if documents:
                    values["legacy_pdf"] = documents
                if pictures:
                    values["legacy_images"] = [p for p in pictures if p]

            try:
                with transaction.atomic():
                    obj, was_created = model.objects.update_or_create(
                        legacy_id=legacy_id, defaults=values,
                    )
            except Exception as exc:  # noqa: BLE001 - one row must not stop 1383
                self.refused[model.__name__].append(f"{legacy_id}: {exc}"[:160])
                continue
            created += was_created
            updated += not was_created
        return created, updated

    def linked(self, model, value):
        """The local id of a row the old system referred to by its own id."""
        if value in (None, ""):
            return None
        if isinstance(value, dict):          # some endpoints nest the object
            value = value.get("id")
        row = model.objects.filter(legacy_id=value).values_list("pk", flat=True).first()
        if row is None:
            self.unknown[model.__name__].add(f"missing {model.__name__} {value}")
        return row

    @staticmethod
    def as_date(value):
        """A date, however the old system wrote it, or None."""
        text = str(value).strip()
        if not text:
            return None
        parsed = parse_date(text[:10])
        if parsed:
            return parsed
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(text[:len(text)], fmt).date()
            except ValueError:
                continue
        return None

    @staticmethod
    def as_text(value) -> str:
        """
        The words out of whatever the API answered with.

        Half the columns on a client come back as a whole object -- the
        upazila, the union, the village, the field officer -- and `str(dict)`
        in a name column is not a name.
        """
        if isinstance(value, dict):
            # A person first: a field officer's object carries both a login
            # and a name, and "fo1" in a column headed Field officer helps
            # nobody. Then whatever a place calls itself.
            person = f"{value.get('first_name', '')} {value.get('last_name', '')}".strip()
            if person:
                return person
            for key in ("name", "title", "username", "label"):
                if value.get(key):
                    return str(value[key])
            return str(value.get("id", ""))
        if isinstance(value, (list, tuple)):
            return ", ".join(Command.as_text(item) for item in value)
        return str(value)

    def clean(self, field, value):
        """Turn what JSON gives into what the column takes."""
        if value in (None, ""):
            return None if field.null else ("" if isinstance(field, (
                models.CharField, models.TextField)) else None)
        if isinstance(field, models.DateField) and not isinstance(
            field, models.DateTimeField
        ):
            return self.as_date(value)
        if isinstance(field, models.BooleanField):
            return str(value).strip().lower() in {"1", "true", "yes", "y", "t"}
        if isinstance(field, models.JSONField):
            return value
        if isinstance(field, models.DecimalField):
            try:
                return Decimal(str(value))
            except (InvalidOperation, ValueError):
                return None
        if isinstance(field, (models.IntegerField, models.PositiveIntegerField)):
            try:
                return int(value)
            except (TypeError, ValueError):
                return None
        return self.as_text(value)

    # --- saying what happened ---

    def report(self):
        if self.refused:
            self.stdout.write("")
            self.stdout.write(self.style.ERROR(
                "These rows would not go in. Everything else did; each line is "
                "the id it had in the old system and what the database said:"
            ))
            for name, rows in sorted(self.refused.items()):
                self.stdout.write(f"  {name}: {len(rows)} refused")
                for line in rows[:10]:
                    self.stdout.write(f"    {line}")

        if self.files:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING(
                "Files were not fetched. Photographs and signed forms are still on "
                "the old server; copying them is a separate job:"
            ))
            for name, count in sorted(self.files.items()):
                self.stdout.write(f"  {name}: {count} record(s) carry one")

        if self.unknown:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING(
                "These were in the data and have no column of their own. "
                "Nothing was guessed at:"
            ))
            for name, keys in sorted(self.unknown.items()):
                model = KEPT_IN_EXTRA.get(name)
                where = "kept in “extra”" if model else "not stored"
                self.stdout.write(f"  {name}: {', '.join(sorted(keys))} — {where}")

        self.doubtful()

        if self.dry_run:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("Dry run: nothing was written."))

    def doubtful(self) -> None:
        """
        What came across that cannot be right.

        Not corrected -- it is Green Spark's data and theirs to fix -- but
        said out loud, because a survey dated 2035 is invisible until
        somebody sorts by date and wonders.
        """
        from django.utils import timezone

        lines: list[str] = []
        today = timezone.localdate()

        future = Survey.objects.filter(survey_date__gt=today).count()
        if future:
            lines.append(f"{future} survey(s) dated in the future")
        undated = Survey.objects.filter(survey_date=None).count()
        if undated:
            lines.append(f"{undated} survey(s) with no readable date")
        off_map = Survey.objects.exclude(longitude=None).exclude(
            longitude__range=BOUNDS["lon"],
        ).count() + Survey.objects.exclude(latitude=None).exclude(
            latitude__range=BOUNDS["lat"],
        ).count()
        if off_map:
            lines.append(f"{off_map} survey(s) with a location outside Bangladesh")
        negative = Client.objects.filter(no_of_children__lt=0).count()
        if negative:
            lines.append(f"{negative} client(s) with a negative number of children")

        if not lines:
            return
        self.stdout.write("")
        self.stdout.write(self.style.WARNING(
            "Worth a look. These came across exactly as the old system holds "
            "them, and they cannot be right:"
        ))
        for line in lines:
            self.stdout.write(f"  {line}")
