"""
Who may do what in the console.

Two layers, and an account may have either.

**Ranks**, held as three Django groups so they can be reassigned without a
deploy -- the website's editors:

    EDITOR          change content, but not publish it
    PUBLISHER       everything an editor can do, plus publish and delete
    ADMINISTRATOR   everything, plus staff accounts, roles and site settings

Ranks are compared with ``>=``, so a publisher can do an editor's work and an
administrator can do anyone's. A superuser always ranks as an administrator.

**Roles made in the console** (``models.Role``) -- Office admin, Field
officer, Validator, and whatever an administrator adds. A role says, screen by
screen, whether its holders may view, create, edit and delete; or it is
"full access", which ranks as an administrator. Each role is held as a group
of its own too, so an account's groups are still the whole answer.

A staff account with neither ranks as VIEWER: it can sign in and change
nothing. That is the deliberate default for a new account, so creating one
never hands out write access by accident.
"""

from __future__ import annotations

from dataclasses import dataclass, field

VIEWER = 0
EDITOR = 1
PUBLISHER = 2
ADMINISTRATOR = 3

EDITOR_GROUP = "Editors"
PUBLISHER_GROUP = "Publishers"
ADMINISTRATOR_GROUP = "Administrators"

# Group name -> rank. The only place the mapping is written down.
GROUP_RANKS = {
    EDITOR_GROUP: EDITOR,
    PUBLISHER_GROUP: PUBLISHER,
    ADMINISTRATOR_GROUP: ADMINISTRATOR,
}

RANK_LABELS = {
    VIEWER: "Read only",
    EDITOR: "Editor",
    PUBLISHER: "Publisher",
    ADMINISTRATOR: "Administrator",
}
SUPERUSER_LABEL = "Super admin"

# What a role can allow on one screen.
VIEW = "view"
CREATE = "create"
EDIT = "edit"
DELETE = "delete"
ACTIONS = (VIEW, CREATE, EDIT, DELETE)
ACTION_LABELS = {VIEW: "View", CREATE: "Create", EDIT: "Edit", DELETE: "Delete"}


@dataclass
class Access:
    """Everything one account may do, worked out once per request."""

    rank: int = VIEWER
    label: str = RANK_LABELS[VIEWER]
    # {module slug: {action, ...}} from the account's roles.
    allowed: dict[str, set[str]] = field(default_factory=dict)
    validator: bool = False


def access_of(user) -> Access:
    """
    The account's rank and roles, read once and kept on the user object.

    The menu alone asks about forty screens on every page; reading the
    account's groups each time was forty queries for one answer.
    """
    if not user or not user.is_authenticated:
        return Access()
    cached = getattr(user, "_console_access", None)
    if cached is not None:
        return cached

    from .models import Role

    names = set(user.groups.values_list("name", flat=True))
    rank = max((GROUP_RANKS[name] for name in names if name in GROUP_RANKS), default=VIEWER)
    held = list(Role.objects.filter(group__name__in=names).order_by("name"))

    allowed: dict[str, set[str]] = {}
    for role in held:
        if role.full_access:
            rank = ADMINISTRATOR
        for slug, actions in (role.permissions or {}).items():
            allowed.setdefault(slug, set()).update(
                action for action in actions if action in ACTIONS
            )

    if user.is_superuser:
        rank, label = ADMINISTRATOR, SUPERUSER_LABEL
    elif held:
        label = ", ".join(role.name for role in held)
    else:
        label = RANK_LABELS[rank]

    access = Access(
        rank=rank, label=label, allowed=allowed,
        validator=any(role.validator_panel for role in held) and rank < ADMINISTRATOR,
    )
    user._console_access = access
    return access


def forget(user) -> None:
    """Drop what access_of kept, after the account's groups have changed."""
    if user is not None and hasattr(user, "_console_access"):
        del user._console_access


def rank_of(user) -> int:
    """The highest rank any of the user's groups or roles grants."""
    return access_of(user).rank


def has_rank(user, needed: int) -> bool:
    return rank_of(user) >= needed


def allows(user, slug: str, action: str) -> bool:
    """
    Whether one of the account's roles allows this on this screen.

    Being allowed to create, change or delete something includes reading it:
    a role that may add a client and not see the list would be a form with
    nowhere to go afterwards.
    """
    actions = access_of(user).allowed.get(slug)
    if not actions:
        return False
    return action == VIEW or action in actions


def label_of(user) -> str:
    return access_of(user).label


def is_validator(user) -> bool:
    """Whether the account opens on the Validator panel."""
    return access_of(user).validator


def may_sign_in(user) -> bool:
    """The console is for staff accounts only, and only while they are active."""
    return bool(user and user.is_authenticated and user.is_active and user.is_staff)
