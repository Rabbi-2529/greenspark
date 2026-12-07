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
    # Offline since December 2026: nothing links to it, and Green Spark asked
    # for nothing to stay active that is not on the site. Its words are still
    # in the console, marked as not on the website.
    Page("why_gssl", "why-gssl/", "why_gssl.html", nav="why-gssl", status=OFFLINE),

    # News & Insights — GSSL asked for this section to be removed. Every post
    # in it is a design-build sample.
    Page("news", "news-insights/", "news.html", nav="news", status=OFFLINE),
    # news_article is slug-driven; see urls.py and models/news.py. Its row in
    # the Page table is the switch every article page shares.

    # Events. The listing carries the three real consultation notices, and
    # each of them has a page of its own at events/<slug>/ -- a slug route in
    # urls.py, like a project or an album.
    #
    # The design build's two event pages used to be routed here as well, at
    # the addresses of the invented events they described. They are gone:
    # every word on them was made up, they shared the event_detail row with
    # the real pages, and that row had to stay UNLISTED while they were
    # reachable -- which kept Green Spark's own consultation notices out of
    # search and out of sitemap.xml. The design itself is not lost: it is in
    # green-spark-website/website/ in git history (aa3a2c5), and the two
    # live templates were built from it.
    Page("events", "events/", "events.html", nav="events"),
    # Feedback and grievances. It was OFFLINE because its form was a dead end
    # -- the design build posted to "#" and thanked the visitor without
    # sending anything -- so every "give feedback" button pointed at the
    # contact form, which at least delivered. Phase 8 built the real thing:
    # a Feedback record with a reference the sender can quote, attachments
    # kept off the public web, a throttle, an email, and a read-only screen
    # in the console where staff answer it. It is LIVE now.
    #
    # It is still out of the menus. GSSL asked for "Give feedback" to come
    # out of the header, the mobile menu and the events hero, keeping events
    # and consultation rounds, and nothing has said otherwise -- so the page
    # is reached from an event's own page, not from the navigation.
    Page("feedback", "feedback/", "feedback.html", nav="events"),

    # About Us
    Page("about", "about-us/", "about.html", nav="about"),
    Page("team", "about-us/team/", "team.html", nav="about"),
    # Offline for the same reason as Why GSSL. The questions themselves are
    # still on the cookstove programme page.
    Page("faq", "faq/", "faq.html", nav="about", status=OFFLINE),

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
TEMPLATE_PAGES = (
    "project_detail", "gallery_album", "news_article", "event_detail",
)
