"""
Console forms.

Every widget is given a class here rather than a ``style`` attribute, because
the console runs under the site's own Content-Security-Policy: no inline
styles, no inline scripts. A test enforces it.
"""

from __future__ import annotations

from django import forms

from django.core.exceptions import ValidationError
from django.utils.html import escape
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import (
    AuthenticationForm, PasswordChangeForm, PasswordResetForm, SetPasswordForm,
)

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


# What Django puts at the top of a list with nothing chosen.
DJANGO_BLANK = "---------"
BLANK_LABEL = "Choose…"


def friendly_blank(field: forms.Field) -> None:
    """
    "Choose…" instead of Django's row of dashes at the top of a list.

    The dashes are a developer's placeholder; on the New client form they
    sat under "Sex" looking like a field somebody forgot to fill in.
    """
    if isinstance(field, forms.ModelChoiceField):
        if field.empty_label == DJANGO_BLANK:
            field.empty_label = BLANK_LABEL
    elif isinstance(field, forms.ChoiceField) and not isinstance(field, forms.MultipleChoiceField):
        choices = list(field.choices)
        if choices and choices[0] == ("", DJANGO_BLANK):
            field.choices = [("", BLANK_LABEL)] + choices[1:]


class PrivateFileInput(forms.ClearableFileInput):
    """
    The file box for a file kept off the public web -- a survey's signed
    form, its photographs. Django's own links the current file to its URL,
    and a private file has none: asking for it raised, so a survey with a
    form attached could not be opened for editing at all. This names the
    file instead; the record's page has the download.
    """

    template_name = "console/widgets/private_file.html"

    # Filled in by the screen that shows the form, which knows the record:
    # where the file already here can be opened, and a small copy of it when
    # it is a photograph. See ModuleEditView.link_files.
    view_url = ""
    preview_url = ""
    hint = ""

    def is_initial(self, value):
        return bool(value and getattr(value, "name", None))

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context["widget"].update(
            view_url=self.view_url, preview_url=self.preview_url, hint=self.hint,
        )
        return context


def upload_rules(form: forms.BaseForm, name: str):
    """
    What a private file field takes, from its validators: the ``accept`` list
    for the file picker, the line the upload box shows, and the size a large
    photograph is made smaller to before it is sent (0 for none). None for a
    field with no such rule.
    """
    from django.conf import settings

    model = getattr(getattr(form, "_meta", None), "model", None)
    try:
        field = model._meta.get_field(name)
    except Exception:
        return None
    for validator in getattr(field, "validators", ()):
        accept = getattr(validator, "accept", "")
        if accept:
            limit = getattr(settings, validator.max_bytes_setting, 0) / 1024 / 1024
            return accept, f"{validator.kinds}, up to {limit:.0f} MB", getattr(validator, "shrink_to", 0)
    return None


def is_private(form: forms.BaseForm, name: str) -> bool:
    """Whether a field of this form stores its file in private storage."""
    from apps.website.storage import PrivateStorage

    model = getattr(getattr(form, "_meta", None), "model", None)
    if model is None:
        return False
    try:
        field = model._meta.get_field(name)
    except Exception:
        return False
    return isinstance(getattr(field, "storage", None), PrivateStorage)


def theme(form: forms.BaseForm, names=None) -> None:
    """
    Add the console's classes to every widget on a form, in place -- or to
    the fields named, for a form that adds some after it was built.
    """
    for name, field in form.fields.items():
        if names is not None and name not in names:
            continue
        friendly_blank(field)
        if isinstance(field.widget, forms.ClearableFileInput) and is_private(form, name):
            field.widget = PrivateFileInput(attrs=field.widget.attrs)
            # A new widget does not know its field is required, and would
            # offer to clear a file the row cannot be without.
            field.widget.is_required = field.required
            rules = upload_rules(form, name)
            if rules:
                field.widget.attrs["accept"], field.widget.hint, shrink_to = rules
                if shrink_to:
                    field.widget.attrs["data-cns-shrink"] = shrink_to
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

    def full_clean(self):
        """
        Mark the fields that failed, once the form has been checked.

        This used to be done while theming, which read ``form.errors`` and so
        validated the form inside ``__init__`` -- before a subclass had added
        its own fields or filled in a list's choices, which were then never
        checked at all.
        """
        super().full_clean()
        for name in self._errors or {}:
            if name in self.fields:
                self.fields[name].widget.attrs["aria-invalid"] = "true"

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


class ProfileForm(ConsoleModelForm):
    """Your own name and email, on your profile."""

    class Meta:
        model = get_user_model()
        fields = ("first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip()
        if email and get_user_model().objects.filter(email__iexact=email).exclude(
            pk=self.instance.pk
        ).exists():
            raise forms.ValidationError("Another account already uses this address.")
        return email


class StaffProfileForm(ConsoleModelForm):
    """Your phone number and photograph, on your profile."""

    class Meta:
        from .models import StaffProfile

        model = StaffProfile
        fields = ("phone", "photo")


class ConsolePasswordResetForm(ConsoleFormMixin, PasswordResetForm):
    """
    "Forgot your password?": the address a reset link goes to.

    Only an account that may sign in to the console is sent one, and the page
    after says the same whether or not the address has an account, so the
    form never reveals who works here.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].label = "Your email address"
        self.fields["email"].help_text = "The address on your console account."
        self.fields["email"].widget.attrs.update({"autocomplete": "email", "autofocus": "autofocus"})

    def get_users(self, email):
        return (user for user in super().get_users(email) if roles.may_sign_in(user))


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
        fields = ("label", "stage", "priority", "show_on_website", "sort_order")

    fieldsets = (
        ("The programme", ("label", "stage")),
        ("On the website", ("priority", "show_on_website", "sort_order")),
    )


# --- Page text ----------------------------------------------------------------

class PageWordsForm(ConsoleFormMixin, forms.Form):
    """
    Every piece of text on one page, each a field, grouped by the band of the
    page it sits in -- the page's own headings, in the page's own order.

    A field says what it was first written as once it has been changed, so
    putting the original back never needs a developer.
    """

    LONG = 90

    def __init__(self, rows, *args, **kwargs):
        from apps.content.page_text import seed_text

        forms.Form.__init__(self, *args, **kwargs)
        self.rows = {}
        groups: dict[str, list[str]] = {}
        for row in rows:
            name = f"w{row.pk}"
            self.rows[name] = row
            section, _, role = row.label.partition(" · ")
            original = seed_text(row.page, row.key)
            notes = []
            if row.rich:
                notes.append("You can use &lt;strong&gt;, &lt;em&gt;, &lt;mark&gt; and &lt;br&gt;.")
            if original is not None and original != row.text:
                notes.append(f"First written as: “{escape(original)}”")
            long = len(row.text) > self.LONG or "\n" in row.text or row.rich
            self.fields[name] = forms.CharField(
                label=(role or row.label)[:1].upper() + (role or row.label)[1:],
                initial=row.text,
                max_length=4000,
                widget=forms.Textarea(attrs={"rows": 3}) if long else forms.TextInput(),
                help_text=" ".join(notes),
            )
            groups.setdefault(section if role else "", []).append(name)
        self.fieldsets = tuple(groups.items())
        theme(self)

    def clean(self):
        cleaned = super().clean()
        for name, row in self.rows.items():
            if name not in cleaned:
                continue
            probe = type(row)(page=row.page, key=row.key, text=cleaned[name], rich=row.rich)
            try:
                probe.clean()
            except ValidationError as exc:
                for message in exc.message_dict.get("text", exc.messages):
                    self.add_error(name, message)
        return cleaned

    def changed_rows(self):
        """[(row, old words, new words)] for every field that was changed."""
        return [
            (row, row.text, self.cleaned_data[name])
            for name, row in self.rows.items()
            if self.cleaned_data.get(name) is not None and self.cleaned_data[name] != row.text
        ]


# --- Places -------------------------------------------------------------------

class ParentSelect(forms.Select):
    """
    A list whose options each say which row of another list they belong to,
    so console.js can narrow it: pick a division and only its districts are
    offered. Without the script every option is there and the form checks
    the pairing when it is saved.
    """

    def __init__(self, *args, parents=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.parents = parents or {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        parent = self.parents.get(str(getattr(value, "value", value)))
        if parent:
            option["attrs"]["data-parent"] = parent
        return option


class GroupParentSelect(forms.Select):
    """
    A grouped list narrowed by another: every option in a group belongs to
    the same parent row. Keyed by group rather than by value, because two
    upazilas can each have a union with the same name.
    """

    def __init__(self, *args, group_parents=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.group_parents = group_parents or {}

    def optgroups(self, name, value, attrs=None):
        groups = super().optgroups(name, value, attrs)
        for group_name, options, _index in groups:
            parent = self.group_parents.get(group_name)
            if parent:
                for option in options:
                    option["attrs"]["data-parent"] = parent
        return groups


def narrowed_by(form, child: str, parent: str, parents: dict) -> None:
    """Make ``child`` a list console.js narrows by the choice in ``parent``."""
    field = form.fields[child]
    attrs = dict(field.widget.attrs)
    attrs["data-cns-parent"] = parent
    widget = ParentSelect(attrs=attrs, parents=parents)
    widget.choices = field.widget.choices
    field.widget = widget


class RegionForm(ConsoleModelForm):
    """
    A region, and everything it sits in, on one form.

    Each of division, district and upazila is picked from the ones already
    here or typed in new, and a new one is added when the region is saved --
    so a region in a district nobody has entered yet is one form, not four.
    """

    new_division = forms.CharField(
        label="Or add a new division", required=False, max_length=120,
        help_text="Typed in, it is added and used instead of the choice above.",
    )
    new_district = forms.CharField(
        label="Or add a new district", required=False, max_length=120,
        help_text="Added under the division above.",
    )
    new_upazila = forms.CharField(
        label="Or add a new upazila", required=False, max_length=120,
        help_text="Added under the district above.",
    )

    class Meta:
        from apps.operations.models import Region

        model = Region
        fields = ("name", "division", "district", "upazila", "latitude", "longitude")

    fieldsets = (
        ("The region", ("name",)),
        ("Where it is", ("division", "new_division", "district", "new_district",
                         "upazila", "new_upazila")),
        ("On the map", ("latitude", "longitude")),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.operations.models import District, Upazila

        self.fields["name"].label = "Region name"
        self.fields["division"].help_text = "Pick one, or add a new one below."
        self.fields["district"].help_text = "Only the districts of the division chosen are offered."
        self.fields["upazila"].help_text = "Only the upazilas of the district chosen are offered."
        narrowed_by(self, "district", "division", {
            str(pk): str(parent) for pk, parent in District.objects.values_list("pk", "division_id")
        })
        narrowed_by(self, "upazila", "district", {
            str(pk): str(parent) for pk, parent in Upazila.objects.values_list("pk", "district_id")
        })

    def clean(self):
        data = super().clean()
        division = data.get("division")
        district = data.get("district")
        upazila = data.get("upazila")
        new_division = (data.get("new_division") or "").strip()
        new_district = (data.get("new_district") or "").strip()
        new_upazila = (data.get("new_upazila") or "").strip()

        # Work up from the most particular choice, so that picking an
        # upazila alone files the region under its district and division.
        if upazila and not new_upazila:
            if district and not new_district and upazila.district_id != district.pk:
                self.add_error("upazila", f"{upazila} is in {upazila.district}, not {district}.")
            district = district if new_district else upazila.district
        if district and not new_district:
            if division and not new_division and district.division_id != division.pk:
                self.add_error("district", f"{district} is in {district.division} division, not {division}.")
            division = division if new_division else district.division

        if new_upazila and not (district or new_district):
            self.add_error("new_upazila", "Choose or add the district it is in.")
        if new_district and not (division or new_division):
            self.add_error("new_district", "Choose or add the division it is in.")

        self.places = {
            "division": division, "district": district, "upazila": upazila,
            "new_division": new_division, "new_district": new_district,
            "new_upazila": new_upazila,
        }
        return data

    def save(self, commit=True):
        from apps.operations.models import District, Division, Upazila

        places = self.places
        region = super().save(commit=False)
        division, district, upazila = places["division"], places["district"], places["upazila"]
        if places["new_division"]:
            division = (
                Division.objects.filter(name__iexact=places["new_division"]).first()
                or Division.objects.create(name=places["new_division"])
            )
        if places["new_district"]:
            district = (
                District.objects.filter(division=division, name__iexact=places["new_district"]).first()
                or District.objects.create(division=division, name=places["new_district"])
            )
        if places["new_upazila"]:
            upazila = (
                Upazila.objects.filter(district=district, name__iexact=places["new_upazila"]).first()
                or Upazila.objects.create(district=district, division=division,
                                          name=places["new_upazila"])
            )
        region.division, region.district, region.upazila = division, district, upazila
        if commit:
            region.save()
        return region


class DistrictForm(ConsoleModelForm):
    class Meta:
        from apps.operations.models import District

        model = District
        fields = ("name", "division")


class UpazilaForm(ConsoleModelForm):
    """An upazila under its district; its division follows the district's."""

    class Meta:
        from apps.operations.models import Upazila

        model = Upazila
        fields = ("name", "district")

    def save(self, commit=True):
        upazila = super().save(commit=False)
        upazila.division_id = upazila.district.division_id
        if commit:
            upazila.save()
        return upazila


class UnionForm(ConsoleModelForm):
    """A union under its upazila. The upazila list says which district each is in."""

    class Meta:
        from apps.operations.models import Union

        model = Union
        fields = ("name", "upazila")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields["upazila"]
        field.queryset = field.queryset.select_related("district").order_by("district__name", "name")
        field.label_from_instance = lambda upazila: f"{upazila.name} ({upazila.district.name})"


class VillageForm(ConsoleModelForm):
    """A village under its union. The union list says which upazila each is in."""

    class Meta:
        from apps.operations.models import Village

        model = Village
        fields = ("name", "union")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields["union"]
        field.queryset = field.queryset.select_related("upazila").order_by("upazila__name", "name")
        field.label_from_instance = lambda union: f"{union.name} ({union.upazila.name})"


OUTSIDE_THE_LIST = "Recorded before, not in the list"


class UpazilaPickForm(ConsoleModelForm):
    """
    For a record that names its upazila and union in words -- a client, a
    survey -- which is how the old panel's records came. The words are
    kept, so nothing imported has to change, but the form offers the
    upazilas and unions that are in the database instead of an empty box to
    type in: upazilas by district, unions by upazila, and the union list
    narrows to the upazila chosen. A name that is not in the list (an
    imported one, say) stays selected.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "union" in self.fields:
            self.pick_union()
        if "village" in self.fields:
            self.pick_village()
        if "upazila" not in self.fields:
            return
        from apps.operations.models import Upazila

        model_field = self.fields["upazila"]
        current = self.initial.get("upazila") or ""
        grouped: dict[str, list] = {}
        known = set()
        for name, district in Upazila.objects.order_by(
            "district__name", "name",
        ).values_list("name", "district__name"):
            grouped.setdefault(district, []).append((name, name))
            known.add(name)
        choices = [("", BLANK_LABEL)] + list(grouped.items())
        if current and current not in known:
            choices.append((OUTSIDE_THE_LIST, [(current, current)]))
        self.fields["upazila"] = forms.ChoiceField(
            label=model_field.label, required=False, choices=choices,
            help_text="Upazilas are added on the Regions page.",
        )
        theme(self, names={"upazila"})

    def pick_union(self):
        from apps.operations.models import Union

        model_field = self.fields["union"]
        current = self.initial.get("union") or ""
        grouped: dict[str, list] = {}
        parents: dict[str, str] = {}
        known = set()
        for name, upazila, district in Union.objects.order_by(
            "upazila__district__name", "upazila__name", "name",
        ).values_list("name", "upazila__name", "upazila__district__name"):
            label = f"{upazila} ({district})"
            grouped.setdefault(label, []).append((name, name))
            parents[label] = upazila
            known.add(name)
        choices = [("", BLANK_LABEL)] + list(grouped.items())
        if current and current not in known:
            choices.append((OUTSIDE_THE_LIST, [(current, current)]))
        attrs = {"data-cns-parent": "upazila"} if "upazila" in self.fields else {}
        self.fields["union"] = forms.ChoiceField(
            label=model_field.label, required=False, choices=choices,
            widget=GroupParentSelect(attrs=attrs, group_parents=parents),
            help_text="Unions are added on the Regions page. Once an upazila is "
                      "chosen, only its unions are offered.",
        )
        theme(self, names={"union"})

    def pick_village(self):
        from apps.operations.models import Village

        model_field = self.fields["village"]
        current = self.initial.get("village") or ""
        grouped: dict[str, list] = {}
        parents: dict[str, str] = {}
        known = set()
        for name, union, upazila in Village.objects.order_by(
            "union__upazila__name", "union__name", "name",
        ).values_list("name", "union__name", "union__upazila__name"):
            label = f"{union} ({upazila})"
            grouped.setdefault(label, []).append((name, name))
            parents[label] = union
            known.add(name)
        choices = [("", BLANK_LABEL)] + list(grouped.items())
        if current and current not in known:
            choices.append((OUTSIDE_THE_LIST, [(current, current)]))
        attrs = {"data-cns-parent": "union"} if "union" in self.fields else {}
        self.fields["village"] = forms.ChoiceField(
            label=model_field.label, required=False, choices=choices,
            widget=GroupParentSelect(attrs=attrs, group_parents=parents),
            help_text="Villages are added on the Regions page. Once a union is "
                      "chosen, only its villages are offered.",
        )
        theme(self, names={"village"})


# --- Roles ------------------------------------------------------------------

# Screens a role cannot hand out: whoever can change accounts or roles can
# make themselves anything, so that stays with full access.
NOT_IN_ROLES = ("staff", "roles")


class RoleForm(ConsoleModelForm):
    """
    A role: its name, and screen by screen what its holders may do.

    One row of tick-boxes per screen in the menu, in the menu's order and
    its two halves, so the form reads like the console it gives access to.
    """

    class Meta:
        from .models import Role

        model = Role
        fields = ("name", "description", "full_access", "validator_panel")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .registry import registry

        held = self.instance.permissions or {}
        halves: dict[str, list[str]] = {registry.OFFICE_WORK: [], registry.WEBSITE_CONTROL: []}
        added = set()
        order = {name: index for index, name in enumerate(registry.GROUP_ORDER)}
        modules = sorted(
            (m for m in registry.all() if m.slug not in NOT_IN_ROLES),
            key=lambda m: order.get(m.group, len(order)),
        )
        for module in modules:
            name = f"can__{module.slug}"
            actions = module.actions()
            self.fields[name] = forms.MultipleChoiceField(
                label=module.label_plural,
                required=False,
                choices=[(action, roles.ACTION_LABELS[action]) for action in actions],
                widget=forms.CheckboxSelectMultiple,
                initial=[action for action in held.get(module.slug, ()) if action in actions],
                help_text=module.group if module.group != module.label_plural else "",
            )
            self.fields[name].widget.attrs["class"] = "cns-perms"
            halves[registry.category_of(module.group)].append(name)
            added.add(name)
        theme(self, names=added)
        self.fieldsets = (
            ("The role", ("name", "description", "full_access", "validator_panel")),
            (registry.OFFICE_WORK, tuple(halves[registry.OFFICE_WORK])),
            (registry.WEBSITE_CONTROL, tuple(halves[registry.WEBSITE_CONTROL])),
        )

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if name in roles.GROUP_RANKS:
            raise forms.ValidationError(
                f"“{name}” is one of the built-in website ranks. Call this role something else."
            )
        return name

    def save(self, commit=True):
        role = super().save(commit=False)
        role.permissions = {
            name[len("can__"):]: list(values)
            for name, values in self.cleaned_data.items()
            if name.startswith("can__") and values
        }
        if commit:
            role.save()
        return role


# --- Staff accounts ---------------------------------------------------------

User = get_user_model()

STAFF_FIELDS = ("username", "first_name", "last_name", "email", "is_active")


RANK_CHOICES = (
    (str(roles.EDITOR), "Editor — change website content, but not publish it"),
    (str(roles.PUBLISHER), "Publisher — change, publish and delete website content"),
    (str(roles.ADMINISTRATOR), "Administrator — everything, plus staff accounts and roles"),
)
READ_ONLY = (str(roles.VIEWER), "Read only — can sign in, changes nothing")
ROLE_PREFIX = "role-"


def role_choices():
    """
    Every role an account can be given: the ones made in the console first --
    Office admin, Field officer, Validator and any others -- then the
    website's three built-in ranks.
    """
    from .models import Role

    made = [
        (f"{ROLE_PREFIX}{role.pk}",
         f"{role.name} — {role.description}" if role.description else role.name)
        for role in Role.objects.order_by("name")
    ]
    out = [READ_ONLY]
    if made:
        out.append(("Roles", made))
    out.append(("Website ranks", list(RANK_CHOICES)))
    return out


class StaffForm(ConsoleModelForm):
    """
    Edit a staff account.

    Role is a single choice rather than a free pick of groups: an account has
    one role, and showing the raw group list invites a half-assigned account.
    ``is_staff`` is not offered either — every account the console creates is
    staff, which is what makes it able to sign in here.
    """

    role = forms.ChoiceField(
        label="Role",
        choices=(READ_ONLY,),
        help_text="A new account starts read-only until someone gives it a role. "
                  "Roles are made and changed under The Team › Roles.",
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
        from .models import Role

        self.fields["role"].choices = role_choices()

        # Django's own wording here is written for developers.
        self.fields["is_active"].label = "Can sign in"
        self.fields["is_active"].help_text = (
            "Turn this off when someone leaves. Keep the account rather than "
            "deleting it, so the activity log still shows who did what."
        )
        self.fields["username"].help_text = "What they type to sign in. Letters, digits and @ . + - _ only."
        self.fields["email"].label = "Email address"

        initial = READ_ONLY[0]
        if self.instance.pk:
            held = Role.objects.filter(group__user=self.instance).order_by("name").first()
            if held is not None:
                initial = f"{ROLE_PREFIX}{held.pk}"
            else:
                names = set(self.instance.groups.values_list("name", flat=True))
                rank = max((roles.GROUP_RANKS[n] for n in names if n in roles.GROUP_RANKS),
                           default=roles.VIEWER)
                initial = str(rank)
        self.fields["role"].initial = initial
        if self.instance.pk and self.instance.is_superuser:
            # A superuser's access is not ours to change from here.
            self.fields["role"].disabled = True
            self.fields["role"].help_text = (
                "This is the super admin account. Its access is set outside the console."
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

        from .models import Role

        wanted = self.cleaned_data.get("role") or READ_ONLY[0]
        user.groups.remove(*Group.objects.filter(name__in=roles.GROUP_RANKS))
        user.groups.remove(*Group.objects.filter(console_role__isnull=False))
        if wanted.startswith(ROLE_PREFIX):
            role = Role.objects.filter(pk=wanted[len(ROLE_PREFIX):]).first()
            if role is not None:
                user.groups.add(role.group)
        else:
            names = [name for name, rank in roles.GROUP_RANKS.items() if str(rank) == wanted]
            if names:
                group, _ = Group.objects.get_or_create(name=names[0])
                user.groups.add(group)
        roles.forget(user)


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
