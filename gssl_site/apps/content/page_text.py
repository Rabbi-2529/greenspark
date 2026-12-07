"""
Reading the website's words for a page: one query for the page and the
chrome together, with the wording in ``page_text_seed`` behind every key.

A key with no row renders its starting words rather than nothing, the same
promise ``SectionVisibility`` makes for a band with no row: a page must not
lose a heading because a row is missing, and the 500 page must still have a
menu when the database is the thing that broke.

**Escaping.** Plain words are escaped for ``&``, ``<``, ``>`` and ``"`` --
everything that can end a text node or a double-quoted attribute, which is
all the templates use. An apostrophe is left as it is, as it was when the
words were typed into the template, so moving them here changed no byte of
any page. Rich words go through ``richtext.render``, the same whitelist the
privacy policy and the FAQ use.
"""

from __future__ import annotations

from django.db import DatabaseError
from django.utils.safestring import SafeString, mark_safe

from . import richtext
from .page_text_seed import DEFAULTS, SCOPES

SITE = "site"

# The route a page is served at, where it is not the page's own name.
SCOPE_OF_ROUTE = {"event": "event_detail"}

_SEED = {
    scope: {key: (label, text, rich) for key, label, text, rich in rows}
    for scope, rows in DEFAULTS.items()
}


def render(text: str, rich: bool) -> SafeString:
    if rich:
        return mark_safe(str(richtext.render(text)).replace("&#x27;", "'"))
    return mark_safe(
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


class Words(dict):
    """What ``{{ words.key }}`` asks: rendered words, with the seed behind them."""

    def __init__(self, scope: str, rows=()):
        super().__init__()
        self.scope = scope
        for key, text, rich in rows:
            self[key] = render(text, rich)

    def __missing__(self, key):
        seed = _SEED.get(self.scope, {}).get(key)
        return render(seed[1], seed[2]) if seed else ""


def load(*scopes: str) -> dict[str, Words]:
    """The words for these pages, in one query."""
    from .models import PageText

    rows: dict[str, list] = {scope: [] for scope in scopes}
    try:
        for page, key, text, rich in PageText.objects.filter(page__in=scopes).values_list(
            "page", "key", "text", "rich",
        ):
            rows[page].append((key, text, rich))
    except DatabaseError:
        pass
    return {scope: Words(scope, rows[scope]) for scope in scopes}


def scope_of(request) -> str | None:
    """The page whose words this request renders, from the route it matched."""
    match = getattr(request, "resolver_match", None)
    if match is None or match.namespace != "website":
        return None
    name = SCOPE_OF_ROUTE.get(match.url_name, match.url_name)
    return name if name in _SEED else None


def seed_text(scope: str, key: str) -> str | None:
    """The words a key started with, or None for a key that has none."""
    seed = _SEED.get(scope, {}).get(key)
    return seed[1] if seed else None


def scope_label(scope: str) -> str:
    return dict(SCOPES).get(scope, scope)
