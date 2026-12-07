"""
Views for the website.

Every static page is the same shape: render a template, tell the chrome which
nav item is current. One generic view covers all of them, driven by
pages.PAGES. The contact page adds a POST handler; projects are slug-driven
from the Project table. robots.txt and sitemap.xml are built from the same
two tables, so a page taken offline drops out of both automatically.
"""

import hashlib

from django.conf import settings
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import prefetch_related_objects
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView

from apps.content.models import Page as PageRecord
from apps.content.models import (
    AboutPage, AboutStat, Album, ApproachItem, Audience, CareerArea,
    CarouselSlide, ContactDetails, Counter, District, Event, FaqGroup,
    FaqItem, FaqPage,
    HomePage, JobOpening, PolicySection, Post, PostCategory, PrivacyPage,
    Project, SiteSettings, SocialLinks, TeamGroup, TeamLeader, TeamPage, VisionAttribute,
    WhyGsslPage,
    WhyItem,
)
from apps.content.models.faq import number_questions

from . import preview
from .forms import EnquiryForm, FeedbackForm
from .mail import notify_enquiry, notify_feedback
from .models import ENQUIRY_SUBJECTS, ENQUIRY_TYPES, STAKEHOLDER_TYPES
from .pages import PAGES, Page


class StaticPageView(TemplateView):
    """
    Render one row of pages.PAGES.

    The route, the template and the nav key come from the code map; whether the
    page is published, what it is called and which of its bands are shown come
    from the database, so Green Spark can change them without a deploy. With no
    row yet — a fresh install, before the seed migration — the code map's own
    values stand in, so the site renders either way.
    """

    # Set per URL by as_view(page=…); must exist on the class for Django to
    # accept it as a keyword there.
    page: Page | None = None

    def dispatch(self, request, *args, **kwargs):
        self.record = PageRecord.by_name(self.page.name)
        published = self.record.is_published if self.record else self.page.is_published
        if not published:
            raise Http404("This page is not published.")
        return super().dispatch(request, *args, **kwargs)

    def get_template_names(self) -> list[str]:
        return [f"pages/{self.page.template}"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        listed = self.record.in_sitemap if self.record else self.page.in_sitemap
        context["nav_active"] = self.page.nav
        context["page_name"] = self.page.name
        context["noindex"] = not listed
        context["page"] = self.record
        context["sections"] = (
            self.record.visibility() if self.record else PageRecord.visibility_for(self.page.name)
        )
        return context


class ImpactBandMixin:
    """
    The "where we work" band -- impact figures and the district map -- is on
    the home page and the cookstove programme page, so both views need it.

    Only approved figures are listed. The design build's README has every
    current number down as sample data awaiting Green Spark's sign-off, and a
    figure on that page is a claim about their impact, so it appears when
    someone has ticked it and not before.
    """

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["counters"] = Counter.objects.filter(published=True)
        context["districts"] = District.objects.all()
        return context


class HomeView(ImpactBandMixin, StaticPageView):
    """The home page. Its hero and approach cards come from the database."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # The same rows the events page shows, newest first, for the
        # band that is hidden today. It used to carry three invented
        # events in the template.
        context["events"] = Event.objects.published()
        # filter().first() rather than load(): rendering a page must not write
        # a row, and an unsaved instance carries the same defaults.
        context["home"] = HomePage.objects.filter(pk=1).first() or HomePage()
        # A slide about a project that has come off the site goes with it.
        context["carousel_slides"] = CarouselSlide.objects.prefetch_related(
            "badges", "facts"
        ).select_related("project", "programme").exclude(project__show_on_website=False)
        context["approach_highlights"] = ApproachItem.objects.filter(
            kind=ApproachItem.HIGHLIGHT
        )
        # The band is hidden until Green Spark publish something; with nothing
        # published it stays empty rather than showing an empty row.
        context["latest_posts"] = Post.objects.live()[:3]
        context["approach_attributes"] = ApproachItem.objects.filter(
            kind=ApproachItem.ATTRIBUTE
        )
        return context


class AboutView(StaticPageView):
    """About Us, including the Careers band at the foot of it."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # filter().first() rather than load(): rendering a page must not write
        # a row, and an unsaved instance carries the same defaults.
        context["about"] = AboutPage.objects.filter(pk=1).first() or AboutPage()
        context["about_stats"] = AboutStat.objects.all()
        context["vision_attributes"] = VisionAttribute.objects.all()
        context["approach_attributes"] = ApproachItem.objects.filter(
            kind=ApproachItem.ABOUT
        )
        context["audiences"] = Audience.objects.all()
        context["career_areas"] = CareerArea.objects.all()
        # Most of the time this is empty, and the band is written for that.
        context["openings"] = JobOpening.objects.filter(published=True)
        return context


class EventsView(StaticPageView):
    """
    The Events page.

    Newest first, which is the order the dates give -- see Event.Meta. The
    badge on each card and the key its filter chip matches are worked out from
    the event's own dates rather than stored, and the page says how many cards
    it is showing rather than carrying a number somebody has to keep in step.
    """

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["events"] = Event.objects.published().prefetch_related("slides")
        return context


class NewsView(StaticPageView):
    """
    News & Insights.

    The section is offline until the first real post is published -- every
    post the design build carried was invented -- so most of the time this
    view answers 404 before it gets here. The chips are the categories
    something is actually published in, so an empty category is not offered
    as a filter that finds nothing.
    """

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        posts = list(Post.objects.live())
        context["posts"] = posts
        context["featured_post"] = next((p for p in posts if p.featured), None)
        context["categories"] = PostCategory.objects.filter(
            posts__published=True
        ).distinct()
        return context


class GalleryView(StaticPageView):
    """
    The gallery page.

    Only published albums are listed, and each card's photo count is the number
    of photographs in the album rather than a number anyone has to keep in
    step with it.
    """

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["albums"] = Album.objects.filter(published=True)
        return context


class FaqView(StaticPageView):
    """
    The FAQ page.

    The accordions' ids run faq-0 to faq-19 across all five topics, so the
    numbering is worked out once over the whole page rather than per topic --
    see FaqGroup.with_questions.
    """

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["faq"] = FaqPage.objects.filter(pk=1).first() or FaqPage()
        context["faq_groups"] = FaqGroup.with_questions()
        return context


class PrivacyView(StaticPageView):
    """
    The privacy policy.

    The contents list at the top of the page is the same thirteen rows as the
    sections below it, so a renamed section renames its own link -- the usual
    way a policy page goes wrong is a heading edited and the link to it left
    behind.
    """

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["privacy"] = PrivacyPage.objects.filter(pk=1).first() or PrivacyPage()
        context["policy_sections"] = PolicySection.objects.all()
        return context


class TeamView(StaticPageView):
    """Our team: the leadership band and the five teams."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["team"] = TeamPage.objects.filter(pk=1).first() or TeamPage()
        context["team_leaders"] = TeamLeader.objects.all()
        context["team_groups"] = TeamGroup.objects.all()
        return context


class WhyGsslView(StaticPageView):
    """Why GSSL. Unlisted, but its words are still Green Spark's to change."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["why"] = WhyGsslPage.objects.filter(pk=1).first() or WhyGsslPage()
        context["why_reasons"] = WhyItem.objects.filter(kind=WhyItem.REASON)
        context["why_expectations"] = WhyItem.objects.filter(kind=WhyItem.EXPECTATION)
        context["why_steps"] = WhyItem.objects.filter(kind=WhyItem.STEP)
        return context


class ImprovedCookstoveView(ImpactBandMixin, StaticPageView):
    """
    The cookstove programme page, which repeats the impact band.

    Its FAQ band is six questions of its own -- shorter answers than the FAQ
    page gives, and one question the FAQ page does not ask at all -- so they
    are rows against this programme rather than a filtered view of the FAQ
    page's twenty. The programme is found by the route it points at, so the
    other five programme pages pick theirs up the same way when their turn
    comes.
    """

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["programme_faq"] = number_questions(
            FaqItem.objects.filter(programme__url_name=self.page.name)
        )
        return context


# The Projects page's filter chips, in the order they are offered.
PROJECT_FILTERS = (
    ("registered", "Gold Standard registered"),
    ("active", "Active"),
    ("development", "In development"),
)


class ProjectsView(StaticPageView):
    """
    The Projects page.

    The grid has its own order, arranged by hand when the page was built and
    kept on the Project row as ``grid_order``, so it is not the order used
    anywhere else.
    """

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        projects = (
            Project.objects.on_website().select_related("programme").order_by("grid_order", "pk")
        )
        grid = [project for project in projects if not project.in_pipeline]
        # One column, not the row: the header has already read the settings row.
        per_page = SiteSettings.objects.filter(pk=1).values_list("projects_per_page", flat=True).first()
        paginator = Paginator(grid, max(1, per_page or SiteSettings._meta.get_field("projects_per_page").default))
        page = paginator.get_page(self.request.GET.get("page"))
        context["projects"] = page.object_list
        context["projects_page"] = page
        context["projects_total"] = len(grid)
        context["pipeline_projects"] = [project for project in projects if project.in_pipeline]
        # A chip is offered only while a project on this page carries it, so
        # taking a project off the site cannot leave a filter that finds nothing.
        present = {tag for project in page.object_list for tag in project.filters}
        context["project_filters"] = [chip for chip in PROJECT_FILTERS if chip[0] in present]
        return context


# --- Contact form -----------------------------------------------------------

def _client_key(request) -> str:
    """A hashed per-visitor key for throttling. The raw IP is never stored."""
    ip = request.META.get("REMOTE_ADDR", "")
    if settings.BEHIND_PROXY:
        # The reverse proxy appends the address it saw; the last entry is the
        # one a visitor cannot forge.
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            ip = forwarded.split(",")[-1].strip()
    return "enquiry-throttle:" + hashlib.sha256(ip.encode()).hexdigest()[:32]


def _throttled(request) -> bool:
    key = _client_key(request)
    window = settings.ENQUIRY_THROTTLE_SECONDS
    if cache.add(key, 1, timeout=window):
        return False
    try:
        count = cache.incr(key)
    except ValueError:  # expired between add() and incr()
        cache.add(key, 1, timeout=window)
        return False
    return count > settings.ENQUIRY_THROTTLE_COUNT


class EnquireView(StaticPageView):
    """The contact page. GET shows the form; POST stores and emails it."""

    http_method_names = ["get", "post", "head", "options"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault("form", EnquiryForm())
        context["subject_choices"] = ENQUIRY_SUBJECTS
        context["enquiry_type_choices"] = ENQUIRY_TYPES
        context["sent"] = self.request.GET.get("sent") == "1"
        return context

    def post(self, request, *args, **kwargs):
        wants_json = (
            request.headers.get("x-requested-with") == "XMLHttpRequest"
            or "application/json" in request.headers.get("accept", "")
        )
        form = EnquiryForm(request.POST)

        if form.is_bot():
            # Pretend it worked; store and send nothing.
            return JsonResponse({"ok": True}) if wants_json else self._sent()

        if _throttled(request):
            message = (
                "You have sent several messages in a short time. Please wait a few "
                "minutes, or email info@greensparksolutions.com."
            )
            if wants_json:
                return JsonResponse({"ok": False, "errors": {}, "message": message}, status=429)
            context = self.get_context_data(form=form, throttle_message=message)
            return self.render_to_response(context, status=429)

        if not form.is_valid():
            if wants_json:
                errors = {field: msgs[0] for field, msgs in form.errors.items()}
                return JsonResponse({"ok": False, "errors": errors}, status=400)
            return self.render_to_response(self.get_context_data(form=form), status=400)

        enquiry = form.save()
        notify_enquiry(enquiry)
        return JsonResponse({"ok": True}) if wants_json else self._sent()

    def _sent(self):
        # Post/Redirect/Get, so a refresh never resubmits.
        return redirect(f"{reverse('website:enquire')}?sent=1#contact-form")


class FeedbackView(StaticPageView):
    """
    The feedback and grievance form.

    Gold Standard asks a project to keep a channel open for comment and to
    answer what comes in, so this is a compliance record rather than a contact
    form: it is stored first, given a reference the sender can quote, and
    emailed second.

    The page is offline. Green Spark asked for no feedback page, and the
    design build's form was never wired to anything -- it had action="#", a
    data-demo attribute that faked success, and an invented reference number
    in the thank-you message. This is what the page does when it is switched
    on in the console.
    """

    http_method_names = ["get", "post", "head", "options"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault("form", FeedbackForm())
        context["events"] = Event.objects.published()
        context["stakeholder_types"] = STAKEHOLDER_TYPES
        context["sent"] = self.request.GET.get("sent") == "1"
        # Shown once, to the person who just sent it, and kept out of the URL
        # so it is not carried anywhere by a referrer.
        context["reference"] = self.request.session.pop("feedback_reference", "")
        return context

    def post(self, request, *args, **kwargs):
        form = FeedbackForm(request.POST, request.FILES)

        if form.is_bot():
            # Pretend it worked; store and send nothing.
            return self._sent()

        if _throttled(request):
            message = (
                "You have sent several messages in a short time. Please wait a few "
                "minutes, or email info@greensparksolutions.com."
            )
            context = self.get_context_data(form=form, throttle_message=message)
            return self.render_to_response(context, status=429)

        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form), status=400)

        feedback = form.save()
        notify_feedback(feedback)
        request.session["feedback_reference"] = feedback.reference
        return self._sent()

    def _sent(self):
        # Post/Redirect/Get, so a refresh never resubmits.
        return redirect(f"{reverse('website:feedback')}?sent=1#fb-title")


# --- Projects ---------------------------------------------------------------

class ProjectDetailView(TemplateView):
    """One page per project, from the database."""

    template_name = "pages/project_detail.html"

    def get_context_data(self, **kwargs):
        project = (
            Project.objects.on_website().select_related("programme")
            .prefetch_related("paragraphs", "attributes")
            .filter(slug=kwargs.get("slug"))
            .first()
        )
        if project is None:
            raise Http404("No such project")
        context = super().get_context_data(**kwargs)
        context["project"] = project
        context["related"] = project.related()
        context["nav_active"] = "projects"
        context["page_name"] = "project_detail"
        # Every project page shares one template, so they share one set of
        # section switches.
        context["sections"] = PageRecord.visibility_for("project_detail")
        return context


# --- News & Insights --------------------------------------------------------

class PreviewableView(TemplateView):
    """
    A page that will also show one unpublished record, to whoever has a
    signed link to it.

    The page itself is unchanged: same template, same context, same markup.
    What a valid link changes is which record the view is allowed to find,
    and the three headers that keep a draft out of a search index and out of
    any cache between here and the reader.
    """

    previewing = False

    def render_to_response(self, context, **kwargs):
        response = super().render_to_response(context, **kwargs)
        return preview.seal(response) if self.previewing else response


class PostDetailView(PreviewableView):
    """
    One article, from the database.

    Every article is this one template, so they share the ``news_article`` row
    in the site map: while the section is offline that row answers for all of
    them, and a post's own ``published`` flag hides one while it is written.
    """

    template_name = "pages/news_article.html"

    def get_context_data(self, **kwargs):
        record = PageRecord.by_name("news_article")
        post = (
            Post.objects.live()
            .filter(slug=kwargs.get("slug"))
            .prefetch_related("sections")
            .first()
        )
        if post is None:
            # Nothing public at this address. A signed preview link is the one
            # other way in, and it is checked before the section's own status:
            # News is offline until the first article is published, so a draft
            # could never be looked at otherwise.
            post = preview.draft(
                self.request, Post, slug=kwargs.get("slug"),
            )
            self.previewing = post is not None
        if post is None:
            raise Http404("No such post")
        if not self.previewing and record is not None and not record.is_published:
            raise Http404("This page is not published.")
        context = super().get_context_data(**kwargs)
        context["post"] = post
        context["previewing"] = self.previewing
        context["related"] = post.related()
        # The share buttons build their own links from this, so they follow
        # the site rather than naming the domain it was built on.
        context["share_url"] = f"{settings.SITE_URL}{post.get_absolute_url()}"
        context["nav_active"] = "news"
        context["page_name"] = "news_article"
        context["noindex"] = not (record.in_sitemap if record else True)
        context["sections"] = PageRecord.visibility_for("news_article")
        return context


class EventDetailView(PreviewableView):
    """
    One event's own page, from the database.

    Every event page is this one template, so they share the ``event_detail``
    row in the site map for their status and section switches -- the same
    arrangement the project, album and article pages use.

    There are **two** pages, because the design has two and they are
    genuinely different: a consultation notice leads with an agenda and a
    venue, a feedback round leads with how long is left to comment and how to
    do it, in a dark panel that counts down. Which one an event gets is its
    own ``layout`` field, set from its type when it was first imported and
    changeable in the console.

    Either page shows what the record has and leaves out what it has not. An
    event with no agenda rows has no agenda band; one with no ways to take
    part has no such band. That is deliberate rather than tidy: the design
    build's agenda, venue and phone number belong to a consultation in
    Manikganj that never happened, and a half-filled notice that says nothing
    is better than one that says something invented.
    """

    # Replaced per event in get_context_data; this is the fallback for a
    # layout name that is no longer one of the two.
    template_name = "pages/event_page.html"

    def get_template_names(self):
        event = getattr(self, "event", None)
        return [event.template_name] if event is not None else [self.template_name]

    def get_context_data(self, **kwargs):
        record = PageRecord.by_name("event_detail")
        event = (
            Event.objects.published()
            .filter(slug=kwargs.get("slug"))
            .prefetch_related("agenda_items", "take_part")
            .first()
        )
        if event is None:
            event = preview.draft(self.request, Event, slug=kwargs.get("slug"))
            self.previewing = event is not None
        if event is None:
            raise Http404("No such event")
        if not self.previewing and record is not None and not record.is_published:
            raise Http404("This page is not published.")

        self.event = event
        context = super().get_context_data(**kwargs)
        context["event"] = event
        context["previewing"] = self.previewing
        related = list(Event.objects.published().exclude(pk=event.pk)[:2])
        # One query for the slides of this event and the two below it.
        prefetch_related_objects([event, *related], "slides")
        context["related"] = related
        # The feedback page offers WhatsApp and an email address. They come
        # from the settings records rather than from the template, so that
        # changing the number in the console changes it here too.
        context["contact"] = (
            ContactDetails.objects.filter(pk=1).first() or ContactDetails()
        )
        context["social"] = SocialLinks.objects.filter(pk=1).first() or SocialLinks()
        # Where "Give feedback" goes. The feedback page is live, and this is
        # what it falls back to if somebody switches it off in the console:
        # a grievance channel that leads to a 404 is the one failure this
        # button must not have, and the contact form still receives what is
        # typed into it.
        feedback = PageRecord.by_name("feedback")
        context["feedback_url"] = reverse(
            "website:feedback"
            if feedback is None or feedback.is_published
            else "website:enquire"
        )
        context["nav_active"] = "events"
        context["page_name"] = "event_detail"
        context["noindex"] = not (record.in_sitemap if record else True)
        context["sections"] = PageRecord.visibility_for("event_detail")
        return context


# --- Gallery albums ---------------------------------------------------------

class AlbumDetailView(PreviewableView):
    """
    One page per album, from the database.

    Every album page is this one template, so they share the ``gallery_album``
    row in the site map: its status takes all of them down at once and its
    section switches apply to all of them. The album's own ``published`` flag
    is what hides a single album while it is being put together.
    """

    template_name = "pages/gallery_album.html"

    def get_context_data(self, **kwargs):
        record = PageRecord.by_name("gallery_album")
        album = (
            Album.objects.filter(slug=kwargs.get("slug"), published=True)
            .prefetch_related("images")
            .first()
        )
        if album is None:
            album = preview.draft(
                self.request, Album, slug=kwargs.get("slug"),
            )
            self.previewing = album is not None
        if album is None:
            raise Http404("No such album")
        if not self.previewing and record is not None and not record.is_published:
            raise Http404("This page is not published.")
        context = super().get_context_data(**kwargs)
        context["album"] = album
        context["previewing"] = self.previewing
        context["images"] = album.visible_images
        context["nav_active"] = "about"
        context["page_name"] = "gallery_album"
        context["noindex"] = not (record.in_sitemap if record else True)
        context["sections"] = PageRecord.visibility_for("gallery_album")
        return context


# --- robots.txt and sitemap.xml ---------------------------------------------

@require_GET
@cache_control(max_age=60 * 60 * 24, public=True)
def robots_txt(request):
    lines = [
        "User-agent: *",
        "Disallow:",
        "",
        f"Sitemap: {settings.SITE_URL}{reverse('website:sitemap')}",
        "",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


@require_GET
@cache_control(max_age=60 * 60, public=True)
def sitemap_xml(request):
    # A page taken offline or unlisted in the console drops out of the sitemap
    # on the next request, with no deploy.
    records = {record.name: record for record in PageRecord.objects.all()}
    urls = [
        reverse(f"website:{page.name}")
        for page in PAGES
        if (records[page.name].in_sitemap if page.name in records else page.in_sitemap)
    ]
    urls += [
        reverse("website:project_detail", args=[slug])
        for slug in Project.objects.on_website().values_list("slug", flat=True)
    ]
    # A slug-driven page is in the sitemap only while the row it shares is
    # live: with News offline, no article belongs in there.
    if records.get("gallery_album") is None or records["gallery_album"].in_sitemap:
        urls += [
            reverse("website:gallery_album", args=[slug])
            for slug in Album.objects.filter(published=True).values_list("slug", flat=True)
        ]
    if records.get("news_article") is not None and records["news_article"].in_sitemap:
        urls += [
            reverse("website:news_article", args=[slug])
            for slug in Post.objects.published().values_list("slug", flat=True)
        ]
    # Each event has a page now, and a consultation notice is a public
    # compliance record, so a published one belongs in here -- on the same
    # terms as the rest: only while the row they all share is live.
    if records.get("event_detail") is not None and records["event_detail"].in_sitemap:
        urls += [
            reverse("website:event", args=[slug])
            for slug in Event.objects.published().values_list("slug", flat=True)
        ]
    body = render_to_string("sitemap.xml", {"urls": urls, "site_url": settings.SITE_URL})
    return HttpResponse(body, content_type="application/xml; charset=utf-8")


# --- Errors -----------------------------------------------------------------

def page_not_found(request, exception=None, template_name="pages/404.html"):
    return render(request, template_name, {"nav_active": "", "noindex": True}, status=404)


def server_error(request, template_name="pages/500.html"):
    return render(request, template_name, {"nav_active": "", "noindex": True}, status=500)
