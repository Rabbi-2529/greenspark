"""
The generic screens every console module gets.

One list, one form, one delete confirmation, one read-only detail, plus the
publish switch, the reorder endpoint and the JSON feed a server-side table
reads. A module describes itself in registry.py; nothing here knows what a
project or an event is.

Everything a template needs is computed here — sort links, filter options,
pagination query strings, cells — so the templates hold markup and no logic.
"""

from __future__ import annotations

import json
import re

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ImproperlyConfigured
from django.db import IntegrityError, models, transaction
from django.db.models import Q
from django.forms import inlineformset_factory, modelform_factory
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views import View
from django.views.generic import ListView

from apps.website import preview

from .. import audit, revisions, roles
from ..forms import ConsoleModelForm
from ..mixins import DRAFT_SENT, ConsoleAccessMixin
from ..models import AuditEntry, SentDraft
from ..registry import Column, registry


class ModuleMixin(ConsoleAccessMixin):
    """Resolves ``<slug>`` to a module and asks it who may do this."""

    action = "view"          # view | edit | delete

    def dispatch(self, request, *args, **kwargs):
        self.module = registry.get(kwargs.get("slug", ""))
        return super().dispatch(request, *args, **kwargs)

    def check_access(self, request):
        if self.module is None:
            raise Http404("No such console module")
        allowed = {
            "view": self.module.may_view,
            "edit": self.module.may_edit,
            "delete": self.module.may_delete,
        }[self.action]
        if not allowed(request.user):
            return self.refuse(request)
        return None

    def get_object_or_404(self):
        try:
            return self.module.queryset().get(pk=self.kwargs["pk"])
        except self.module.model.DoesNotExist as exc:
            raise Http404("No such row") from exc

    def locked(self, obj) -> bool:
        """
        Whether this record is one only a super admin may change, and the
        person asking is not one: a super admin's own account, which nobody
        else may edit, delete or put back to an older version.
        """
        check = self.module.extra.get("locked")
        return bool(check and check(obj) and not self.request.user.is_superuser)

    def refuse_locked(self, request):
        return self.refuse(request, needed=roles.SUPERUSER_LABEL)

    def module_context(self, **kwargs) -> dict:
        """The shell's context plus what every module screen shows."""
        user = self.request.user
        context = self.console_base_context(
            module=self.module,
            may_create=self.module.may_create(user),
            may_edit=self.module.may_edit(user),
            may_delete=self.module.may_delete(user),
            may_publish=self.module.may_publish(user),
        )
        context.update(kwargs)
        if "object" in kwargs and kwargs["object"] is not None:
            context.setdefault("form_url", self.form_url(kwargs["object"]))
        return context

    def form_url(self, obj) -> str:
        """
        Where the row's signed form opens, if this list has the button.

        A form uploaded here is served through console:file, which checks who
        is asking. A form still on the old server is a plain address: the
        import links rather than copies, so for every record brought across
        that is the only form there is, and a button that ignored it would be
        greyed out on all two hundred of them while the forms sat there.
        """
        field = self.module.extra.get("form_button")
        if not field:
            return ""
        if getattr(obj, field, None):
            return reverse("console:file", args=[self.module.slug, obj.pk, field])
        legacy = self.module.extra.get("form_button_legacy")
        return getattr(obj, legacy, "") if legacy else ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        for key, value in self.module_context().items():
            context.setdefault(key, value)
        return context

    def breadcrumbs(self):
        home = self.module.home
        return [(home.label_plural, home.url())]


# --- Query building, shared by the list and the JSON feed -------------------

class ModuleQueryMixin(ModuleMixin):

    def apply_search(self, qs, term: str):
        if not term or not self.module.search_fields:
            return qs
        query = Q()
        for name in self.module.search_fields:
            query |= Q(**{f"{name}__icontains": term})
        return qs.filter(query)

    def apply_filters(self, qs):
        """Returns (queryset, {filter name: raw value}) for valid values only."""
        active: dict[str, str] = {}
        for item in self.module.filters:
            if item.kind == "daterange":
                for name, (raw, condition) in item.range_conditions(self.request.GET).items():
                    active[name] = raw
                    qs = qs.filter(**condition)
                continue
            raw = self.request.GET.get(item.name, "").strip()
            if not raw:
                continue
            condition = item.condition(raw)
            if condition is None:
                continue
            active[item.name] = raw
            qs = qs.filter(**condition)
        return qs, active

    def apply_sort(self, qs, name: str, direction: str):
        if name in self.module.sortable_names():
            prefix = "-" if direction == "desc" else ""
            return qs.order_by(f"{prefix}{name}", "-pk")
        return qs.order_by(*self.module.ordering)


class ModuleListView(ModuleQueryMixin, ListView):
    template_name = "console/list.html"
    action = "view"
    context_object_name = "page_rows"

    def get(self, request, *args, **kwargs):
        # There is no list worth showing for a record there is only one of:
        # open its form instead, creating the row from its defaults if this is
        # the first time anyone has looked.
        if self.module.singleton:
            return redirect(self.module.edit_url(self.module.model.load().pk))
        return super().get(request, *args, **kwargs)

    def get_paginate_by(self, queryset):
        return self.module.per_page or settings.CONSOLE_PER_PAGE

    def get_queryset(self):
        self.search = self.request.GET.get("q", "").strip()[:200]
        self.sort = self.request.GET.get("sort", "").strip()
        self.direction = "desc" if self.request.GET.get("dir") == "desc" else "asc"
        if self.sort not in self.module.sortable_names():
            self.sort = ""

        qs = self.apply_search(self.module.queryset(), self.search)
        qs, self.active_filters = self.apply_filters(qs)
        return self.apply_sort(qs, self.sort, self.direction)

    # --- the bits the template needs ---

    def carried_params(self, **overrides) -> str:
        """The current query string with ``page`` dropped and overrides applied."""
        params: dict[str, str] = {}
        if self.search:
            params["q"] = self.search
        params.update(self.active_filters)
        if self.sort:
            params["sort"] = self.sort
            params["dir"] = self.direction
        params.update({k: v for k, v in overrides.items() if v not in (None, "")})
        for key, value in list(params.items()):
            if value in (None, ""):
                params.pop(key)
        return urlencode(params)

    def heading_links(self) -> list[dict]:
        out = []
        for column in self.module.columns:
            item = {"column": column, "state": "", "url": ""}
            if column.sortable:
                flip = "desc" if (self.sort == column.name and self.direction == "asc") else "asc"
                item["url"] = "?" + self.carried_params(sort=column.name, dir=flip)
                if self.sort == column.name:
                    item["state"] = self.direction
            out.append(item)
        return out

    def describe(self, obj) -> dict:
        """
        One row, with everything the template needs already resolved.

        Cells are paired with their column so the template can read an
        alignment without indexing two parallel lists, and the per-row URLs are
        built here because a Django template cannot call a method with
        arguments.
        """
        module = self.module
        return {
            "object": obj,
            "cells": [
                {"cell": cell, "column": column}
                for column, cell in zip(module.columns, module.row(obj))
            ],
            "url": module.row_url(obj.pk, self.request.user),
            "delete_url": module.delete_url(obj.pk),
            "publish_url": reverse("console:publish", args=[module.slug, obj.pk]),
            "publish_label": module.publish_label(obj),
            "form_url": self.form_url(obj),
        }

    def filter_controls(self) -> list[dict]:
        controls = []
        for item in self.module.filters:
            if item.kind == "daterange":
                start, end = item.range_names
                controls.append({
                    "filter": item, "range": True,
                    "from_name": start, "from": self.active_filters.get(start, ""),
                    "to_name": end, "to": self.active_filters.get(end, ""),
                })
                continue
            controls.append({
                "filter": item,
                "options": item.options(),
                "value": self.active_filters.get(item.name, ""),
            })
        return controls

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        module = self.module
        context["rows"] = [self.describe(obj) for obj in context["page_rows"]]
        context["headings"] = self.heading_links()
        context["filter_controls"] = self.filter_controls()
        context["search"] = self.search
        context["sort"] = self.sort
        context["direction"] = self.direction
        context["carried"] = self.carried_params()
        context["total"] = context["paginator"].count if context.get("paginator") else len(context["rows"])
        context["is_filtered"] = bool(self.search or self.active_filters)
        context["data_url"] = reverse("console:data", args=[module.slug])
        context["may_reorder"] = bool(module.order_field) and context["may_edit"]
        context["form_button"] = bool(module.extra.get("form_button"))
        return context

    def breadcrumbs(self):
        return [(self.module.label_plural, "")]


class ModuleDataView(ModuleQueryMixin, View):
    """
    The JSON a server-side table reads.

    Answers DataTables' parameter names so the list can be upgraded to a
    server-side table without touching this view, and stays useful on its own
    as a plain paged feed.
    """

    action = "view"
    MAX_LENGTH = 200

    def get(self, request, *args, **kwargs):
        module = self.module
        columns = module.columns

        term = request.GET.get("search[value]", request.GET.get("q", "")).strip()[:200]
        try:
            start = max(0, int(request.GET.get("start", 0)))
            length = int(request.GET.get("length", settings.CONSOLE_PER_PAGE))
        except (TypeError, ValueError):
            return HttpResponseBadRequest("bad paging")
        length = min(max(1, length), self.MAX_LENGTH)

        sort_name, direction = "", "asc"
        try:
            index = int(request.GET.get("order[0][column]", -1))
            if 0 <= index < len(columns):
                sort_name = columns[index].name
                direction = "desc" if request.GET.get("order[0][dir]") == "desc" else "asc"
        except (TypeError, ValueError):
            pass

        base = module.queryset()
        total = base.count()
        qs = self.apply_search(base, term)
        qs, _active = self.apply_filters(qs)
        filtered = qs.count()
        qs = self.apply_sort(qs, sort_name, direction)

        rows = []
        for obj in qs[start:start + length]:
            rows.append({
                "pk": obj.pk,
                "url": module.row_url(obj.pk, request.user),
                "cells": [
                    {"kind": cell.kind, "text": cell.text, "truthy": cell.truthy}
                    for cell in module.row(obj)
                ],
            })

        return JsonResponse({
            "draw": request.GET.get("draw", ""),
            "recordsTotal": total,
            "recordsFiltered": filtered,
            "data": rows,
        })


# --- Writing ----------------------------------------------------------------

class ModuleEditView(ModuleMixin, View):
    """Create or change one row, with its inline rows."""

    action = "edit"
    template_name = "console/form.html"

    @property
    def is_create(self) -> bool:
        return "pk" not in self.kwargs

    def check_access(self, request):
        if self.module is None:
            raise Http404("No such console module")
        # Somebody allowed to read this list, but not to change it, used to
        # get a refusal for clicking a row in it -- true since Phase 1 for
        # the impact figures, the settings records and the privacy policy.
        # They get the record, read-only, which is what they came for.
        if self.is_create:
            # Creating is its own permission: a Field officer may add a
            # client and may not change one.
            if not self.module.may_create(request.user):
                return self.refuse(request)
            return None
        if self.module.may_view(request.user) and not self.module.may_edit(request.user):
            return redirect(self.module.view_url(self.kwargs["pk"]))
        return super().check_access(request)

    def form_class(self):
        module = self.module
        if self.is_create and module.create_form_class is not None:
            return module.create_form_class
        if module.form_class is not None:
            return module.form_class
        names = module.form_fields
        if not names:
            raise ImproperlyConfigured(
                f"console module {module.slug!r} needs form_class, fields or fieldsets; "
                "a console form never falls back to every field on the model."
            )
        form = modelform_factory(module.model, form=module.form_base or ConsoleModelForm, fields=names)
        if module.fieldsets:
            # Declared on the module rather than in a form subclass that would
            # exist only to carry them.
            form.fieldsets = module.fieldsets
        return form

    def formsets(self, instance, data=None, files=None):
        out = []
        for inline in self.module.inlines:
            factory = inlineformset_factory(
                self.module.model,
                inline.model,
                form=ConsoleModelForm,
                fields=inline.fields,
                extra=inline.extra,
                can_delete=inline.can_delete,
                fk_name=inline.fk_name or None,
                **({"max_num": inline.max_num, "validate_max": True}
                   if inline.max_num else {}),
            )
            block = {
                "inline": inline,
                "formset": factory(data, files, instance=instance, prefix=inline.prefix),
            }
            # What the old system holds for this record belongs with the
            # photographs, not in a box of its own at the top of the form:
            # somebody on the Photographs step is looking for photographs.
            # An inline that holds them is the one whose rows have an image.
            if instance is not None and instance.pk and any(
                f.name == "image" for f in inline.model._meta.fields
            ):
                block["legacy_images"] = getattr(instance, "legacy_images", None) or []
                block["legacy_form"] = self.form_url(instance)
            out.append(block)
        return out

    def get(self, request, *args, **kwargs):
        instance = None if self.is_create else self.get_object_or_404()
        if instance is not None and self.locked(instance):
            return redirect(self.module.view_url(instance.pk))
        form = self.form_class()(instance=instance)
        return self.render(form, self.formsets(instance), instance)

    @property
    def draft_key(self) -> str:
        """
        The key the phone gave a new record's form (drafts.js), so a form
        sent twice on a weak signal is saved once. Empty where there is none.
        """
        if not (self.is_create and self.module.drafts):
            return ""
        key = self.request.POST.get(DRAFT_FIELD, "")
        return key if DRAFT_KEY.fullmatch(key) else ""

    def already_sent(self):
        """The answer to a form that has arrived before: nothing saved again."""
        self.request.session[DRAFT_SENT] = self.draft_key
        messages.info(self.request, "This form had already been sent, so it was not saved a second time.")
        return redirect(self.module.home.url())

    def post(self, request, *args, **kwargs):
        key = self.draft_key
        if key and SentDraft.objects.filter(key=key).exists():
            return self.already_sent()

        instance = None if self.is_create else self.get_object_or_404()
        if instance is not None and self.locked(instance):
            return self.refuse_locked(request)
        form = self.form_class()(request.POST, request.FILES, instance=instance)

        # The record and its rows (a client's photographs) are checked
        # together and saved together, or not at all: saving the record
        # before its rows are known to be good would leave it saved behind
        # an error, and sending the form again would make a second one.
        form_ok = form.is_valid()
        blocks = self.formsets(form.instance, request.POST, request.FILES)
        if not all([form_ok] + [block["formset"].is_valid() for block in blocks]):
            return self.render(form, blocks, instance, status=400)
        try:
            with transaction.atomic():
                obj = form.save()
                for block in blocks:
                    block["formset"].save()
                if key:
                    SentDraft.objects.create(
                        key=key, user=request.user, module=self.module.slug, object_id=str(obj.pk),
                    )
        except IntegrityError:
            # The same form, sent twice at once: the other one saved it.
            if key and SentDraft.objects.filter(key=key).exists():
                return self.already_sent()
            raise

        audit.record(
            request,
            AuditEntry.CREATE if self.is_create else AuditEntry.UPDATE,
            obj=obj,
            module=self.module.slug,
            changes=audit.changes_from_form(form),
        )
        # And a copy of the record as it now is, so there is a way back from
        # the next change as well as a note of this one.
        revisions.record(
            obj, user=request.user,
            note="created" if self.is_create else "saved",
        )
        messages.success(
            request,
            f"{self.module.label} “{obj}” was {'created' if self.is_create else 'saved'}.",
        )
        if key:
            # The next page tells the phone, which then drops its draft.
            request.session[DRAFT_SENT] = key
        return redirect(self.module.home.url())

    def link_files(self, form, blocks, instance):
        """
        Tell each upload box on the form where its saved file can be opened,
        and where a small copy of it is if it is a photograph. Only a record
        already saved has either.
        """
        from ..forms import PrivateFileInput

        module = self.module
        if instance is not None and instance.pk:
            for name in module.extra.get("file_fields") or ():
                field = form.fields.get(name)
                handle = getattr(instance, name, None)
                if field is None or not isinstance(field.widget, PrivateFileInput) or not handle:
                    continue
                field.widget.view_url = module.file_url(instance.pk, name)
                if is_photo(handle.name):
                    field.widget.preview_url = reverse(
                        "console:photo", args=[module.slug, instance.pk, name])
        for block in blocks:
            name = file_field_of(block["inline"].model)
            if not name:
                continue
            for subform in block["formset"]:
                row = subform.instance
                field = subform.fields.get(name)
                handle = getattr(row, name, None)
                if not row.pk or field is None or not handle or instance is None:
                    continue
                if not isinstance(field.widget, PrivateFileInput):
                    continue
                args = [module.slug, instance.pk, row.pk]
                field.widget.view_url = reverse("console:row_file", args=args)
                if is_photo(handle.name):
                    field.widget.preview_url = reverse("console:row_photo", args=args)

    def mark_map(self, form) -> bool:
        """
        Mark the latitude and longitude boxes, so maps.js can put a map
        under them. Whether this form has them.
        """
        config = self.module.extra.get("map")
        if not config:
            return False
        lat, lng = form.fields.get(config["lat"]), form.fields.get(config["lng"])
        if lat is None or lng is None:
            return False
        lat.widget.attrs["data-cns-map"] = "lat"
        lng.widget.attrs["data-cns-map"] = "lng"
        # The dot is the colour this kind of record has on the dashboard's map.
        lat.widget.attrs["data-cns-map-kind"] = self.module.slug
        return True

    def render(self, form, blocks, instance, status=200):
        self.link_files(form, blocks, instance)
        wants_map = self.mark_map(form)
        groups = form.grouped_fields() if hasattr(form, "grouped_fields") else [("", list(form))]
        steps = [heading or "Details" for heading, _fields in groups]
        steps += [block["inline"].heading for block in blocks]
        context = self.module_context(
            form=form,
            groups=groups,
            inline_blocks=blocks,
            object=instance,
            is_create=self.is_create,
            steps=steps,
            stepped=stepped(groups, steps),
            cancel_url=self.module.home.url(),
            revisions=(
                [] if instance is None else list(revisions.history(instance)[:10])
            ),
            wants_calendar=wants("has_dates", form, blocks),
            wants_editor=wants("has_richtext", form, blocks),
            wants_map=wants_map,
            public=public_link(instance, self.module),
            draft_key=self.draft_key,
        )
        return render(self.request, self.template_name, context, status=status)

    def breadcrumbs(self):
        label = f"New {self.module.label.lower()}" if self.is_create else "Edit"
        home = self.module.home
        return [(home.label_plural, home.url()), (label, "")]


def public_link(obj, module) -> dict | None:
    """
    Where to go and look at this record, and what to call the button.

    A record with a page of its own gets one. If it is on the site, the
    button opens that page. If it is not -- a draft, or one cleared for next
    Tuesday -- the button opens the same page through a signed preview link,
    which is the only way to see an unpublished record without publishing it
    to find out. ``is_live`` is what decides, so an article scheduled for
    Tuesday is correctly treated as not there yet.
    """
    if obj is None or obj.pk is None or not hasattr(obj, "get_absolute_url"):
        return None
    live = getattr(obj, "is_live", None)
    if live is None:
        live = not module.publish_field or bool(
            getattr(obj, module.publish_field, True)
        )
    if live:
        return {"label": "View page", "url": obj.get_absolute_url(), "draft": False}
    return {"label": "Preview", "url": preview.url_for(obj), "draft": True}


# The hidden field a new record's form carries its draft key in, and what a
# key may look like: the phone makes it from random bytes.
DRAFT_FIELD = "cns_draft"
DRAFT_KEY = re.compile(r"[A-Za-z0-9-]{16,64}")


# A form goes one section at a time when it is long enough for that to help:
# the client form's seven sections and thirty fields, not a region's name and
# where it is, which reads best on one screen.
STEP_FROM_FIELDS = 11
STEP_FROM_SECTIONS = 4


def stepped(groups, steps) -> bool:
    if len(steps) < 2:
        return False
    fields = sum(len(fields) for _heading, fields in groups)
    return fields >= STEP_FROM_FIELDS or len(steps) >= STEP_FROM_SECTIONS


def wants(attribute: str, form, blocks) -> bool:
    """
    Whether this screen needs a vendored script fetched for ``attribute``.

    The record's own fields count, and so do its rows': a photograph's "taken
    on" is as much a date as an event's start, and an FAQ answer edited under
    its topic needs the same editor it gets on its own screen. The blank row
    an inline clones from counts too, because a row added after the page
    loaded needs whatever a row that was already there needs.

    Asking only the parent form is how six FAQ answers came to be marked for
    the rich-text editor on a screen that never fetched it.
    """
    if getattr(form, attribute, False):
        return True
    return any(
        getattr(block["formset"].empty_form, attribute, False)
        for block in blocks
    )


# How many related rows a record's page lists before it says how many more.
RELATED_LIMIT = 50


def file_field_of(model) -> str:
    """The first file field on a model, or ""."""
    for field in model._meta.fields:
        if isinstance(field, models.FileField):
            return field.name
    return ""


# A file the console can show a small copy of. Anything else -- a PDF -- is
# offered to open, not shown.
PHOTO_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif")


def is_photo(name: str) -> bool:
    return (name or "").lower().endswith(PHOTO_SUFFIXES)


def row_file(module, obj, row_pk):
    """The file on one of a record's own rows (a photograph), or None."""
    for inline in module.inlines:
        name = file_field_of(inline.model)
        if not name:
            continue
        row = inline_rows(module, inline, obj).filter(pk=row_pk).first()
        if row is not None:
            return getattr(row, name, None) or None
    return None


def inline_rows(module, inline, obj):
    """The rows of one inline that belong to this record."""
    fk = inline.fk_name or next(
        field.name for field in inline.model._meta.fields
        if getattr(field, "related_model", None) is module.model
    )
    return inline.model._default_manager.filter(**{fk: obj})


class ModuleDetailView(ModuleMixin, View):
    """Read-only view of one row, for modules that are never edited here."""

    action = "view"
    template_name = "console/detail.html"

    def get(self, request, *args, **kwargs):
        obj = self.get_object_or_404()
        self.object = obj
        # The primary key is bookkeeping, not content: staff reading an
        # enquiry have no use for a row id.
        hidden = set(self.module.extra.get("hidden_fields", ()))
        fields = [
            {"label": field.verbose_name, "cell": self.module.cell(obj, Column(name=field.name))}
            for field in self.module.model._meta.fields
            if not field.primary_key and field.name not in hidden
        ]
        context = self.module_context(
            object=obj,
            fields=fields,
            publish_label=self.module.publish_label(obj),
            staff_form=self.staff_form(obj),
            may_annotate=self.module.may_annotate(request.user),
            files=self.files(obj) + self.row_files(obj),
            related=self.related(obj),
            history=AuditEntry.objects.filter(
                module=self.module.slug, object_id=str(obj.pk)
            )[:10],
        )
        return render(request, self.template_name, context)

    def staff_form(self, obj):
        """The small form for what staff write on a record they cannot edit."""
        if not self.module.may_annotate(self.request.user):
            return None
        form_class = modelform_factory(
            self.module.model, form=ConsoleModelForm,
            fields=list(self.module.staff_fields),
        )
        return form_class(instance=obj)

    def files(self, obj) -> list[dict]:
        """
        Anything attached to this record, as a link to the view that hands it
        over. These files are not on the public web -- see
        apps/website/storage.py -- so there is no URL to link to directly.
        """
        out = []
        for name in self.module.extra.get("file_fields") or ():
            handle = getattr(obj, name, None)
            if not handle:
                continue
            field = self.module.model._meta.get_field(name)
            out.append({
                "label": str(field.verbose_name).capitalize(),
                "name": handle.name.rsplit("/", 1)[-1],
                "url": self.module.file_url(obj.pk, name),
                "photo": (
                    reverse("console:photo", args=[self.module.slug, obj.pk, name])
                    if is_photo(handle.name) else ""
                ),
            })
        return out

    def row_files(self, obj) -> list[dict]:
        """
        Files on the rows under this record -- a survey's photographs -- each
        with the link that hands it over. A validator checking a household
        needs the photographs as much as the form.
        """
        out = []
        for inline in self.module.inlines:
            name = file_field_of(inline.model)
            if not name:
                continue
            number = 0
            for row in inline_rows(self.module, inline, obj):
                handle = getattr(row, name, None)
                if not handle:
                    continue
                number += 1
                out.append({
                    "label": f"{inline.item_label} {number}",
                    "name": handle.name.rsplit("/", 1)[-1],
                    "url": reverse("console:row_file", args=[self.module.slug, obj.pk, row.pk]),
                    "photo": (
                        reverse("console:row_photo", args=[self.module.slug, obj.pk, row.pk])
                        if is_photo(handle.name) else ""
                    ),
                })
        return out

    def related(self, obj) -> list[dict]:
        """
        Other records that point at this one, from screens this account may
        open: a household's surveys and sales, a region's clients. Rows that
        are edited on this record's own form are left out; they are part of it.
        """
        user = self.request.user
        own = {inline.model for inline in self.module.inlines}
        out = []
        for rel in self.module.model._meta.related_objects:
            if not rel.one_to_many or rel.related_model in own:
                continue
            module = next(
                (m for m in registry.all()
                 if m.model is rel.related_model and not m.nav_parent and m.may_view(user)),
                None,
            )
            if module is None:
                continue
            rows = getattr(obj, rel.get_accessor_name()).all()
            total = rows.count()
            if not total:
                continue
            out.append({
                "module": module,
                "total": total,
                "rows": [
                    {"label": str(row), "url": module.row_url(row.pk, user)}
                    for row in rows[:RELATED_LIMIT]
                ],
            })
        return out

    def breadcrumbs(self):
        label = str(getattr(self, "object", "")) or "Details"
        home = self.module.home
        return [(home.label_plural, home.url()), (label, "")]


class ModuleDeleteView(ModuleMixin, View):
    action = "delete"
    template_name = "console/confirm_delete.html"

    def get(self, request, *args, **kwargs):
        obj = self.get_object_or_404()
        if self.locked(obj):
            return self.refuse_locked(request)
        context = self.module_context(
            object=obj,
            related=self.related_counts(obj),
            cancel_url=self.module.home.url(),
        )
        return render(request, self.template_name, context)

    def breadcrumbs(self):
        home = self.module.home
        return [(home.label_plural, home.url()), ("Delete", "")]

    def post(self, request, *args, **kwargs):
        obj = self.get_object_or_404()
        if self.locked(obj):
            return self.refuse_locked(request)
        label = str(obj)
        audit.record(
            request, AuditEntry.DELETE, obj=obj, module=self.module.slug,
            changes=audit.snapshot(obj, self.module.form_fields),
        )
        # Kept before it goes, so Trash has something to put back. The copy
        # is the record's own fields; rows that cascade with it are gone,
        # which the confirmation page says and the trash repeats.
        revisions.record(obj, user=request.user, note=revisions.DELETED)
        obj.delete()
        messages.success(request, f"{self.module.label} “{label}” was deleted.")
        return redirect(self.module.home.url())

    def related_counts(self, obj) -> list[str]:
        """
        What a delete takes with it, so the confirmation can name it.

        Only cascading relations are listed: those are the rows that actually
        disappear. A relation that nulls out or protects is not a loss to warn
        about, and a PROTECT will refuse the delete anyway.
        """
        out = []
        for rel in self.module.model._meta.related_objects:
            if getattr(rel, "on_delete", None) is not models.CASCADE:
                continue
            manager = getattr(obj, rel.get_accessor_name(), None)
            if manager is None or not hasattr(manager, "count"):
                continue
            count = manager.count()
            if count:
                out.append(f"{count} {rel.related_model._meta.verbose_name_plural}")
        return out


class ModulePublishView(ModuleMixin, View):
    """Flip a module's publish flag. POST only."""

    action = "edit"

    def check_access(self, request):
        if self.module is None:
            raise Http404("No such console module")
        if not self.module.may_publish(request.user):
            return self.refuse(request)
        return None

    def post(self, request, *args, **kwargs):
        module = self.module
        if not module.publish_field:
            raise Http404("This module has nothing to publish")
        obj = self.get_object_or_404()
        current = bool(getattr(obj, module.publish_field))
        setattr(obj, module.publish_field, not current)
        obj.save(update_fields=[module.publish_field])

        audit.record(
            request,
            AuditEntry.UNPUBLISH if current else AuditEntry.PUBLISH,
            obj=obj, module=module.slug,
            changes={module.publish_field: {"from": current, "to": not current}},
        )
        said = module.unpublish_done if current else module.publish_done
        messages.success(request, f"{module.label} “{obj}” {said}.")
        return redirect(request.POST.get("back") or module.url())


class ModuleReorderView(ModuleMixin, View):
    """Save a new order for a module's rows. POST of {"ids": [pk, …]}."""

    action = "edit"

    def post(self, request, *args, **kwargs):
        module = self.module
        if not module.order_field:
            raise Http404("This module is not ordered")
        try:
            payload = json.loads(request.body.decode() or "{}")
            ids = [int(value) for value in payload.get("ids", [])]
        except (ValueError, AttributeError, TypeError):
            return HttpResponseBadRequest("bad order")

        rows = {obj.pk: obj for obj in module.queryset().filter(pk__in=ids)}
        if len(rows) != len(ids):
            return HttpResponseBadRequest("unknown rows in the order")

        for position, pk in enumerate(ids, start=1):
            obj = rows[pk]
            if getattr(obj, module.order_field) != position:
                setattr(obj, module.order_field, position)
                obj.save(update_fields=[module.order_field])

        audit.record(
            request, AuditEntry.REORDER, module=module.slug,
            note=f"{len(ids)} {module.label_plural.lower()}",
        )
        return JsonResponse({"ok": True, "count": len(ids)})
