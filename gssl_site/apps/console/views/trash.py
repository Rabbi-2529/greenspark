"""
The trash.

A delete in the console used to be final: the row went, and the only record
of it was a line in the activity log saying somebody had deleted something.
Now the copy taken on the way out is kept, and this screen is the way back
to it.

Two honest limits, said on the screen as well as here:

* **It is the record, not what hung off it.** Deleting an album takes its
  photographs with it; putting the album back does not bring them. Rows that
  cascade are gone when they go.
* **It is not forever.** A record keeps its last twenty copies, so a deleted
  record stays in the trash until twenty more things happen to... nothing,
  since nothing happens to a deleted record. In practice it stays until
  somebody empties it.
"""

from __future__ import annotations

from django.contrib import messages
from django.core import serializers
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View

from .. import audit, revisions, roles
from ..mixins import ConsoleAccessMixin
from ..models import Revision
from ..registry import registry


def module_for(model):
    for module in registry.all():
        if module.model is model:
            return module
    return None


def may_put_back(user, model, revision) -> bool:
    """
    Whether this person may see a deleted record and put it back: whoever may
    delete in its section. A record that belongs to no section, and a super
    admin's account, are for a super admin only.
    """
    if user.is_superuser:
        return True
    module = module_for(model)
    if module is None or not module.may_delete(user):
        return False
    locked = module.extra.get("locked")
    if locked:
        try:
            copy = next(serializers.deserialize("json", revision.data)).object
        except Exception:  # noqa: BLE001 - an unreadable copy is not put back
            return False
        if locked(copy):
            return False
    return True


class TrashView(ConsoleAccessMixin, View):
    """What has been deleted, and the way back."""

    required_rank = roles.PUBLISHER
    template_name = "console/trash.html"

    def get(self, request, *args, **kwargs):
        rows = []
        for item in revisions.deleted():
            revision, model = item["revision"], item["model"]
            if not may_put_back(request.user, model, revision):
                continue
            rows.append({
                "revision": revision,
                "what": model._meta.verbose_name.capitalize(),
                "module": module_for(model),
            })
        context = self.console_base_context(rows=rows)
        return render(request, self.template_name, context)

    def breadcrumbs(self):
        return [("Trash", "")]


class TrashRestoreView(ConsoleAccessMixin, View):
    """Put one record back. POST only, and logged."""

    required_rank = roles.PUBLISHER

    def post(self, request, *args, **kwargs):
        revision = Revision.objects.filter(
            pk=kwargs.get("revision"), note=revisions.DELETED,
        ).first()
        if revision is None:
            raise Http404("Nothing in the trash with that number.")
        from django.apps import apps as django_apps

        try:
            model = django_apps.get_model(revision.model_label)
        except LookupError as exc:
            raise Http404("Nothing in the trash with that number.") from exc
        if not may_put_back(request.user, model, revision):
            return self.refuse(request)

        if revisions.undelete(revision, user=request.user):
            audit.record(
                request, audit.AuditEntry.CREATE, module="trash",
                note=f"put back {revision.object_label}"[:250],
            )
            messages.success(
                request,
                f"“{revision.object_label}” is back. Anything that was deleted "
                "with it is not: those rows went when it did.",
            )
        else:
            messages.error(
                request, "That copy could not be read, so nothing was put back.",
            )
        return redirect(reverse("console:trash"))


class TrashEmptyView(ConsoleAccessMixin, View):
    """
    Empty it, deliberately.

    An administrator only, and POST only: this is the one screen in the
    console where something becomes unrecoverable, so it is not a link.
    """

    required_rank = roles.ADMINISTRATOR

    def post(self, request, *args, **kwargs):
        gone = [item["revision"].pk for item in revisions.deleted()]
        count = Revision.objects.filter(pk__in=gone).delete()[0]
        audit.record(
            request, audit.AuditEntry.DELETE, module="trash",
            note=f"emptied the trash ({count} record(s))",
        )
        messages.success(
            request,
            f"The trash is empty. {count} record(s) can no longer be put back.",
        )
        return redirect(reverse("console:trash"))
