"""
The console's front page.

What someone signing in needs, in the order they need it: anything waiting
for them, then where the programme and the website stand, then a way into the
handful of screens they open every day, then what changed since they were
last here.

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
from django.utils import timezone
from django.views.generic import TemplateView

from ..mixins import ConsoleAccessMixin
from ..models import AuditEntry
from ..registry import registry

# The screens worth a shortcut. Anything not here is one click away in the
# menu; a dashboard that links to everything points at nothing.
SHORTCUTS = (
    "clients", "surveys", "sales", "products",
    "pages", "events", "albums", "posts",
)

# How far ahead a monitoring visit counts as "due".
DUE_WITHIN_DAYS = 30


class DashboardView(ConsoleAccessMixin, TemplateView):
    template_name = "console/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["today"] = timezone.localdate()
        context["attention"] = self.attention()
        context["programme"] = self.programme()
        context["website"] = self.website()
        context["shortcuts"] = self.shortcuts()
        context["needs_import"] = self.needs_import()
        context["recent"] = AuditEntry.objects.exclude(
            action__in=[AuditEntry.LOGIN, AuditEntry.LOGOUT, AuditEntry.LOGIN_FAILED]
        ).select_related("actor")[:8]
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

    def shortcuts(self) -> list[dict]:
        out = []
        for slug in SHORTCUTS:
            module = self.allowed(slug)
            if module is None:
                continue
            out.append({"module": module, "url": module.url()})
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
