"""
Console forms.

Every widget is given a class here rather than a ``style`` attribute, because
the console runs under the site's own Content-Security-Policy: no inline
styles, no inline scripts. A test enforces it.
"""

from __future__ import annotations

from django import forms

from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, SetPasswordForm

from . import roles

# Widget class -> the console class that styles it.
WIDGET_CLASSES = {
    forms.CheckboxInput: "cns-check",
    forms.CheckboxSelectMultiple: "cns-checklist",
    forms.RadioSelect: "cns-radiolist",
    forms.Select: "cns-select",
    forms.SelectMultiple: "cns-select cns-select--multi",
    forms.Textarea: "cns-textarea",
    forms.ClearableFileInput: "cns-file",
    forms.FileInput: "cns-file",
}
DEFAULT_WIDGET_CLASS = "cns-input"


def markup_fields(form: forms.BaseForm) -> frozenset[str]:
    """
    Which of this form's fields their own page renders as markup.

    The model says: it is the model that carries the property a template
    prints, so it is the model that knows whether the text comes out as
    markup or as words. Reading it here means an inline row, a custom form
    class and a generated one all agree without being told separately.
    """
    model = getattr(getattr(form, "_meta", None), "model", None)
    return frozenset(getattr(model, "MARKUP_FIELDS", ()))


def theme(form: forms.BaseForm) -> None:
    """Add the console's classes to every widget on a form, in place."""
    for name, field in form.fields.items():
        widget = field.widget
        css = DEFAULT_WIDGET_CLASS
        for widget_type, class_name in WIDGET_CLASSES.items():
            if isinstance(widget, widget_type):
                css = class_name
                break
        existing = widget.attrs.get("class", "")
        widget.attrs["class"] = f"{existing} {css}".strip()

        # A date field gets a calendar, and a time field a clock. Django
        # renders both as a plain text box, which is a format to guess at --
        # is 06/07 June or July? -- and nothing to pick from.
        #
        # Not the browser's own: Green Spark asked for the calendar the panel
        # they had before shows, which is flatpickr in Y-m-d with the month
        # as a dropdown. The browser's differs in every browser, puts the
        # fields in the machine's locale order, and cannot be styled, so the
        # one dark field on a dark form was a white box. These stay text
        # inputs -- which is what flatpickr wants, and what still works if
        # the script fails to load -- and carry the format in the placeholder
        # so a typed value is unambiguous either way.
        #
        # The widget's format is pinned to match: Django's own DateField
        # accepts these formats back without being told to.
        if isinstance(widget, forms.DateTimeInput):
            widget.format = "%Y-%m-%d %H:%M"
            widget.attrs["data-cns-pick"] = "datetime"
            widget.attrs.setdefault("placeholder", "yyyy-mm-dd hh:mm")
        elif isinstance(widget, forms.DateInput):
            widget.format = "%Y-%m-%d"
            widget.attrs["data-cns-pick"] = "date"
            widget.attrs.setdefault("placeholder", "yyyy-mm-dd")
        elif isinstance(widget, forms.TimeInput):
            widget.format = "%H:%M"
            widget.attrs["data-cns-pick"] = "time"
            widget.attrs.setdefault("placeholder", "hh:mm")

        if isinstance(widget, forms.Textarea):
            widget.attrs.setdefault("rows", 4)
            # The editor goes where the field's own page renders it as
            # markup, which the model it belongs to names in MARKUP_FIELDS.
            #
            # It used to go wherever the limited-HTML validator ran, which is
            # a different and much wider set: a dozen fields accept <strong>
            # and then have it escaped on the page, because their template
            # prints the text rather than a rendered _html property. An
            # editor given bold on one of those would have typed markup and
            # watched the angle brackets come out on the website.
            if name in markup_fields(form):
                widget.attrs["data-richtext"] = "true"
        # Select2 attaches to these. A plain <select> still works without it.
        if isinstance(widget, forms.Select) and not isinstance(
            widget, (forms.RadioSelect, forms.CheckboxSelectMultiple)
        ):
            widget.attrs.setdefault("data-enhance", "select")
        if field.required and not isinstance(widget, (forms.CheckboxInput, forms.RadioSelect)):
            widget.attrs.setdefault("required", "required")
        if form.errors.get(name):
            widget.attrs["aria-invalid"] = "true"


class ConsoleFormMixin:
    """Themes the form and exposes the fieldsets the template groups by."""

    fieldsets: tuple = ()

    @property
    def has_dates(self) -> bool:
        """
        Whether any of *this* form's fields wants the calendar.

        An inline row is its own form, so the screen asks each of them too:
        see ``wants()`` in views/crud.py, which is what the template reads.
        """
        return any(
            f.widget.attrs.get("data-cns-pick") for f in self.fields.values()
        )

    @property
    def has_richtext(self) -> bool:
        """
        Whether any of *this* form's fields wants the editor. It is a
        megabyte and a half, so a screen with none of these never fetches it.

        Same caveat: an inline row is its own form. See ``wants()``.
        """
        return any(
            f.widget.attrs.get("data-richtext") for f in self.fields.values()
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        theme(self)

    def grouped_fields(self):
        """
        [(heading, [BoundField, …]), …].

        With no fieldsets declared, everything lands in one unnamed group, so
        the template has a single code path.
        """
        if not self.fieldsets:
            return [("", list(self))]
        seen: set[str] = set()
        groups = []
        for heading, names in self.fieldsets:
            fields = [self[name] for name in names if name in self.fields]
            seen.update(name for name in names if name in self.fields)
            if fields:
                groups.append((heading, fields))
        rest = [bound for bound in self if bound.name not in seen]
        if rest:
            groups.append(("", rest))
        return groups


class ConsoleModelForm(ConsoleFormMixin, forms.ModelForm):
    """The base every module form uses."""


class ConsoleAuthenticationForm(ConsoleFormMixin, AuthenticationForm):
    """
    Sign-in for the console.

    A non-staff account is refused with the same message as a wrong password,
    so the form never reveals which addresses have accounts.

    "Remember me" keeps the session for CONSOLE_REMEMBER_SECONDS and lifts
    the idle sign-out; unticked, the session ends with the browser.
    """

    remember = forms.BooleanField(
        label="Remember me", required=False,
        help_text="Stay signed in on this device. Leave it unticked on a shared computer.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            {"autocomplete": "username", "autocapitalize": "none", "autofocus": "autofocus"}
        )
        self.fields["password"].widget.attrs["autocomplete"] = "current-password"

    def confirm_login_allowed(self, user):
        if not user.is_active or not user.is_staff:
            raise forms.ValidationError(
                self.error_messages["invalid_login"],
                code="invalid_login",
                params={"username": self.username_field.verbose_name},
            )


class ConsoleSetPasswordForm(ConsoleFormMixin, SetPasswordForm):
    """Used by an administrator to set someone else's password."""


class ConsolePasswordChangeForm(ConsoleFormMixin, PasswordChangeForm):
    """Changing your own password, which asks for the current one first."""


# --- Content ----------------------------------------------------------------

class ProjectForm(ConsoleModelForm):
    """
    A project is a long form, so it is grouped.

    The slug is not offered: it is the project's web address, and changing it
    silently breaks every link anyone has already shared.
    """

    class Meta:
        from apps.content.models import Project

        model = Project
        fields = (
            "title", "summary", "card_summary", "location", "stage", "stage_step",
            "feasibility",
            "show_on_website", "in_pipeline",
            "programme", "gs_id", "standard", "tags",
            "photo", "photo_has_large", "stock_photo",
            "proponent", "status_label", "status_note", "card_badge",
            "stove_detail",
            "sort_order", "grid_order", "reveal_delay", "card_links_to_programme",
        )

    fieldsets = (
        ("The project", ("title", "summary", "card_summary", "location", "stage")),
        ("Stage and feasibility", ("stage_step", "feasibility")),
        ("Where it shows", ("show_on_website", "in_pipeline")),
        ("Programme and standard", ("programme", "gs_id", "standard", "tags")),
        ("Photo", ("photo", "photo_has_large", "stock_photo")),
        ("Key details", ("proponent", "status_label", "status_note", "card_badge", "stove_detail")),
        ("Order and presentation", ("sort_order", "grid_order", "reveal_delay", "card_links_to_programme")),
    )


class ProgrammeForm(ConsoleModelForm):
    class Meta:
        from apps.content.models import Programme

        model = Programme
        fields = ("label", "stage", "summary", "priority", "show_on_website", "sort_order")

    fieldsets = (
        ("The programme", ("label", "stage", "summary")),
        ("On the website", ("priority", "show_on_website", "sort_order")),
    )


# --- Staff accounts ---------------------------------------------------------

User = get_user_model()

STAFF_FIELDS = ("username", "first_name", "last_name", "email", "is_active")


class StaffForm(ConsoleModelForm):
    """
    Edit a staff account.

    Role is a single choice rather than a free pick of groups: the console has
    exactly three roles and showing the raw group list invites a half-assigned
    account. ``is_staff`` is not offered either — every account the console
    creates is staff, which is what makes it able to sign in here.
    """

    role = forms.TypedChoiceField(
        label="Role",
        coerce=int,
        choices=[
            (roles.VIEWER, "Read only — can sign in and read, change nothing"),
            (roles.EDITOR, "Editor — change content, but not publish it"),
            (roles.PUBLISHER, "Publisher — change, publish and delete content"),
            (roles.ADMINISTRATOR, "Administrator — everything, plus staff accounts"),
        ],
        help_text="A new account starts read-only until someone gives it a role.",
    )

    class Meta:
        model = User
        fields = STAFF_FIELDS

    fieldsets = (
        ("Account", ("username", "email", "first_name", "last_name")),
        ("Access", ("role", "is_active")),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Django's own wording here is written for developers.
        self.fields["is_active"].label = "Can sign in"
        self.fields["is_active"].help_text = (
            "Turn this off when someone leaves. Keep the account rather than "
            "deleting it, so the activity log still shows who did what."
        )
        self.fields["username"].help_text = "What they type to sign in. Letters, digits and @ . + - _ only."
        self.fields["email"].label = "Email address"

        if self.instance.pk:
            self.fields["role"].initial = roles.rank_of(self.instance)
        else:
            self.fields["role"].initial = roles.VIEWER
        if self.instance.pk and self.instance.is_superuser:
            # A superuser's access is not ours to change from here.
            self.fields["role"].disabled = True
            self.fields["role"].help_text = (
                "This is a superuser account. Its access is set outside the console."
            )

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = True
        if commit:
            user.save()
            self.save_role(user)
        return user

    def save_role(self, user) -> None:
        """Put the account in exactly the group its role names, and no other."""
        if user.is_superuser:
            return
        from django.contrib.auth.models import Group

        wanted = self.cleaned_data.get("role", roles.VIEWER)
        names = [name for name, rank in roles.GROUP_RANKS.items() if rank == wanted]
        user.groups.remove(*Group.objects.filter(name__in=roles.GROUP_RANKS))
        if names:
            group, _ = Group.objects.get_or_create(name=names[0])
            user.groups.add(group)


class StaffCreateForm(StaffForm):
    """Creating an account, with its first password."""

    password1 = forms.CharField(
        label="Password", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=password_validation.password_validators_help_text_html,
    )
    password2 = forms.CharField(
        label="Password again", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    fieldsets = (
        ("Account", ("username", "email", "first_name", "last_name")),
        ("Password", ("password1", "password2")),
        ("Access", ("role", "is_active")),
    )

    def clean_password2(self):
        first = self.cleaned_data.get("password1")
        second = self.cleaned_data.get("password2")
        if first and second and first != second:
            raise forms.ValidationError("The two passwords do not match.")
        password_validation.validate_password(second, self.instance)
        return second

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password2"])
        user.is_staff = True
        if commit:
            user.save()
            self.save_role(user)
        return user
