"""
Values every template needs.

The site's chrome — the top bar, the header, the footer — is rendered on every
page, so what it needs has to be here rather than in one view. That means a
couple of small queries per request; both are tiny and indexed, and the site
already reads its page record per request.

Everything degrades to the field defaults if the database cannot be reached,
so the 500 page still renders when the database is the thing that broke.
"""

from django.conf import settings
from django.db import DatabaseError
from django.utils.functional import SimpleLazyObject


def site(request):
    from apps.content.models import ContactDetails, Project, SiteSettings, SocialLinks

    try:
        # filter().first() rather than load(): a context processor must not
        # write a row on a GET, and an unsaved instance carries the same
        # defaults the migration would have given it.
        site_settings = SiteSettings.objects.filter(pk=1).first() or SiteSettings()
        # The address, number and hours in the top bar, the footer and the
        # Enquire page: one record, so a change in the console changes all.
        contact = ContactDetails.objects.filter(pk=1).first() or ContactDetails()
        social_links = (SocialLinks.objects.filter(pk=1).first() or SocialLinks()).active()
        # only() has to name every field the header prints. It named two and
        # the menu prints three, so rendering the Projects menu fetched each
        # project's stage one row at a time: seven extra queries on every
        # page of the site, which was more than half of them. Found by
        # counting, in Phase 10; a test holds the count now.
        nav_projects = list(
            Project.objects.on_website().order_by("sort_order", "pk")
            .select_related("programme")
            .only("slug", "title", "stage", "programme__key")
        )
    except DatabaseError:
        site_settings = SiteSettings()
        contact = ContactDetails()
        social_links = SocialLinks().active()
        nav_projects = []

    return {
        "site_url": settings.SITE_URL,
        "site_name": settings.SITE_NAME,
        "site_settings": site_settings,
        "contact": contact,
        "nav_projects": nav_projects,
        "social_links": social_links,
    }


def words(request):
    """
    The words of this page and of the chrome around it, from the console's
    Page text. Lazy: one query on the first ``{{ words.… }}`` a template asks
    for, none at all on a console screen, which asks for neither.
    """
    from apps.content import page_text

    scope = page_text.scope_of(request)
    loaded: dict = {}

    def get(which):
        if not loaded:
            loaded.update(page_text.load(page_text.SITE, *([scope] if scope else [])))
        return loaded.get(which) or page_text.Words(which or "")

    return {
        "site_words": SimpleLazyObject(lambda: get(page_text.SITE)),
        "words": SimpleLazyObject(lambda: get(scope)),
    }
