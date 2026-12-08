"""
Access control for every console view.

One mixin does four things in order: require a signed-in staff account, expire
an idle session, require the rank the view asks for, and put the sidebar on the
page. Every console view uses it, so forgetting it is the only way to leave a
page open, and a test walks every registered URL to prove none is.
"""

from __future__ import annotations

import time

from django.conf import settings
from django.contrib.auth import logout
from django.db.models import Count
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect, render
from django.urls import reverse

from . import audit, roles
from .models import AuditEntry
from .registry import registry

SEEN_KEY = "console_seen_at"
# Set when someone ticked "Remember me": no idle sign-out for that session.
REMEMBER_KEY = "console_remember"
# Don't rewrite the session on every single request.
TOUCH_EVERY = 60


THEME_COOKIE = "cns-theme"
THEMES = ("light", "dark")


def chosen_theme(request) -> str:
    """
    Light or dark, if whoever is looking has said which.

    "" means they have not, and the panel is light.
    Anything other than the two names is ignored rather than trusted: it
    arrives in a cookie, and it is written straight into an attribute.
    """
    value = request.COOKIES.get(THEME_COOKIE, "")
    return value if value in THEMES else ""


def current_page_name(view) -> str:
    """
    Which page of the website the Web menu should light up.

    Only the page screen itself. Every module has its own entry in the menu
    again, and that is what lights on a module screen -- lighting a page as
    well would show two places as current when you are in one of them.
    """
    return getattr(view, "kwargs", {}).get("name") or ""


def site_pages():
    """
    The website's own pages, for the sidebar, each with how many bands it
    has. Green Spark asked for the menu to mirror the site: a page, and its
    sections under it.

    Pages with no sections are left out rather than listed as dead ends --
    the menu is for getting to something editable. Offline pages are left
    out too: they answer 404, so there is nothing to look at.
    """
    from apps.content.models import Page
    from apps.content.models.pages import OFFLINE

    rows = (
        Page.objects.exclude(status=OFFLINE)
        .annotate(section_count=Count("sections"))
        .filter(section_count__gt=0)
        .order_by("sort_order", "label")
    )
    return list(rows)


# The session key a saved draft's key waits in for the next page, which hands
# it to the phone (drafts.js) so the phone can drop its copy.
DRAFT_SENT = "console_draft_sent"


def avatar_url(user) -> str:
    """Where the signed-in account's photograph is shown from, or "" for none."""
    from .models import StaffProfile

    if not getattr(user, "is_authenticated", False):
        return ""
    photo = StaffProfile.objects.filter(user_id=user.pk).values_list("photo", flat=True).first()
    return reverse("console:staff_photo", args=[user.pk]) if photo else ""


class ConsoleAccessMixin:
    required_rank = roles.VIEWER

    # --- the gate ---

    def dispatch(self, request, *args, **kwargs):
        if not roles.may_sign_in(request.user):
            return redirect_to_login(
                request.get_full_path(), reverse("console:login"), "next"
            )

        expired = self.expire_if_idle(request)
        if expired is not None:
            return expired

        refused = self.check_access(request)
        if refused is not None:
            return refused

        return super().dispatch(request, *args, **kwargs)

    def check_access(self, request):
        """
        Whether this signed-in staff member may see this page. Returns a
        response to send instead, or None to carry on. Module views override
        it to ask the module.
        """
        if not roles.has_rank(request.user, self.required_rank):
            return self.refuse(request)
        return None

    def expire_if_idle(self, request):
        """Sign out a session that has sat untouched for too long."""
        now = int(time.time())
        seen = request.session.get(SEEN_KEY)
        remembered = request.session.get(REMEMBER_KEY)
        if seen and not remembered and now - seen > settings.CONSOLE_IDLE_SECONDS:
            audit.record(request, AuditEntry.LOGOUT, note="idle timeout")
            logout(request)
            return redirect(f"{reverse('console:login')}?timeout=1")
        if not seen or now - seen > TOUCH_EVERY:
            request.session[SEEN_KEY] = now
        return None

    def refuse(self, request, needed: str = ""):
        context = {
            "console_nav": registry.nav(request.user, path=request.path),
            "console_role": roles.label_of(request.user),
            "needed": needed or roles.RANK_LABELS.get(self.required_rank, "a higher role"),
            "console_theme": chosen_theme(request),
        }
        return render(request, "console/refused.html", context, status=403)

    # --- shared context ---

    def current_page(self) -> str:
        return current_page_name(self)

    def console_base_context(self, **kwargs) -> dict:
        """
        The shell's own context: sidebar, role, breadcrumbs.

        A plain ``View`` has no ``get_context_data``, so the views that render
        by hand call this instead of reaching for super().
        """
        nav = registry.nav(
            self.request.user,
            getattr(self, "module", None),
            creating=bool(getattr(self, "is_create", False)),
            path=self.request.path,
            role=self.request.GET.get("role", ""),
        )
        context = {
            "console_nav": nav,
            # Whether the sidebar marks anything as not on the website, and
            # so needs the line saying what the mark means.
            "console_offsite": any(item.get("offsite") for group in nav for item in group["items"]),
            # And whether the screen being looked at is one of them.
            "module_offsite": any(
                item.get("offsite") and item.get("slug") == getattr(getattr(self, "module", None), "slug", "")
                for group in nav for item in group["items"]
            ),
            "console_pages": site_pages(),
            "current_page": self.current_page(),
            "console_role": roles.label_of(self.request.user),
            "console_avatar": avatar_url(self.request.user),
            # Trash is an entry in the Settings menu now, built by the
            # registry; only the trash screen itself still asks the rank, to
            # decide whether to offer "Empty".
            "console_rank": roles.rank_of(self.request.user),
            "console_theme": chosen_theme(self.request),
            "breadcrumbs": self.breadcrumbs(),
            "console_draft_sent": self.request.session.pop(DRAFT_SENT, ""),
        }
        context.update(kwargs)
        return context

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        for key, value in self.console_base_context().items():
            context.setdefault(key, value)
        return context

    def breadcrumbs(self) -> list[tuple[str, str]]:
        """[(label, url or "")]; the last one is the current page."""
        return []
