"""
The module registry.

A console module is one model made editable: its list columns, its search
fields, its filters, who may change it and what inline rows hang off it. The
plan calls for roughly 38 content models, most of them short ordered lists of
icon / title / text, so they are described here as data and rendered by one set
of views and templates rather than 38 hand-written screens.

Register a module in modules.py and it gets a list with search, filters,
sorting and pagination, a create and an edit form, inline rows with drag
ordering, a delete confirmation, a publish switch, an entry in the navigation
and a line in the activity log on every write.

Nothing in here builds HTML. A column resolves to a ``Cell`` carrying a kind
and a value; the template decides the markup. That keeps the panel's markup in
templates, where the CSP tests can see it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from django.db import models
from django.urls import reverse
from django.utils import formats, timezone

from . import roles


# --- Cells ------------------------------------------------------------------

@dataclass(frozen=True)
class Cell:
    """One rendered table cell: a kind the template knows, and a value."""
    kind: str
    text: str = ""
    truthy: bool = False
    value: object = None


@dataclass(frozen=True)
class Column:
    """One column of a module's list."""
    name: str
    label: str = ""
    kind: str = "text"       # text | bool | date | datetime | number | badge | email | muted
    sortable: bool = True
    link: bool = False       # this cell links to the row's edit page
    align: str = ""          # "" | center | end
    truncate: int = 0        # characters before an ellipsis; 0 means no limit
    # How the cell is set, so each column of a long list reads differently:
    # title | place | region | phone | tag | date | due | status. "" is plain.
    style: str = ""

    @property
    def heading(self) -> str:
        if self.label:
            return self.label
        return self.name.replace("_", " ").replace("__", " ").capitalize()

    @property
    def sort_key(self) -> str:
        return self.name.replace("__", "__")


# --- Filters ----------------------------------------------------------------

@dataclass(frozen=True)
class Filter:
    """A dropdown above a module's list."""
    name: str
    label: str = ""
    # ((value, label), …), or a callable returning that. A callable is how a
    # filter lists rows from the database: modules are built when the process
    # starts, long before a query is safe.
    choices: object = ()
    kind: str = "choice"     # choice | bool | daterange
    lookup: str = ""         # ORM lookup; defaults to name

    @property
    def heading(self) -> str:
        return self.label or self.name.replace("_", " ").capitalize()

    @property
    def orm(self) -> str:
        return self.lookup or self.name

    def resolved_choices(self) -> list[tuple[str, str]]:
        raw = self.choices() if callable(self.choices) else self.choices
        return [(str(value), str(label)) for value, label in raw]

    @property
    def range_names(self) -> tuple[str, str]:
        """A date range's two query parameters: NAME_from and NAME_to."""
        return f"{self.name}_from", f"{self.name}_to"

    def range_conditions(self, query) -> dict[str, tuple[str, dict]]:
        """
        {parameter: (raw value, {lookup: date})} for whichever ends of a date
        range were given and are dates. Anything else is ignored, as a bad
        choice is.
        """
        out: dict[str, tuple[str, dict]] = {}
        for name, op in zip(self.range_names, ("gte", "lte")):
            raw = (query.get(name) or "").strip()
            try:
                day = date.fromisoformat(raw) if raw else None
            except ValueError:
                day = None
            if day is not None:
                out[name] = (raw, {f"{self.orm}__{op}": day})
        return out

    def options(self) -> list[tuple[str, str]]:
        if self.kind == "bool":
            return [("1", "Yes"), ("0", "No")]
        return self.resolved_choices()

    def condition(self, raw: str):
        """A Q-ready {lookup: value} dict, or None when the value is no good."""
        if self.kind == "bool":
            if raw not in {"0", "1"}:
                return None
            return {self.orm: raw == "1"}
        if raw not in {value for value, _ in self.resolved_choices()}:
            return None
        return {self.orm: raw}


# --- Inlines ----------------------------------------------------------------

@dataclass(frozen=True)
class Inline:
    """Child rows edited on the parent's form (project paragraphs, agenda items)."""
    model: type
    label: str = ""
    label_plural: str = ""
    fields: tuple[str, ...] = ()
    fk_name: str = ""
    extra: int = 1
    order_field: str = ""    # when set, rows can be dragged
    can_delete: bool = True
    max_num: int | None = None   # at most this many rows, when set

    @property
    def heading(self) -> str:
        return self.label_plural or self.label or self.model._meta.verbose_name_plural.capitalize()

    @property
    def item_label(self) -> str:
        """What one of these is called, for the heading on a single row."""
        return (self.label or str(self.model._meta.verbose_name)).capitalize()

    @property
    def prefix(self) -> str:
        return self.model._meta.model_name


# --- Modules ----------------------------------------------------------------

@dataclass
class Module:
    slug: str
    model: type
    label: str = ""
    label_plural: str = ""
    group: str = "Content"
    icon: str = "page"
    blurb: str = ""

    columns: tuple[Column, ...] = ()
    search_fields: tuple[str, ...] = ()
    filters: tuple[Filter, ...] = ()
    ordering: tuple[str, ...] = ("-pk",)
    select_related: tuple[str, ...] = ()
    # For a column that reads rows hanging off each record -- a product's
    # photographs, say. Without it the list asks once per row.
    prefetch_related: tuple[str, ...] = ()
    # Counts and sums the database can work out while it fetches the page,
    # rather than the list asking again for every row it draws.
    annotations: tuple[tuple[str, object], ...] = ()

    form_class: type | None = None
    create_form_class: type | None = None   # when creating needs a different form
    # The class a form generated from ``fields``/``fieldsets`` is built on,
    # for a module that wants one thing changed and the rest generated.
    form_base: type | None = None
    # Either a flat tuple of field names, or the same names grouped into
    # headed blocks as ((heading, (field, …)), …). A module with twenty fields
    # on it -- a page singleton, typically -- declares the groups and gets both
    # the form's layout and its field list from them.
    fields: tuple[str, ...] | None = None
    fieldsets: tuple = ()
    inlines: tuple[Inline, ...] = ()

    readonly: bool = False    # list and read, never write (enquiries, activity)
    # Fields staff may write on a record that is otherwise read-only: the
    # reply to a piece of feedback, an internal note on an enquiry. They are
    # a small form on the detail screen rather than the edit form, so a
    # visitor's own words stay unwritable by construction.
    staff_fields: tuple[str, ...] = ()
    can_create: bool = True
    can_delete: bool = True
    # A record there is only ever one of: the sidebar opens its form directly
    # instead of a list with a single row in it.
    singleton: bool = False

    publish_field: str = ""   # a BooleanField; shows a publish switch
    publish_text: str = "Publish"
    unpublish_text: str = "Unpublish"
    publish_done: str = "is now published"
    unpublish_done: str = "is now hidden"
    order_field: str = ""     # an IntegerField; enables drag ordering
    per_page: int = 0

    view_rank: int = roles.VIEWER
    edit_rank: int = roles.EDITOR

    # Which pages of the website this content appears on, by the page
    # names in apps/website/pages.py. It drives the per-page screen:
    # "go to Home page and see everything on it", which is how Green
    # Spark think about the site, rather than knowing that the hero is a
    # HomePage row and the counters are something else.
    pages: tuple[str, ...] = ()
    # Where on those pages, when that is a band that can be switched off:
    # "page.band key", as Section rows name them. Left empty, the module is
    # on the site whenever one of its pages is. See onsite.py.
    bands: tuple[str, ...] = ()
    delete_rank: int = roles.PUBLISHER

    # A list that lives on another module's page instead of in the menu.
    # Divisions, districts and upazilas are all on the Regions page, so their
    # forms go back there when saved or cancelled, their breadcrumb names it,
    # and the menu lights Regions while one of them is open.
    nav_parent: str = ""

    # Field officers fill these in where the signal comes and goes: a new
    # one can be saved as a draft on the phone and sent later (drafts.js).
    # The field named here is what the list of drafts calls each one.
    drafts: str = ""

    extra: dict = field(default_factory=dict)

    # --- names ---

    # Query-string names the list views already use for themselves.
    RESERVED_PARAMS = {"page", "q", "sort", "dir"}

    def __post_init__(self):
        meta = self.model._meta
        self.label = self.label or str(meta.verbose_name).capitalize()
        self.label_plural = self.label_plural or str(meta.verbose_name_plural).capitalize()

        clashes = sorted({f.name for f in self.filters} & self.RESERVED_PARAMS)
        if clashes:
            raise ValueError(
                f"console module {self.slug!r}: filter name(s) {clashes} are already "
                "used by the list itself (paging, search and sorting). "
                "Name the filter something else, e.g. 'on_page' instead of 'page'."
            )

    @property
    def model_label(self) -> str:
        return self.model._meta.label_lower

    @property
    def form_fields(self) -> tuple[str, ...]:
        """Every field the form edits, whether declared flat or in groups."""
        if self.fields:
            return tuple(self.fields)
        return tuple(name for _, group in self.fieldsets for name in group)

    # --- capability, given a user ---

    # Each of these asks two things: whether the account's rank reaches the
    # module's, and whether a role made in the console allows it. Either is
    # enough. A Field officer has no rank at all and may still create a
    # client, because their role says so.

    def may_view(self, user) -> bool:
        return roles.has_rank(user, self.view_rank) or roles.allows(user, self.slug, roles.VIEW)

    def may_edit(self, user) -> bool:
        return not self.readonly and (
            roles.has_rank(user, self.edit_rank) or roles.allows(user, self.slug, roles.EDIT)
        )

    def may_create(self, user) -> bool:
        # Not "may edit": a Field officer adds clients and may not change the
        # ones already there.
        return self.can_create and not self.readonly and (
            roles.has_rank(user, self.edit_rank) or roles.allows(user, self.slug, roles.CREATE)
        )

    def may_delete(self, user) -> bool:
        return (
            self.can_delete
            and not self.readonly
            and (
                roles.has_rank(user, self.delete_rank)
                or roles.allows(user, self.slug, roles.DELETE)
            )
        )

    def actions(self) -> tuple[str, ...]:
        """What a role can be allowed to do here, for the role form."""
        out = [roles.VIEW]
        if self.can_create and not self.readonly and not self.singleton:
            out.append(roles.CREATE)
        if not self.readonly or self.staff_fields or self.publish_field:
            out.append(roles.EDIT)
        if self.can_delete and not self.readonly and not self.singleton:
            out.append(roles.DELETE)
        return tuple(out)

    def may_annotate(self, user) -> bool:
        """
        Whether this user may write the staff fields.

        Like the publish switch, this is not the edit form: a module can be
        read-only and still take a reply.
        """
        return bool(self.staff_fields) and (
            roles.has_rank(user, self.edit_rank) or roles.allows(user, self.slug, roles.EDIT)
        )

    def may_publish(self, user) -> bool:
        """
        The publish switch is not the edit form.

        A module can be read-only and still carry one switch — an enquiry is
        never edited, but it does get marked answered.
        """
        return bool(self.publish_field) and (
            roles.has_rank(user, self.edit_rank) or roles.allows(user, self.slug, roles.EDIT)
        )

    def publish_label(self, obj) -> str:
        """What the switch says for this row."""
        if not self.publish_field:
            return ""
        return self.unpublish_text if getattr(obj, self.publish_field, False) else self.publish_text

    # --- urls ---

    def url(self) -> str:
        return reverse("console:list", args=[self.slug])

    def create_url(self) -> str:
        return reverse("console:create", args=[self.slug])

    def edit_url(self, pk) -> str:
        return reverse("console:edit", args=[self.slug, pk])

    def view_url(self, pk) -> str:
        return reverse("console:detail", args=[self.slug, pk])

    def delete_url(self, pk) -> str:
        return reverse("console:delete", args=[self.slug, pk])

    def note_url(self, pk) -> str:
        return reverse("console:note", args=[self.slug, pk])

    def export_url(self) -> str:
        return reverse("console:export", args=[self.slug])

    def file_url(self, pk, field: str) -> str:
        return reverse("console:file", args=[self.slug, pk, field])

    def row_url(self, pk, user=None) -> str:
        """
        Where a row's own link goes: the form, or the read-only page -- the
        read-only page also for somebody who may read this but not change it.
        """
        if self.readonly or (user is not None and not self.may_edit(user)):
            return self.view_url(pk)
        return self.edit_url(pk)

    @property
    def home(self) -> "Module":
        """The module whose page this one lives on: its parent, or itself."""
        if self.nav_parent:
            return registry.get(self.nav_parent) or self
        return self

    # --- data ---

    def queryset(self):
        qs = self.model._default_manager.all()
        if self.select_related:
            qs = qs.select_related(*self.select_related)
        if self.prefetch_related:
            qs = qs.prefetch_related(*self.prefetch_related)
        if self.annotations:
            qs = qs.annotate(**dict(self.annotations))
        return qs

    def sortable_names(self) -> set[str]:
        return {column.name for column in self.columns if column.sortable}

    def cell(self, obj, column: Column) -> Cell:
        value = resolve(obj, column.name)

        if column.kind == "bool":
            return Cell("bool", "Yes" if value else "No", bool(value), value)

        display = display_value(obj, column.name, value)
        if column.truncate and len(display) > column.truncate:
            display = display[: column.truncate].rstrip() + "…"
        return Cell(column.kind, display, bool(value), value)

    def row(self, obj) -> list[Cell]:
        return [self.cell(obj, column) for column in self.columns]


def resolve(obj, name: str):
    """
    Read ``name`` off ``obj``, following ``__`` across relations and calling
    anything callable. A missing or null link gives None rather than raising.

    A related manager is left alone: it is callable, but calling it is not
    what a column naming the other side of a foreign key means -- the manager
    is what ``display_value`` counts. (Calling it raises, which is how this
    was found.)
    """
    current = obj
    for part in name.split("__"):
        if current is None:
            return None
        current = getattr(current, part, None)
        if callable(current) and not isinstance(current, models.Manager):
            current = current()
    return current


EMPTY = "—"


def display_value(obj, name: str, value) -> str:
    """
    The text a cell shows.

    Honours a field's ``choices``, renders dates the way the rest of the site
    does, and shows one em dash for anything empty, so a column never has a
    blank cell that could be read as a missing column.
    """
    if "__" not in name:
        getter = getattr(obj, f"get_{name}_display", None)
        if callable(getter):
            # A blank choice gives back the blank value; show the dash instead.
            return str(getter()) or EMPTY
    if value is None or value == "":
        return EMPTY
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, datetime):
        local = timezone.localtime(value) if timezone.is_aware(value) else value
        return formats.date_format(local, "j M Y, H:i")
    if isinstance(value, date):
        return formats.date_format(value, "j M Y")
    if isinstance(value, models.Model):
        return str(value)
    if isinstance(value, models.Manager):
        return str(value.count())
    return str(value)


# --- The registry itself ----------------------------------------------------

class Registry:
    """Every registered module, in registration order."""

    # The order groups appear in the sidebar. Anything else is appended.
    GROUP_ORDER = (
        # Office work first: the programme's own records -- Client, Survey,
        # Product, Sales and Region, the order the panel Green Spark had
        # before used -- then the staff. Then website control: the words of
        # every page, then the site's records in the order its menu shows
        # them (Home, What we do and Projects, Events and News, About us and
        # Gallery), what visitors send through it, and its settings. Web, the page list, comes last of
        # all, in the template.
        "Clients", "Survey", "Product", "Sales", "Region", "The Team",
        "Page text", "Home page", "Projects", "Events", "News", "About us",
        "Gallery", "FAQ", "Privacy policy", "Messages", "Settings",
    )

    # The two halves of the menu Green Spark asked for: the office's own work
    # -- the programme's records and the staff -- and everything to do with
    # the website, including the enquiries and feedback its forms send in. A
    # group not named here is website control, which is what anything new in
    # this panel has so far turned out to be.
    OFFICE_WORK = "Office work"
    WEBSITE_CONTROL = "Website control"
    OFFICE_GROUPS = ("Clients", "Survey", "Product", "Sales", "Region", "The Team")

    @classmethod
    def category_of(cls, group: str) -> str:
        return cls.OFFICE_WORK if group in cls.OFFICE_GROUPS else cls.WEBSITE_CONTROL

    def __init__(self):
        self._modules: dict[str, Module] = {}

    def register(self, module: Module) -> Module:
        if module.slug in self._modules:
            raise ValueError(f"console module {module.slug!r} is already registered")
        self._modules[module.slug] = module
        return module

    def get(self, slug: str) -> Module | None:
        return self._modules.get(slug)

    def all(self) -> list[Module]:
        return list(self._modules.values())

    def slugs(self) -> list[str]:
        return list(self._modules)

    # The icon on each collapsible group in the sidebar. A group with no entry
    # here falls back to the first of its modules, so adding a group never
    # leaves a hole in the menu.
    GROUP_ICONS = {
        "Home page": "dashboard",
        "About us": "people",
        "Projects": "layers",
        "Events": "calendar",
        "Gallery": "image",
        "FAQ": "page",
        "Privacy policy": "page",
        "Messages": "inbox",
        "News": "page",
        "Clients": "people",
        "Survey": "clipboard",
        "Product": "box",
        "Sales": "cart",
        "Region": "layers",
        "Settings": "settings",
        "The Team": "people",
    }

    def for_page(self, user, page_name: str) -> list["Module"]:
        """Everything this user may edit that shows up on one page."""
        return [
            m for m in self._modules.values()
            if page_name in m.pages and m.may_view(user)
        ]

    def nav(self, user, current=None, creating: bool = False,
            path: str = "", role: str = "") -> list[dict]:
        """
        The sidebar: groups in GROUP_ORDER, each holding what this user may do.

        Every list is two entries, the way the panel Green Spark had before
        had them -- the list itself, and "Create X" -- because adding one is
        the other half of what a menu is for and going via the list to reach
        the button is a step for nothing. A record there is only one of has no
        list and no create: it is the one entry that opens its form.

        Each group carries its icon and whether it holds the screen being
        looked at, so the template can open that one and leave the rest shut.
        """
        # Everything this user may open, grouped by the part of the website it
        # belongs to. Green Spark asked for the lists themselves in the menu --
        # Gallery with Albums and Photographs under it, and the same for
        # Projects, Events and the FAQ -- rather than having to go in through a
        # page to reach them. The Web menu above stays what it says it is: a
        # page, its settings and its bands.
        visible = [
            m for m in self._modules.values() if m.may_view(user) and not m.nav_parent
        ]
        groups: dict[str, list[Module]] = {}
        for module in visible:
            groups.setdefault(module.group, []).append(module)

        current_slug = getattr(current, "slug", None)
        if getattr(current, "nav_parent", ""):
            # A district open on its own: it lives on the Regions page.
            current_slug, creating = current.nav_parent, False
        ordered = [name for name in self.GROUP_ORDER if name in groups]
        ordered += [name for name in groups if name not in self.GROUP_ORDER]
        built = [
            {
                "name": name,
                "items": self.entries(groups[name], user, current_slug, creating),
                "modules": groups[name],
                "icon": self.GROUP_ICONS.get(name) or groups[name][0].icon,
                "has_current": any(m.slug == current_slug for m in groups[name]),
                "category": self.category_of(name),
            }
            for name in ordered
        ]
        self.add_trash(built, user, path)
        self.add_maps(built, path)
        self.add_role_lists(built, path, role)
        self.mark_offsite(built)
        return built

    @classmethod
    def mark_offsite(cls, groups: list[dict]) -> None:
        """
        Flag the website-control entries whose content is not on the website
        now, for the sidebar's "not on the website" mark.
        """
        from .onsite import not_on_site

        modules = [
            module for group in groups if group["category"] == cls.WEBSITE_CONTROL
            for module in group["modules"]
        ]
        offsite = not_on_site(modules)
        for group in groups:
            for item in group["items"]:
                item["offsite"] = item.get("slug") in offsite and item.get("icon") != "plus"

    @staticmethod
    def add_maps(groups: list[dict], path: str) -> None:
        """
        "Client map view" and the others, under their lists, as the old panel
        had them. Not modules of their own: a map is another way of looking
        at the same records, so it goes wherever its list goes.
        """
        for group in groups:
            for module in group["modules"]:
                config = module.extra.get("map")
                if not config:
                    continue
                url = reverse("console:map", args=[module.slug])
                here = path == url
                if here:
                    for item in group["items"]:
                        item["is_current"] = False
                    group["has_current"] = True
                group["items"].append({
                    "label": config["label"], "url": url, "icon": "map",
                    "slug": module.slug, "is_current": here,
                })

    @staticmethod
    def add_role_lists(groups: list[dict], path: str, role: str) -> None:
        """
        "Manager list", "Supervisor list" and one for each other role, under
        the staff list, as the old panel had a list for each kind of account.
        Each is the staff list filtered to that role.
        """
        from .models import Role

        for group in groups:
            staff = next((m for m in group["modules"] if m.slug == "staff"), None)
            if staff is None:
                continue
            url = staff.url()
            items = [
                {
                    "label": f"{name} list", "url": f"{url}?role={pk}", "icon": "people",
                    "slug": staff.slug, "is_current": path == url and role == str(pk),
                }
                for pk, name in Role.objects.order_by("name").values_list("group_id", "name")
            ]
            if any(item["is_current"] for item in items):
                for item in group["items"]:
                    item["is_current"] = False
            after = max(
                (n for n, item in enumerate(group["items"]) if item.get("slug") == staff.slug),
                default=len(group["items"]) - 1,
            ) + 1
            group["items"][after:after] = items

    @staticmethod
    def add_trash(groups: list[dict], user, path: str) -> None:
        """
        Put Trash at the foot of Settings.

        It belongs with the settings rather than above the menus: it is not a
        place anybody works, it is where a mistake goes, and Green Spark asked
        for it there. It is not a module -- there is no Trash record to list --
        so it is added here rather than registered, and only for the people
        who can act on it: a publisher restores, an administrator empties.
        """
        if not roles.has_rank(user, roles.PUBLISHER):
            return
        url = reverse("console:trash")
        entry = {
            "label": "Trash", "url": url, "icon": "trash",
            "slug": "trash", "is_current": path == url,
        }
        for group in groups:
            if group["name"] == "Settings":
                group["items"].append(entry)
                group["has_current"] = group["has_current"] or entry["is_current"]
                return
        # No Settings group for this user -- a publisher who may see nothing
        # in it still needs the way back to a deleted record.
        groups.append({
            "name": "Settings", "items": [entry], "modules": [],
            "icon": "settings", "has_current": entry["is_current"],
            "category": Registry.category_of("Settings"),
        })

    @staticmethod
    def entries(modules, user, current_slug, creating: bool) -> list[dict]:
        """One group's links: each list, and the "create" beside it."""
        out: list[dict] = []
        for module in modules:
            here = module.slug == current_slug
            if module.singleton:
                out.append({
                    "label": module.label_plural, "url": module.url(),
                    "icon": module.icon, "slug": module.slug, "is_current": here,
                })
                continue
            out.append({
                "label": f"{module.label_plural} list", "url": module.url(),
                "icon": module.icon, "slug": module.slug,
                "is_current": here and not creating,
            })
            if module.may_create(user):
                out.append({
                    # The label's own capitals: lower() turns "FAQ topic"
                    # into "faq topic". The old panel wrote "Create Survey".
                    "label": f"Create {module.label}",
                    "url": module.create_url(), "icon": "plus",
                    "slug": module.slug, "is_current": here and creating,
                })
        return out


registry = Registry()
