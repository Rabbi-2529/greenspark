"""
A copy of every record as it was, and a way back to it.

The console is used by people who are not developers, on a live site, with no
staging. The question that matters when something goes wrong is not "who did
this" -- the activity log already answers that -- but "put it back the way it
was", and until now the answer was "retype it from memory".

So every save writes a revision: the record's own fields, serialised the way
Django serialises them, with who saved it and when. Restoring one writes
those values back, after taking a revision of what is there now -- so a
restore can itself be undone, which is what makes it safe to press.

**What a revision does not carry**, and the console says so where it offers
one: child rows. An album's revision is the album -- its title, its slug, its
cover -- not its photographs, which are records in their own right with
their own history. Restoring an album does not put a deleted photograph back.

Revisions are capped per record: the last ``KEEP`` of them. A content site
edited daily for five years should not carry a hundred thousand copies of the
privacy policy, and the ones that matter are the recent ones.
"""

from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.core import serializers
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction

from .models import Revision

# How many to keep for one record.
KEEP = 20

# The note a revision carries when it is the copy taken as a record was
# deleted. Those are what Trash lists.
DELETED = "deleted"


# A staff account's password hash is never kept: a copy is one more place it
# could be read from, and putting an old copy back would put back an old
# password.
SECRET_FIELDS = ("password",)


def snapshot(obj) -> str:
    """One record, as Django's own JSON, less any secret it holds."""
    data = serializers.serialize("json", [obj])
    if not isinstance(obj, get_user_model()):
        return data
    rows = json.loads(data)
    for row in rows:
        for name in SECRET_FIELDS:
            row["fields"].pop(name, None)
    return json.dumps(rows, cls=DjangoJSONEncoder)


def keep_access(account) -> None:
    """
    Before a staff account is written back from a copy: whatever the copy
    says, it keeps the password and the super admin standing it has now. A
    copy from before this rule may still hold a password hash; it is not
    used. An account put back from the trash has no password until one is set.
    """
    if not isinstance(account, get_user_model()):
        return
    now = type(account)._default_manager.filter(pk=account.pk).values(
        "password", "is_superuser",
    ).first()
    if now is None:
        account.set_unusable_password()
        return
    account.password = now["password"]
    account.is_superuser = now["is_superuser"]


def record(obj, user=None, note: str = "") -> Revision | None:
    """
    Keep what this record looks like now.

    Never raises: a revision that cannot be written must not stop somebody
    saving their work, the same rule the activity log follows.
    """
    try:
        revision = Revision.objects.create(
            model_label=obj._meta.label_lower,
            object_id=str(obj.pk),
            object_label=str(obj)[:250],
            data=snapshot(obj),
            actor=user if (user is not None and user.is_authenticated) else None,
            actor_label=(user.get_username() if user and user.is_authenticated else "")[:150],
            note=note[:120],
        )
    except Exception:  # noqa: BLE001 - see the docstring
        return None
    trim(obj)
    return revision


def trim(obj) -> None:
    """Keep the last KEEP revisions of one record."""
    keep = list(
        Revision.objects.filter(
            model_label=obj._meta.label_lower, object_id=str(obj.pk),
        ).values_list("pk", flat=True)[:KEEP]
    )
    Revision.objects.filter(
        model_label=obj._meta.label_lower, object_id=str(obj.pk),
    ).exclude(pk__in=keep).delete()


def history(obj):
    """Every kept revision of one record, newest first."""
    return Revision.objects.filter(
        model_label=obj._meta.label_lower, object_id=str(obj.pk),
    ).select_related("actor")


def values(revision: Revision) -> dict:
    """The field values a revision holds, for showing a difference."""
    try:
        rows = json.loads(revision.data)
    except (ValueError, TypeError):
        return {}
    return rows[0].get("fields", {}) if rows else {}


def differences(revision: Revision, obj) -> list[dict]:
    """
    What would change if this revision were restored.

    Compared against the record as it is now, not against the revision
    before it: what somebody about to press Restore wants to know is what
    they are about to change.
    """
    was = values(revision)
    now = values(Revision(data=snapshot(obj)))
    out = []
    for name, old in was.items():
        new = now.get(name)
        if old != new:
            out.append({
                "field": name.replace("_", " ").capitalize(),
                "from": short(new),
                "to": short(old),
            })
    return out


def short(value) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= 80 else text[:79] + "…"


@transaction.atomic
def restore(revision: Revision, obj, user=None) -> bool:
    """
    Put the record back the way the revision has it.

    What is there now is kept first, so a restore can be undone by restoring
    the revision this one writes.
    """
    record(obj, user=user, note="before a restore")
    try:
        for wrapper in serializers.deserialize("json", revision.data):
            keep_access(wrapper.object)
            wrapper.save()
    except Exception:  # noqa: BLE001 - a bad revision must not 500 the screen
        return False
    record(
        type(obj).objects.get(pk=obj.pk), user=user,
        note=f"restored from {revision.at:%d %b %Y, %H:%M}",
    )
    return True


def deleted(limit: int = 200):
    """
    What is in the trash: the copy taken as a record was deleted, for
    records that are still gone.

    A record deleted and then recreated with the same id -- an import, say --
    is not in the trash, because there is nothing to put back.
    """
    from django.apps import apps as django_apps

    out = []
    for revision in Revision.objects.filter(note=DELETED)[:limit]:
        try:
            model = django_apps.get_model(revision.model_label)
        except LookupError:
            continue
        if model._default_manager.filter(pk=revision.object_id).exists():
            continue
        out.append({"revision": revision, "model": model})
    return out


@transaction.atomic
def undelete(revision: Revision, user=None) -> bool:
    """Put a deleted record back, with the id it had."""
    try:
        for wrapper in serializers.deserialize("json", revision.data):
            keep_access(wrapper.object)
            wrapper.save()
    except Exception:  # noqa: BLE001 - a bad copy must not 500 the screen
        return False
    revision.note = f"put back from the trash by {getattr(user, 'username', 'someone')}"
    revision.save(update_fields=["note"])
    return True
