"""
The site map, in one place.

Every page of the design build is one row here: the URL route, the template
that renders it, which top-level nav item should show as current, and whether
the page is on the live site.

Rows that represent one thing out of many — a project, an album — are not here:
they are a slug route in urls.py with a view that reads the row from the
database. What is left here is the pages the site has one of.

Status
------
LIVE      routed, linked from the site, listed in sitemap.xml.
UNLISTED  routed, but no menu links to it: kept out of sitemap.xml and
          marked noindex. Used for pages GSSL has hidden from the menus.
OFFLINE   answers 404. The template is kept so the page can come back by
          changing this one word. Used for pages whose only content is the
          design build's sample data (invented posts, events and albums),
          which must not be published as fact.
"""

from dataclasses import dataclass

LIVE = "live"
UNLISTED = "unlisted"
OFFLINE = "offline"


@dataclass(frozen=True)
class Page:
    name: str          # URL name, reachable as {% url 'website:<name>' %}
    route: str         # Django route, relative to the site root
    template: str      # template under templates/pages/
    nav: str = ""      # top-level nav key to mark current (see partials/site_header.html)
    status: str = LIVE

    @property
    def is_published(self) -> bool:
        return self.status != OFFLINE

    @property
    def in_sitemap(self) -> bool:
        return self.status == LIVE


PAGES: tuple[Page, ...] = (
    Page("home", "", "home.html"),

    # What We Do — one page per programme. These six collapse into a single
    # slug-driven view once the Programme model exists.
    Page("programme_improved_cookstove", "what-we-do/improved-cookstove/",
         "programme_improved_cookstove.html", nav="what-we-do"),
    Page("programme_rooftop_solar", "what-we-do/rooftop-solar/",
         "programme_rooftop_solar.html", nav="what-we-do"),
    Page("programme_safe_drinking_water", "what-we-do/safe-drinking-water/",
         "programme_safe_drinking_water.html", nav="what-we-do"),
    Page("programme_solar_irrigation", "what-we-do/solar-irrigation/",
         "programme_solar_irrigation.html", nav="what-we-do"),
    Page("programme_rural_productive_use_solar", "what-we-do/rural-productive-use-solar/",
         "programme_rural_productive_use_solar.html", nav="what-we-do"),
    Page("programme_low_emission_rice", "what-we-do/low-emission-rice/",
         "programme_low_emission_rice.html", nav="what-we-do"),

    # Projects
    Page("projects", "projects/", "projects.html", nav="projects"),
    # project_detail is slug-driven; see urls.py and content.py.
    Page("gallery", "gallery/", "gallery.html", nav="about"),
    # gallery_album is slug-driven; see urls.py and models/gallery.py. Its row
    # in the Page table carries the section switches every album page shares.

    # Why GSSL — hidden from the menus by GSSL; its content leads What We Do.
    Page("why_gssl", "why-gssl/", "why_gssl.html", nav="why-gssl", status=UNLISTED),

    # News & Insights — GSSL asked for this section to be removed. Every post
    # in it is a design-build sample.
    Page("news", "news-insights/", "news.html", nav="news", status=OFFLINE),
    # news_article is slug-driven; see urls.py and models/news.py. Its row in
    # the Page table is the switch every article page shares.

    # Events. The listing carries the three real consultation notices. The two
    # detail templates still hold the design build's invented events (a 2027
    # Manikganj LSC and a feedback round to January 2027), so they are
    # UNLISTED, not LIVE: the design is reachable for review and nothing
    # indexes a consultation notice that never happened. Make them LIVE from
    # the console once the wording is Green Spark's own.
    Page("events", "events/", "events.html", nav="events"),
    Page("event_detail", "events/lsc-manikganj-2027/", "event_detail.html",
         nav="events", status=UNLISTED),
    Page("event_feedback_round", "events/feedback-round-ics-2026/",
         "event_feedback_round.html", nav="events", status=UNLISTED),
    # Feedback — GSSL asked for no feedback page. Its form was never wired to
    # a server; wire it (see EnquireView) before bringing it back.
    Page("feedback", "feedback/", "feedback.html", nav="events", status=OFFLINE),

    # About Us
    Page("about", "about-us/", "about.html", nav="about"),
    Page("team", "about-us/team/", "team.html", nav="about"),
    Page("faq", "faq/", "faq.html", nav="about", status=UNLISTED),

    # Utility
    Page("enquire", "contact-us/", "enquire.html", nav="enquire"),
    Page("privacy", "privacy/", "privacy.html"),
)

PAGES_BY_NAME = {page.name: page for page in PAGES}

# Rows in the Page table that stand for a family of addresses rather than for
# one. Every project page is /projects/<slug>/ and they share one row, so its
# status takes all of them down at once and its section switches apply to all
# of them; the same for album pages and article pages. The routes themselves
# are in urls.py, with a view that reads the record from the database -- these
# are not in PAGES because PAGES is "the pages the site has one of".
#
# They are listed because something has to be able to tell them from a row
# left behind by a route that has gone: seed_content does exactly that.
TEMPLATE_PAGES = ("project_detail", "gallery_album", "news_article")
