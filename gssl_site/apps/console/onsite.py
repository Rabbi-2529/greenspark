"""
Which website-control screens hold nothing that is on the website now.

Green Spark asked for a mark beside everything in Website control that is
not active on the site, so nobody edits a page nobody can see thinking it is
live. A screen is off the site when:

* none of its pages is live (offline, or unlisted: reachable by a typed
  address but linked from nowhere), or
* the bands it fills on those pages are all switched off (``Module.bands``),
  or
* it has a "published" or "show on website" switch and no row has it on.

Screens that are not about a page -- settings, messages, the page text --
are never marked: they have no page to be missing from.
"""

from __future__ import annotations

# The switches that decide whether a row is shown on the website. A
# message's "handled" is not one of them.
SITE_SWITCHES = ("published", "show_on_website")


def not_on_site(modules) -> set[str]:
    from apps.content.models import Page, Section
    from apps.content.models.pages import LIVE

    modules = [module for module in modules if module.pages]
    if not modules:
        return set()
    live = set(Page.objects.filter(status=LIVE).values_list("name", flat=True))
    hidden = {
        f"{page}.{key}"
        for page, key in Section.objects.filter(visible=False).values_list("page__name", "key")
    }
    out = set()
    for module in modules:
        if module.bands:
            showing = [
                band for band in module.bands
                if band.split(".", 1)[0] in live and band not in hidden
            ]
        else:
            showing = [page for page in module.pages if page in live]
        if not showing:
            out.add(module.slug)
        elif module.publish_field in SITE_SWITCHES and not (
            module.model._default_manager.filter(**{module.publish_field: True}).exists()
        ):
            out.add(module.slug)
    return out
