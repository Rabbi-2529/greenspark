"""
The console's front page.

What someone signing in needs, in the order Green Spark asked for it: who
they are signed in as, the work waiting for them, the programmes and the
website as they stand, a way into the screens they open every day -- office
work and website control side by side, as the menu has them -- and what
changed in the last thirty days, each change with a way to the record.

It used to be a grid of every module in the registry -- thirty-six tiles of
equal weight, which is a list and not a dashboard. The menu lists them all
now, so this page can say something instead.

Every figure respects the rank of the module it comes from: a website editor
has no business seeing how many households are registered, so they do not see
the number either.
"""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone
from django.views.generic import TemplateView

from .. import roles
from ..maps import layer, map_modules, map_url
from ..mixins import ConsoleAccessMixin
from ..models import AuditEntry
from ..registry import registry

# The screens worth a shortcut, in the menu's two halves. Anything not here
# is one click away in the menu; a dashboard that links to everything points
# at nothing.
SHORTCUTS = (
    (registry.OFFICE_WORK, ("clients", "surveys", "sales", "products", "regions")),
    (registry.WEBSITE_CONTROL, ("pages", "projects", "events", "albums", "enquiries")),
)

# The programmes the office runs, and the records that are theirs. Only the
# cookstoves for now: every client, survey, sale and stove in the operations
# app belongs to it. A second programme is a second entry here, once its
# records can be told apart.
PROGRAMMES = (
    {
        "name": "ICS Clean Cooking Stove",
        "blurb": "Improved cookstoves for households in Bangladesh: registered, "
                 "installed, surveyed and monitored.",
        "icon": "box",
    },
)

# How far ahead a monitoring visit counts as "due".
DUE_WITHIN_DAYS = 30

# How far back "Recent changes" looks, and the most it lists.
RECENT_DAYS = 30
RECENT_LIMIT = 20

# What counts as a change. Signing in and out, exports and downloads are in
# the activity log, but they changed nothing.
CHANGES = (
    AuditEntry.CREATE, AuditEntry.UPDATE, AuditEntry.DELETE,
    AuditEntry.PUBLISH, AuditEntry.UNPUBLISH, AuditEntry.REORDER,
)


# What a validator is shown, in the order they would check it.
VALIDATOR_RECORDS = (
    ("clients", "Who received a stove: the household, where they live, and when it "
                "was installed and is next monitored."),
    ("surveys", "The baseline survey of each household, with the signed form and "
                "photographs where there are any."),
    ("sales", "Each stove going to a household."),
    ("products", "The stoves distributed, and how many are in stock."),
    ("regions", "Where the programme works: divisions, districts, upazilas and regions."),
)


class DashboardView(ConsoleAccessMixin, TemplateView):
    """
    The front page. An account whose role opens on the validator panel --
    a carbon-credit validator or verifier -- gets that instead: the
    programme's records and documents, read-only, and nothing about the
    office's own work or the website.
    """

    template_name = "console/dashboard.html"
    validator_template = "console/validator.html"

    def get_template_names(self):
        if roles.is_validator(self.request.user):
            return [self.validator_template]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["today"] = timezone.localdate()
        context["display_name"] = self.request.user.get_full_name() or self.request.user.get_username()
        if roles.is_validator(self.request.user):
            context["programmes"] = self.programmes()
            context["records"] = self.validator_records()
            context["documents"] = self.documents()
            return context
        context["attention"] = self.attention()
        context["pending_total"] = sum(item["count"] for item in context["attention"])
        context["programmes"] = self.programmes()
        if context["programmes"]:
            maps = map_modules(self.request.user)
            context["map_layers"] = [layer(module) for module in maps]
            context["map_links"] = [
                {"label": module.extra["map"]["label"], "url": map_url(module)}
                for module in maps
            ]
        context["website"] = self.website()
        context["shortcuts"] = self.shortcuts()
        context["needs_import"] = self.needs_import()
        context["recent"] = self.recent()
        context["recent_days"] = RECENT_DAYS
        activity = self.allowed("activity")
        context["activity_url"] = activity.url() if activity else ""
        return context

    # --- helpers ---

    def allowed(self, slug: str):
        """The module, if this account may look at it."""
        module = registry.get(slug)
        if module is None or not module.may_view(self.request.user):
            return None
        return module

    @staticmethod
    def figure(label, value, url="", note="") -> dict:
        return {"label": label, "value": value, "url": url, "note": note}

    # --- the three bands ---

    def attention(self) -> list[dict]:
        """Only things somebody has to do something about."""
        out: list[dict] = []

        enquiries = self.allowed("enquiries")
        if enquiries:
            count = enquiries.model._default_manager.filter(handled=False).count()
            out.append({
                "label": "Enquiries to answer", "count": count,
                "url": enquiries.url() + "?handled=0",
                "calm": "Nothing waiting", "icon": "inbox",
            })

        feedback = self.allowed("feedback")
        if feedback:
            count = feedback.model._default_manager.filter(handled=False).count()
            out.append({
                "label": "Feedback to answer", "count": count,
                "url": feedback.url() + "?handled=0",
                "calm": "Nothing waiting", "icon": "inbox",
            })

        clients = self.allowed("clients")
        if clients and clients.model._default_manager.exists():
            soon = timezone.localdate() + timedelta(days=DUE_WITHIN_DAYS)
            count = clients.model._default_manager.filter(
                date_of_scheduled_monitoring__lte=soon,
            ).exclude(date_of_scheduled_monitoring=None).count()
            out.append({
                "label": f"Monitoring visits due in {DUE_WITHIN_DAYS} days",
                "count": count, "url": clients.url(),
                "calm": "None due", "icon": "calendar",
            })
        return out

    def programme(self) -> list[dict]:
        """Where the work stands, for whoever may see the records."""
        clients = self.allowed("clients")
        surveys = self.allowed("surveys")
        sales = self.allowed("sales")
        products = self.allowed("products")
        out: list[dict] = []

        if clients:
            households = clients.model._default_manager
            out.append(self.figure(
                "Households registered", households.count(), clients.url(),
            ))
            out.append(self.figure(
                "Stoves installed",
                households.exclude(date_of_installation=None).count(),
                clients.url(),
            ))
        if surveys:
            out.append(self.figure(
                "Surveys", surveys.model._default_manager.count(), surveys.url(),
            ))
        if sales:
            out.append(self.figure(
                "Sales", sales.model._default_manager.count(), sales.url(),
            ))
        if products:
            in_stock = products.model._default_manager.aggregate(
                total=Sum("quantity"),
            )["total"]
            out.append(self.figure(
                "Stoves in stock", in_stock or 0, products.url(),
            ))
        return out

    def website(self) -> list[dict]:
        """The site as it stands: what is published, and how much of it."""
        out: list[dict] = []

        pages = self.allowed("pages")
        if pages:
            from apps.content.models.pages import LIVE

            rows = pages.model._default_manager
            out.append(self.figure(
                "Pages live", rows.filter(status=LIVE).count(), pages.url(),
                note=f"of {rows.count()}",
            ))
        for slug, label in (
            ("projects", "Projects"),
            ("events", "Events"),
            ("albums", "Gallery albums"),
            ("posts", "Articles"),
        ):
            module = self.allowed(slug)
            if module is None:
                continue
            rows = module.model._default_manager
            published = module.publish_field
            if published:
                out.append(self.figure(
                    label, rows.filter(**{published: True}).count(), module.url(),
                    note=f"of {rows.count()}",
                ))
            else:
                out.append(self.figure(label, rows.count(), module.url()))
        return out

    def programmes(self) -> list[dict]:
        """Each programme with its figures, for whoever may see the records."""
        figures = self.programme()
        if not figures:
            return []
        return [dict(item, figures=figures) for item in PROGRAMMES]

    def shortcuts(self) -> list[dict]:
        """The everyday screens, in the menu's two halves."""
        user = self.request.user
        out = []
        for name, slugs in SHORTCUTS:
            items = []
            for slug in slugs:
                module = self.allowed(slug)
                if module is None:
                    continue
                items.append({
                    "module": module, "url": module.url(),
                    "create_url": module.create_url() if module.may_create(user) else "",
                })
            if items:
                out.append({"name": name, "items": items})
        return out

    def recent(self) -> list[dict]:
        """
        What changed in the last RECENT_DAYS days, in the screens this
        account may open, each with where to go to see it.

        "Details" opens the record itself while it still exists; a deleted
        one is in the trash, for whoever may go there; failing both, the
        entry in the activity log, for an administrator.
        """
        user = self.request.user
        since = timezone.now() - timedelta(days=RECENT_DAYS)
        visible = {m.slug: m for m in registry.all() if m.may_view(user)}
        entries = list(
            AuditEntry.objects.filter(at__gte=since, action__in=CHANGES, module__in=visible)
            .order_by("-at")[:RECENT_LIMIT]
        )

        # Which of the records still exist: one query per module, not per row.
        wanted: dict[str, set] = {}
        for entry in entries:
            if entry.object_id:
                wanted.setdefault(entry.module, set()).add(entry.object_id)
        alive: dict[str, set] = {}
        for slug, ids in wanted.items():
            model = visible[slug].model
            alive[slug] = {
                str(pk) for pk in
                model._default_manager.filter(pk__in=ids).values_list("pk", flat=True)
            }

        trash = reverse("console:trash") if roles.has_rank(user, roles.PUBLISHER) else ""
        activity = visible.get("activity")
        out = []
        for entry in entries:
            module = visible[entry.module]
            if entry.object_id and entry.object_id in alive.get(entry.module, ()):
                url = module.row_url(entry.object_id, user)
            elif entry.action == AuditEntry.DELETE and trash:
                url = trash
            elif activity:
                url = activity.row_url(entry.pk)
            else:
                url = ""
            out.append({"entry": entry, "module": module, "url": url})
        return out

    def validator_records(self) -> list[dict]:
        """The lists a validator checks, with how many and the export."""
        out = []
        for slug, what in VALIDATOR_RECORDS:
            module = self.allowed(slug)
            if module is None:
                continue
            out.append({
                "module": module, "what": what,
                "count": module.model._default_manager.count(),
                "export_url": module.export_url() if module.extra.get("exportable") else "",
            })
        return out

    def documents(self) -> list[dict]:
        """The evidence on file: signed forms and photographs."""
        out = []
        surveys = self.allowed("surveys")
        if surveys:
            from apps.operations.models import SurveyImage

            rows = surveys.model._default_manager
            out.append(self.figure(
                "Signed survey forms", rows.exclude(pdf_file="").count(), surveys.url(),
                note=f"of {rows.count()} surveys",
            ))
            out.append(self.figure(
                "Survey photographs", SurveyImage.objects.count(), surveys.url(),
            ))
        clients = self.allowed("clients")
        if clients:
            rows = clients.model._default_manager
            out.append(self.figure(
                "Client forms on the old server", rows.exclude(legacy_pdf="").count(),
                clients.url(), note="address kept on each client",
            ))
        return out

    def needs_import(self) -> bool:
        """
        True when the programme's records are not here yet.

        They live in the old panel until somebody runs the importer, and
        "why is the Clients list empty" is a question better answered on the
        page than left to be worked out.
        """
        clients = self.allowed("clients")
        if clients is None:
            return False
        from apps.operations.models import Client, Product, Sale, Survey

        return not any(
            model.objects.exists() for model in (Client, Survey, Sale, Product)
        )

    def breadcrumbs(self):
        return []
