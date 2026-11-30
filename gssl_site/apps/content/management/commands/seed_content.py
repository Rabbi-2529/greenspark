"""
Get a fresh install to the state the console expects, and say what is in it.

Almost nothing to do, and that is the design: every word on this website ships
in a migration, so ``manage.py migrate`` on an empty file produces the whole
site. What this adds is the two things a migration cannot be relied on for,
and the inventory nobody otherwise has.

**The things it fixes.** A database restored from an older dump, or one whose
migrations were squashed at some point, can be missing the three role groups
or a row for a page added to ``apps/website/pages.py`` later. Both are
invariants the console depends on: with no groups, nobody below superuser can
be given a role; with no Page row, a page has no title, no search description
and no way to be taken offline. Both are repaired here, idempotently.

**What it will not do.** There is no demo content, and that is deliberate
rather than unfinished. Everything in this project's migrations is Green
Spark's own wording, read off the site they had; the design build's invented
posts, events and albums were deliberately not seeded, and a ``--demo`` flag
would put them back under another name. A page of plausible-looking text one
tick away from being published is the thing this project has been careful
about from the first phase.

Run it after migrate on a new machine:

    python manage.py seed_content
    python manage.py seed_content --check          # changes nothing, exits 1 if short
    python manage.py seed_content --admin rabbi    # a first console account
"""

from __future__ import annotations

from getpass import getpass

from django.apps import apps as installed
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.console import roles
from apps.content.models import Page
from apps.website.pages import PAGES, TEMPLATE_PAGES

# Counted in the inventory, in the order somebody reads a site in.
INVENTORY = (
    ("The site map", ("content.Page", "content.Section")),
    ("Home", ("content.HomePage", "content.CarouselSlide", "content.Counter")),
    ("About us", ("content.AboutPage", "content.TeamGroup", "content.TeamLeader")),
    ("Programmes", ("content.Programme", "content.Project")),
    ("Events", ("content.Event",)),
    ("Gallery", ("content.Album", "content.AlbumImage")),
    ("News", ("content.PostCategory", "content.Post")),
    ("FAQ", ("content.FaqGroup", "content.FaqItem")),
    ("Privacy", ("content.PolicySection",)),
    ("The inbox", ("website.Enquiry", "website.Feedback")),
    ("The programme's records", (
        "operations.Client", "operations.Survey",
        "operations.Product", "operations.Sale",
    )),
)


class Command(BaseCommand):
    help = (
        "Repair what a fresh or restored database may be missing -- the role "
        "groups and a row per page -- and print what the content tables hold."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--check", action="store_true",
            help="Report only. Writes nothing, and exits 1 if anything is missing.",
        )
        parser.add_argument(
            "--admin", metavar="USERNAME",
            help="Create this console administrator, or promote them if they "
                 "already exist. The password is typed at a prompt: an "
                 "argument would be in the shell's history and in ps.",
        )

    def handle(self, *args, **options):
        check = options["check"]
        missing = 0

        missing += self.groups(check)
        missing += self.pages(check)
        self.inventory()

        if options["admin"]:
            if check:
                raise CommandError("--admin writes; it cannot be used with --check.")
            self.administrator(options["admin"])

        if check and missing:
            raise CommandError(
                f"{missing} thing(s) a migrated database should have are not "
                f"there. Run this again without --check to put them in."
            )
        if not check:
            self.stdout.write(self.style.SUCCESS("Ready."))

    # --- the two things that can be missing ---------------------------------

    def groups(self, check: bool) -> int:
        """Editors, Publishers, Administrators. The console reads these by name."""
        short = sorted(
            name for name in roles.GROUP_RANKS
            if not Group.objects.filter(name=name).exists()
        )
        if not short:
            self.stdout.write("Roles:       all three groups are there")
            return 0
        if check:
            self.stdout.write(self.style.WARNING(
                f"Roles:       missing {', '.join(short)}"
            ))
            return len(short)
        for name in short:
            Group.objects.create(name=name)
        self.stdout.write(self.style.SUCCESS(
            f"Roles:       created {', '.join(short)}"
        ))
        return 0

    def pages(self, check: bool) -> int:
        """
        One Page row per row of the site map.

        pages.py is the site map -- the routes and the templates -- and the
        Page table is what the console edits about each one: its title, its
        search description, whether it is offline. A route with no row has no
        title and cannot be taken down from the console, so the row is made,
        with the status the site map already states.
        """
        have = set(Page.objects.values_list("name", flat=True))
        short = [page for page in PAGES if page.name not in have]
        expected = {page.name for page in PAGES} | set(TEMPLATE_PAGES)
        extra = sorted(have - expected)
        families = sorted(set(TEMPLATE_PAGES) - have)

        if extra:
            # Not an error: a row for a route that has gone is harmless, and
            # removing it would throw away whatever was written about it.
            self.stdout.write(self.style.WARNING(
                f"Pages:       {len(extra)} row(s) with no route any more: "
                f"{', '.join(extra)}"
            ))
        if families:
            # These cannot be made here: their status is a decision about
            # whether a whole section of the site is open, and it ships in a
            # migration rather than being guessed from a route.
            self.stdout.write(self.style.WARNING(
                f"Pages:       no row for {', '.join(families)} -- the pages "
                f"there is one template and many addresses of. Those sections "
                f"cannot be taken down or given a title until there is one."
            ))
        if not short:
            self.stdout.write(
                f"Pages:       {len(have)} rows: {len(PAGES)} of the site's "
                f"own pages and {len(TEMPLATE_PAGES)} standing for a slug route"
            )
            return len(families)
        if check:
            self.stdout.write(self.style.WARNING(
                f"Pages:       missing {', '.join(p.name for p in short)}"
            ))
            return len(short)

        order = (Page.objects.order_by("-sort_order")
                 .values_list("sort_order", flat=True).first() or 0)
        with transaction.atomic():
            for offset, page in enumerate(short, start=1):
                Page.objects.create(
                    name=page.name,
                    label=page.name.replace("_", " ").capitalize(),
                    title=page.name.replace("_", " ").capitalize(),
                    status=page.status,
                    sort_order=order + offset,
                )
        self.stdout.write(self.style.SUCCESS(
            f"Pages:       created {len(short)} row(s): "
            f"{', '.join(p.name for p in short)}. Give each one a title and a "
            f"search description in the console."
        ))
        return 0

    # --- what is in there ----------------------------------------------------

    def inventory(self):
        self.stdout.write("")
        for heading, labels in INVENTORY:
            counts = []
            for label in labels:
                app, name = label.split(".")
                model = installed.get_model(app, name)
                total = model.objects.count()
                meta = model._meta
                noun = meta.verbose_name if total == 1 else meta.verbose_name_plural
                counts.append(f"{total} {noun}")
            self.stdout.write(f"  {heading+':':<26}{', '.join(counts)}")
        self.stdout.write("")

    # --- the first account ---------------------------------------------------

    def administrator(self, username: str):
        User = get_user_model()
        user = User.objects.filter(username=username).first()
        made = user is None
        if made:
            user = User(username=username)

        password = getpass(f"Password for {username}: ")
        if password != getpass("Again: "):
            raise CommandError("The two passwords are not the same. Nothing was changed.")
        try:
            validate_password(password, user)
        except ValidationError as refused:
            raise CommandError("; ".join(refused.messages)) from refused

        user.set_password(password)
        user.is_staff = True
        user.is_active = True
        user.save()
        group, _ = Group.objects.get_or_create(name=roles.ADMINISTRATOR_GROUP)
        user.groups.add(group)
        self.stdout.write(self.style.SUCCESS(
            f"{'Created' if made else 'Updated'} {username}: console "
            f"administrator. Sign in at the console address."
        ))
