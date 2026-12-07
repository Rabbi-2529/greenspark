"""
Three screens for records that come from outside: a list as a CSV file, a
file a visitor attached, and the small form staff fill in on a record they
otherwise cannot edit.

Both are generic. A module says ``exportable=True`` to get the first, and the
second works for any file field on any module — which today means a grievance
attachment, and tomorrow whatever else arrives from outside.

Both write a line in the activity log. They are the two places in the console
where personal data leaves it.
"""

from __future__ import annotations

import csv
from pathlib import PurePosixPath

from django.contrib import messages
from django.db import models
from django.forms import modelform_factory
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.views import View

from .. import audit, revisions
from ..forms import ConsoleModelForm
from .crud import ModuleQueryMixin, file_field_of, inline_rows


class ModuleExportView(ModuleQueryMixin, View):
    """
    The list as a CSV, with the search and the filters that are on screen.

    What is on screen is what comes out: exporting the whole table when
    somebody has filtered it to three rows is a surprise, and the one thing
    an export must not be is surprising.
    """

    action = "view"

    def get(self, request, *args, **kwargs):
        module = self.module
        if not module.extra.get("exportable"):
            raise Http404("This list cannot be exported.")

        search = request.GET.get("q", "").strip()[:200]
        rows = self.apply_search(module.queryset(), search)
        rows, _active = self.apply_filters(rows)
        rows = rows.order_by(*module.ordering)

        columns = module.extra.get("export_columns") or [
            field.name for field in module.model._meta.fields
        ]
        stamp = timezone.localtime().strftime("%Y-%m-%d")
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="{module.slug}-{stamp}.csv"'
        )
        # Excel opens a UTF-8 CSV as mojibake without this.
        response.write("﻿")

        writer = csv.writer(response)
        writer.writerow([self.heading(module, name) for name in columns])
        count = 0
        for obj in rows.iterator(chunk_size=200):
            writer.writerow([self.value(obj, name) for name in columns])
            count += 1

        audit.record(
            request, "export", module=module.slug,
            note=f"{count} row(s)",
        )
        return response

    @staticmethod
    def heading(module, name: str) -> str:
        try:
            field = module.model._meta.get_field(name)
        except Exception:
            return name.replace("_", " ").capitalize()
        return str(field.verbose_name).capitalize()

    @staticmethod
    def value(obj, name: str) -> str:
        getter = getattr(obj, f"get_{name}_display", None)
        if callable(getter):
            return str(getter())
        value = getattr(obj, name, "")
        if value is None or value == "":
            return ""
        if isinstance(value, bool):
            return "yes" if value else "no"
        if hasattr(value, "name") and hasattr(value, "storage"):   # a FileField
            return PurePosixPath(value.name).name
        if hasattr(value, "tzinfo") and value.tzinfo is not None:
            return timezone.localtime(value).strftime("%Y-%m-%d %H:%M")
        if isinstance(value, models.Model):
            return str(value)
        return str(value)


class ModuleFileView(ModuleQueryMixin, View):
    """
    A file somebody attached, handed to a signed-in member of staff.

    Attachments live outside MEDIA_ROOT, where nginx cannot reach them, so
    this view is the only way to one — see apps/website/storage.py. It is
    served as a download rather than inline: the file came from outside, and
    a PDF or an image opened in the tab it was requested from is one more
    thing the browser has to be right about.
    """

    action = "view"

    def get(self, request, *args, **kwargs):
        module = self.module
        field = kwargs.get("field", "")
        if field not in (module.extra.get("file_fields") or ()):
            raise Http404("No such file on this record.")

        obj = self.get_object_or_404()
        handle = getattr(obj, field, None)
        if not handle:
            raise Http404("There is no file on this record.")
        try:
            stream = handle.open("rb")
        except FileNotFoundError as exc:
            raise Http404("The file is not on the server any more.") from exc

        audit.record(
            request, "download", obj=obj, module=module.slug,
            note=PurePosixPath(handle.name).name,
        )
        return FileResponse(
            stream, as_attachment=True, filename=PurePosixPath(handle.name).name,
        )


class ModuleRowFileView(ModuleQueryMixin, View):
    """
    A file on one of a record's own rows -- a survey's photograph -- handed
    to whoever may read the record. Private like the record's own files, and
    logged the same way.
    """

    action = "view"

    def get(self, request, *args, **kwargs):
        module = self.module
        obj = self.get_object_or_404()
        for inline in module.inlines:
            name = file_field_of(inline.model)
            if not name:
                continue
            row = inline_rows(module, inline, obj).filter(pk=kwargs.get("row")).first()
            if row is None:
                continue
            handle = getattr(row, name, None)
            if not handle:
                break
            try:
                stream = handle.open("rb")
            except FileNotFoundError as exc:
                raise Http404("The file is not on the server any more.") from exc
            audit.record(
                request, "download", obj=obj, module=module.slug,
                note=PurePosixPath(handle.name).name,
            )
            return FileResponse(
                stream, as_attachment=True, filename=PurePosixPath(handle.name).name,
            )
        raise Http404("No such file on this record.")


class ModuleNoteView(ModuleQueryMixin, View):
    """
    The small form on a read-only record: a reply, a status, an internal note.

    It writes only the fields the module declares as staff fields, so the
    screen that shows a visitor's words has no way to change them. Like the
    publish switch, it is POST only and it is logged.
    """

    action = "view"          # the edit rank is checked by may_annotate

    def post(self, request, *args, **kwargs):
        module = self.module
        if not module.may_annotate(request.user):
            return self.refuse(request)

        obj = self.get_object_or_404()
        form_class = modelform_factory(
            module.model, form=ConsoleModelForm, fields=list(module.staff_fields),
        )
        form = form_class(request.POST, instance=obj)
        if not form.is_valid():
            messages.error(request, "That could not be saved. Check the form below.")
            return redirect(module.view_url(obj.pk))

        changed = {
            name: str(form.cleaned_data.get(name, ""))[:200] for name in form.changed_data
        }
        form.save()
        if changed:
            audit.record(request, audit.AuditEntry.UPDATE, obj=obj,
                         module=module.slug, changes=changed)
            messages.success(request, "Saved.")
        return redirect(module.view_url(obj.pk))


class ModuleRestoreView(ModuleQueryMixin, View):
    """
    Put a record back the way one of its revisions has it.

    POST only, like the publish switch: a link somebody can follow by
    accident, or a crawler can follow on their behalf, must not rewrite a
    record. What is there now is kept first, so this can be undone by
    restoring the revision it writes.
    """

    action = "edit"

    def post(self, request, *args, **kwargs):
        from ..models import Revision

        module = self.module
        obj = self.get_object_or_404()
        revision = Revision.objects.filter(
            pk=kwargs.get("revision"),
            model_label=module.model._meta.label_lower,
            object_id=str(obj.pk),
        ).first()
        if revision is None:
            raise Http404("No such revision of this record.")

        if revisions.restore(revision, obj, user=request.user):
            audit.record(
                request, audit.AuditEntry.UPDATE, obj=obj, module=module.slug,
                note=f"restored the version from {revision.at:%d %b %Y, %H:%M}",
            )
            messages.success(
                request,
                f"Put back as it was on {revision.at:%d %b %Y at %H:%M}. "
                "The version you replaced is in the history, so this can be undone.",
            )
        else:
            messages.error(request, "That version could not be read, so nothing changed.")
        return redirect(module.edit_url(obj.pk))
