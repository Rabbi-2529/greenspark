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


def site(request):
    from apps.content.models import Project, SiteSettings, SocialLinks

    try:
        # filter().first() rather than load(): a context processor must not
        # write a row on a GET, and an unsaved instance carries the same
        # defaults the migration would have given it.
        site_settings = SiteSettings.objects.filter(pk=1).first() or SiteSettings()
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
        social_links = SocialLinks().active()
        nav_projects = []

    return {
        "site_url": settings.SITE_URL,
        "site_name": settings.SITE_NAME,
        "site_settings": site_settings,
        "nav_projects": nav_projects,
        "social_links": social_links,
    }
