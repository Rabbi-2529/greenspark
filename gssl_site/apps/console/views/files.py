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
from decimal import Decimal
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
from .crud import ModuleQueryMixin, is_photo, row_file


# What a spreadsheet reads as the start of a formula. Most of what is exported
# was typed by somebody else -- a visitor to the contact form, a field officer
# -- and a name of =HYPERLINK(...) must open as words, not run.
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def as_text(text: str) -> str:
    """A cell value a spreadsheet shows rather than runs."""
    return "'" + text if text.startswith(FORMULA_START) else text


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

    @classmethod
    def value(cls, obj, name: str) -> str:
        value = getattr(obj, name, "")
        if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            return str(value)
        return as_text(cls.text(obj, name))

    @staticmethod
    def text(obj, name: str) -> str:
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


# What a record's signed form may be opened as, in the browser's own viewer.
# Anything else -- and anything asked for with ?download=1 -- downloads.
OPENS_IN_BROWSER = {".pdf": "application/pdf", ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg", ".png": "image/png"}


class ModuleFileView(ModuleQueryMixin, View):
    """
    A file somebody attached, handed to a signed-in member of staff.

    Attachments live outside MEDIA_ROOT, where nginx cannot reach them, so
    this view is the only way to one — see apps/website/storage.py. It is
    served as a download rather than inline: the file came from outside, and
    a PDF or an image opened in the tab it was requested from is one more
    thing the browser has to be right about.

    The one exception is the signed form behind a list's PDF Form button,
    which staff asked to open in the browser. Only as a PDF or a picture,
    named so by the server rather than guessed by the browser (nosniff), and
    in a tab of its own.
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

        name = PurePosixPath(handle.name).name
        audit.record(request, "download", obj=obj, module=module.slug, note=name)
        opens_as = OPENS_IN_BROWSER.get(PurePosixPath(name).suffix.lower())
        if (
            field == module.extra.get("form_button")
            and opens_as
            and request.GET.get("download") != "1"
        ):
            response = FileResponse(stream, filename=name, content_type=opens_as)
            response["X-Content-Type-Options"] = "nosniff"
            # Its own policy, set before the site's is added: the browser's
            # PDF viewer embeds the file in the tab (object-src), and nothing
            # in it may run a script or load anything from elsewhere.
            response["Content-Security-Policy"] = (
                "default-src 'none'; object-src 'self'; img-src 'self'; "
                "style-src 'unsafe-inline'; frame-ancestors 'none'"
            )
            return response
        return FileResponse(stream, as_attachment=True, filename=name)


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
        handle = row_file(module, obj, kwargs.get("row"))
        if not handle:
            raise Http404("No such file on this record.")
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


# The longest side of the small copy a record's page and a map pin show.
PHOTO_EDGE = 640


def small_copy(handle) -> bytes | None:
    """
    A photograph scaled down and saved again as a plain JPEG, or None.

    Drawn afresh rather than the stored file sent as it is: a phone's
    photograph is several megabytes, and the copy carries nothing of the
    original but its pixels -- no location in its metadata, nothing a
    browser could take for something other than a picture.
    """
    import io

    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        handle.open("rb")
    except (FileNotFoundError, OSError):
        return None
    try:
        with Image.open(handle) as image:
            image.draft("RGB", (PHOTO_EDGE, PHOTO_EDGE))
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((PHOTO_EDGE, PHOTO_EDGE))
            out = io.BytesIO()
            image.save(out, "JPEG", quality=78)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None
    finally:
        handle.close()


class ModulePhotoView(ModuleQueryMixin, View):
    """
    A small copy of a record's photograph -- its own, or one of its rows' --
    for the record's page, its form and a pin on the map.

    Whoever may read the record may see it, the same as the page it is on.
    It is not written in the activity log: the page showing it is not, and
    neither are the household's name and address beside it. Opening the
    photograph itself still is.
    """

    action = "view"

    def get(self, request, *args, **kwargs):
        module = self.module
        obj = self.get_object_or_404()
        if "row" in kwargs:
            handle = row_file(module, obj, kwargs["row"])
        else:
            field = kwargs.get("field", "")
            if field not in (module.extra.get("file_fields") or ()):
                raise Http404("No such file on this record.")
            handle = getattr(obj, field, None)
        if not handle or not is_photo(handle.name):
            raise Http404("There is no photograph here.")
        data = small_copy(handle)
        if data is None:
            raise Http404("The photograph could not be read.")
        response = HttpResponse(data, content_type="image/jpeg")
        response["Cache-Control"] = "private, max-age=600"
        return response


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
        if self.locked(obj):
            return self.refuse_locked(request)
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
