"""
Page text: the words of the website that have no record of their own.

One screen lists the pages in the order the website shows them, with how
many pieces of text each has and how many have been changed. Opening a page
gives one form with every heading, paragraph, button and picture
description on it, grouped by the band of the page it sits in -- the same
form screen every other record uses, so a long page goes a band at a time.
"""

from __future__ import annotations

from django.contrib import messages
from django.db.models import Max, Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import NoReverseMatch, reverse
from django.views import View
from django.views.generic import TemplateView

from apps.content import page_text
from apps.content.models import PageText

from .. import audit, revisions
from ..forms import PageWordsForm
from ..models import AuditEntry
from .crud import ModuleMixin, stepped

SEARCH_LIMIT = 100


def site_url(scope: str) -> str:
    """Where this page is on the website, when it has one address."""
    try:
        return reverse("website:home" if scope == page_text.SITE else f"website:{scope}")
    except NoReverseMatch:
        return ""


class PageTextView(ModuleMixin, TemplateView):
    template_name = "console/page_text.html"
    action = "view"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        search = self.request.GET.get("q", "").strip()[:120]

        rows = list(PageText.objects.values_list("page", "key", "text"))
        changed: dict[str, int] = {}
        counts: dict[str, int] = {}
        for page, key, text in rows:
            counts[page] = counts.get(page, 0) + 1
            if text != page_text.seed_text(page, key):
                changed[page] = changed.get(page, 0) + 1
        last = dict(PageText.objects.values("page").annotate(at=Max("updated_at")).values_list("page", "at"))

        context["pages"] = [
            {
                "scope": scope,
                "label": label,
                "count": counts.get(scope, 0),
                "changed": changed.get(scope, 0),
                "updated": last.get(scope),
                "url": reverse("console:page_text_edit", args=[scope]),
                "site_url": site_url(scope),
            }
            for scope, label in page_text.SCOPES
            if counts.get(scope)
        ]
        context["total"] = len(rows)

        results = []
        if search:
            found = PageText.objects.filter(
                Q(text__icontains=search) | Q(label__icontains=search),
            ).order_by("page", "sort_order")
            order = {scope: n for n, (scope, _label) in enumerate(page_text.SCOPES)}
            found = sorted(found[:SEARCH_LIMIT], key=lambda row: (order.get(row.page, 99), row.sort_order))
            results = [
                {
                    "page": page_text.scope_label(row.page),
                    "label": row.label,
                    "text": row.text,
                    "url": reverse("console:page_text_edit", args=[row.page]),
                }
                for row in found
            ]
        context["search"] = search
        context["is_filtered"] = bool(search)
        context["results"] = results
        context["more"] = len(results) == SEARCH_LIMIT
        return context


class PageTextEditView(ModuleMixin, View):
    """Every piece of text on one page, as one form."""

    action = "edit"
    template_name = "console/form.html"

    def rows(self):
        scope = self.kwargs["scope"]
        rows = list(PageText.objects.filter(page=scope).order_by("sort_order", "pk"))
        if not rows:
            raise Http404("No text for that page")
        return scope, rows

    def get(self, request, *args, **kwargs):
        scope, rows = self.rows()
        return self.render(scope, PageWordsForm(rows))

    def post(self, request, *args, **kwargs):
        scope, rows = self.rows()
        form = PageWordsForm(rows, request.POST)
        if not form.is_valid():
            return self.render(scope, form, status=400)
        changed = form.changed_rows()
        for row, _old, new in changed:
            row.text = new
            row.save(update_fields=["text", "updated_at"])
            revisions.record(row, user=request.user, note="saved")
        label = page_text.scope_label(scope)
        if changed:
            audit.record(
                request, AuditEntry.UPDATE, module=self.module.slug,
                changes={row.label: {"from": old, "to": new} for row, old, new in changed},
                note=f"Page text: {label}",
            )
            messages.success(
                request,
                f"{len(changed)} piece{'s' if len(changed) != 1 else ''} of text on "
                f"“{label}” saved.",
            )
        else:
            messages.info(request, f"Nothing on “{label}” was changed.")
        return redirect(self.module.url())

    def render(self, scope, form, status=200):
        groups = form.grouped_fields()
        steps = [heading or "Details" for heading, _fields in groups]
        url = site_url(scope)
        context = self.module_context(
            form=form,
            groups=groups,
            inline_blocks=[],
            object=page_text.scope_label(scope),
            is_create=False,
            may_delete=False,
            steps=steps,
            stepped=stepped(groups, steps),
            cancel_url=self.module.url(),
            revisions=[],
            wants_calendar=False,
            wants_editor=False,
            public={"label": "View page", "url": url, "draft": False} if url else None,
        )
        return render(self.request, self.template_name, context, status=status)

    def breadcrumbs(self):
        return [(self.module.label_plural, self.module.url()), (page_text.scope_label(self.kwargs["scope"]), "")]
