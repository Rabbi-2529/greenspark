"""
Console models.

The console owns one model: the record of what staff did in it. Content models
live in apps.content (see CMS-PLAN.md); this is about the panel itself, so it
stays here.

Every write the console makes is logged, including the field-level diff, so a
change to the live site can always be traced to a person and a time. Entries
keep the actor's name as text as well as a foreign key, so deleting an account
does not erase its history.
"""

from django.conf import settings
from django.db import models

from apps.operations.models import validate_photo
from apps.website.storage import private_storage


class AuditEntry(models.Model):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    PUBLISH = "publish"
    UNPUBLISH = "unpublish"
    REORDER = "reorder"
    LOGIN = "login"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    PASSWORD = "password"
    EXPORT = "export"
    DOWNLOAD = "download"

    ACTIONS = [
        (CREATE, "created"),
        (UPDATE, "changed"),
        (DELETE, "deleted"),
        (PUBLISH, "published"),
        (UNPUBLISH, "unpublished"),
        (REORDER, "reordered"),
        (LOGIN, "signed in"),
        (LOGIN_FAILED, "failed sign-in"),
        (LOGOUT, "signed out"),
        (EXPORT, "exported a list"),
        (DOWNLOAD, "downloaded a file"),
        (PASSWORD, "set a password"),
    ]

    at = models.DateTimeField("when", auto_now_add=True, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True, on_delete=models.SET_NULL,
        related_name="console_audit_entries",
    )
    # Kept as text so history survives the account being deleted.
    actor_label = models.CharField("who", max_length=150, blank=True)
    action = models.CharField(max_length=20, choices=ACTIONS, db_index=True)

    module = models.CharField(max_length=60, blank=True)
    object_id = models.CharField(max_length=50, blank=True)
    object_label = models.CharField("what", max_length=250, blank=True)

    # {field: {"from": ..., "to": ...}} — never holds a password or a token.
    changes = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["-at"]
        verbose_name = "activity entry"
        verbose_name_plural = "activity"
        indexes = [models.Index(fields=["module", "object_id"])]

    def __str__(self) -> str:
        who = self.actor_label or "someone"
        what = self.object_label or self.module or "the console"
        return f"{who} {self.get_action_display()} {what}"

    @property
    def changed_fields(self) -> list[str]:
        return sorted(self.changes) if isinstance(self.changes, dict) else []


class Revision(models.Model):
    """
    One record as it was at one moment.

    Written on every save from the console, and read back by
    apps/console/revisions.py. The data is Django's own serialisation of the
    record, so restoring it is Django's own deserialisation rather than a
    hand-written mapping that could put a value in the wrong column.
    """

    at = models.DateTimeField("saved", auto_now_add=True, db_index=True)
    model_label = models.CharField(max_length=80, db_index=True)
    object_id = models.CharField(max_length=50, db_index=True)
    object_label = models.CharField("what", max_length=250, blank=True)

    data = models.TextField("the record, as it was")

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True, on_delete=models.SET_NULL,
        related_name="console_revisions",
    )
    # Kept as text, so history survives the account being deleted.
    actor_label = models.CharField("who", max_length=150, blank=True)
    note = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-at", "-pk"]
        verbose_name = "revision"
        verbose_name_plural = "revisions"
        indexes = [models.Index(fields=["model_label", "object_id", "-at"])]

    def __str__(self) -> str:
        return f"{self.object_label or self.model_label} — {self.at:%d %b %Y, %H:%M}"


class Role(models.Model):
    """
    A role an administrator makes in the console: Office admin, Field
    officer, Validator, and whatever else the office needs.

    It says, screen by screen, what its holders may do -- ``permissions`` is
    ``{module slug: ["view", "create", "edit", "delete"]}`` -- or it is full
    access, which ranks as an administrator. Holding one is being in its
    group, which is kept in step with it here, so an account's groups stay
    the whole answer to "what may this person do".

    Deleting a role leaves its group, and so who held it, behind: with no
    role to read, the group grants nothing, and putting the role back from
    the trash gives everyone it had their access back as it was.
    """

    name = models.CharField(
        max_length=80, unique=True,
        help_text="What it is called on the staff account and at the top of the console.",
    )
    description = models.TextField(
        blank=True, help_text="Who it is for, in a sentence. Only staff see it.",
    )
    full_access = models.BooleanField(
        "full access", default=False,
        help_text="Everything the super admin can do: office work, the website, "
                  "staff accounts and roles. The screen-by-screen choices below are "
                  "then not needed.",
    )
    validator_panel = models.BooleanField(
        "opens on the validator panel", default=False,
        help_text="For carbon-credit validators and verifiers (Gold Standard, Verra): "
                  "the console opens on the programme's records and documents instead "
                  "of the office overview. Give the role View only.",
    )
    permissions = models.JSONField(default=dict, blank=True)
    group = models.OneToOneField(
        "auth.Group", on_delete=models.CASCADE, related_name="console_role",
        editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        from django.contrib.auth.models import Group

        if self.group_id is None:
            self.group, _ = Group.objects.get_or_create(name=self.name)
        elif self.group.name != self.name:
            self.group.name = self.name
            self.group.save(update_fields=["name"])
        super().save(*args, **kwargs)

    @property
    def holders(self) -> int:
        return self.group.user_set.count()

    @property
    def summary(self) -> str:
        """What it allows, in a few words, for the list."""
        if self.full_access:
            return "Full access"
        screens = len([slug for slug, actions in (self.permissions or {}).items() if actions])
        return f"{screens} screen{'' if screens == 1 else 's'}"


class StaffProfile(models.Model):
    """
    What a staff account keeps beyond Django's own: a phone number and a
    photograph, as the old panel's profile had. The photograph is private --
    it is a person's face -- and shown only to signed-in staff.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="console_profile",
    )
    phone = models.CharField(max_length=30, blank=True)
    photo = models.FileField(
        "photo", upload_to="staff/%Y/%m", blank=True,
        storage=private_storage, validators=[validate_photo],
    )

    def __str__(self) -> str:
        return f"Profile of {self.user}"

    @classmethod
    def of(cls, user) -> "StaffProfile":
        return cls.objects.get_or_create(user=user)[0]


class SentDraft(models.Model):
    """
    A new record's form that has arrived, by the key the phone gave it. On a
    weak signal a form can reach the server while the answer never gets back
    to the phone; sent again, its key is found here and it is not saved a
    second time -- a sale twice would take its stove from stock twice.
    """

    key = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    module = models.CharField(max_length=60)
    object_id = models.CharField(max_length=64)
    sent_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.module} {self.object_id}"
