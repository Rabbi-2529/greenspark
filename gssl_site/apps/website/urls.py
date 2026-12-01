"""URL patterns, generated from the single site map in pages.py."""

from django.urls import path
from django.views.generic import RedirectView

from .pages import PAGES
from .views import (
    AboutView, AlbumDetailView, EnquireView, EventDetailView, EventsView,
    FaqView, FeedbackView,
    GalleryView, HomeView, ImprovedCookstoveView, NewsView, PostDetailView,
    PrivacyView, ProjectDetailView, ProjectsView, StaticPageView, TeamView,
    WhyGsslView, robots_txt, sitemap_xml,
)

app_name = "website"

# Pages with a view of their own; every other row uses StaticPageView.
VIEWS = {
    "about": AboutView,
    "enquire": EnquireView,
    "events": EventsView,
    "faq": FaqView,
    "feedback": FeedbackView,
    "gallery": GalleryView,
    "home": HomeView,
    "news": NewsView,
    "privacy": PrivacyView,
    "programme_improved_cookstove": ImprovedCookstoveView,
    "projects": ProjectsView,
    "team": TeamView,
    "why_gssl": WhyGsslView,
}

urlpatterns = [
    # Offline pages stay registered so {% url %} keeps resolving; their view
    # answers 404.
    path(page.route, VIEWS.get(page.name, StaticPageView).as_view(page=page), name=page.name)
    for page in PAGES
] + [
    # One page per project, driven by the Project table.
    path("projects/<slug:slug>/", ProjectDetailView.as_view(), name="project_detail"),
    # One page per album, driven by the Album table. The route is in code like
    # every other route; only which albums exist comes from the database.
    path("gallery/<slug:slug>/", AlbumDetailView.as_view(), name="gallery_album"),
    # One page per article, driven by the Post table. The section is offline
    # until the first real post is published; this route answers 404 until
    # then, like the rest of it.
    path("news-insights/<slug:slug>/", PostDetailView.as_view(), name="news_article"),
    # The three Gold Standard consultation notices lived at these paths on the
    # old site. The apex now points here and we do not have their text, so they
    # 404ed -- these are public compliance records and a dead link is the worst
    # answer. A temporary 302 to the events page keeps them reachable; replace
    # each one with the real notice at the same path and delete its redirect.
    *[
        path(f"events/{slug}/", RedirectView.as_view(pattern_name="website:events"),
             name=f"notice_{slug.replace('-', '_')}")
        for slug in (
            "green-ics-bangladesh",
            "green-ics-bangladesh-part-two",
            "green-ics-bangladesh-part-three",
        )
    ],
    # One page per event, driven by the Event table. **After** those three on
    # purpose: Django matches in order, so an event whose address happened to
    # equal one of the old notice paths would otherwise shadow the redirect,
    # and that redirect is the one that was published to the world.
    path("events/<slug:slug>/", EventDetailView.as_view(), name="event"),
    path("robots.txt", robots_txt, name="robots"),
    path("sitemap.xml", sitemap_xml, name="sitemap"),
]
