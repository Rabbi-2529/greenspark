"""
What the console can edit.

Phase 1 registers only what already exists: the enquiries the contact form
collects, the staff accounts that sign in here, and the activity log. The
content modules arrive with their models, phase by phase (CMS-PLAN.md §6), and
each one is a few lines in this file.

Keeping every registration in one place means the sidebar, the URLs and the
permissions all come from a single readable list.
"""

from django.contrib.auth import get_user_model
from django.db.models import Count

from . import roles
from .forms import (
    DistrictForm, ProgrammeForm, ProjectForm, RegionForm, RoleForm, StaffCreateForm,
    StaffForm, UnionForm, UpazilaForm, UpazilaPickForm, VillageForm,
)
from .models import AuditEntry, Role
from .registry import Column, Filter, Inline, Module, registry

from apps.content.models import (
    AboutPage, AboutStat, Album, AlbumImage, ApproachItem, Audience,
    CarouselSlide, CareerArea,
    ContactDetails, Counter, District, Event, EventAgendaItem, EventSlide, EventStep,
    FaqGroup, FaqItem, FaqPage,
    MailSettings,
    HomePage,
    JobOpening, NoticeBar, Page, PolicySection, Post, PostCategory,
    PostSection, PrivacyPage,
    PageText, Programme, Project, ProjectAttribute,
    ProjectImage, ProjectParagraph, Section, SiteSettings, SlideBadge,
    SlideFact, SocialLinks, TeamGroup, TeamLeader, TeamPage,
    Video, VisionAttribute, WhyGsslPage, WhyItem
)
from apps.operations.models import (
    ICS_TYPES, PHOTOS_PER_RECORD, RECORD_STATUSES, Client, ClientImage,
    Division, Product, ProductImage, RawMaterial, RawMaterialDelivery,
    RawMaterialDeliveryItem, Region, Sale, SaleImage, Survey, SurveyImage,
    Union, Upazila, Village,
)
from apps.operations.models import District as OpsDistrict
from apps.website.models import (
    ENQUIRY_SUBJECTS, ENQUIRY_TYPES, STAKEHOLDER_TYPES, Enquiry, Feedback,
)

User = get_user_model()


def page_choices():
    """Built when the filter is rendered, not when this module is imported."""
    return [(page.name, page.label) for page in Page.objects.all()]


# --- The site map -----------------------------------------------------------

registry.register(Module(
    slug="page-text",
    model=PageText,
    label="Page text",
    label_plural="Page text",
    group="Page text",
    icon="page",
    blurb="Every heading, paragraph, button and picture description on the "
          "website that has no record of its own, page by page, in the order "
          "the website shows them.",

    # The words are made with the pages that show them: a template asks for a
    # key, so one cannot be added or removed here without the page changing
    # too. What they say is the whole point of the screen.
    can_create=False,
    can_delete=False,
    fields=("text",),
    columns=(
        Column("label", "Text", link=True),
        Column("page", "Page", kind="muted"),
        Column("text", "Words", truncate=70),
        Column("updated_at", "Last changed", kind="datetime"),
    ),
    search_fields=("label", "text"),
    ordering=("page", "sort_order"),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="pages",
    model=Page,
    label="Page",
    label_plural="Pages",
    group="Settings",
    icon="page",
    blurb="Every page of the site: what it is called for search engines, and whether it is published.",

    # Pages are not created or deleted here: a page needs a route and a
    # template, which are code. This is where its wording and status live.
    can_create=False,
    can_delete=False,
    fields=("label", "title", "meta_description", "og_image", "status"),
    columns=(
        Column("label", "Page", link=True),
        Column("name", "Key", kind="muted"),
        Column("title", "Browser title", truncate=55),
        Column("status", "Status", kind="badge"),
        Column("updated_at", "Last changed", kind="datetime"),
    ),
    search_fields=("label", "name", "title", "meta_description"),
    filters=(Filter("status", "Status", choices=tuple(Page.STATUS_CHOICES)),),
    ordering=("sort_order", "name"),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="sections",
    model=Section,
    label="Section",
    label_plural="Page sections",
    group="Settings",
    icon="layers",
    blurb="Every band of content on every page. Turn one off to take it off the site; nothing is deleted.",

    # Sections come from the templates, so they are not added or removed here.
    can_create=False,
    can_delete=False,
    fields=("label", "blurb", "visible"),
    publish_field="visible",
    publish_text="Show",
    unpublish_text="Hide",
    publish_done="is back on the page",
    unpublish_done="is hidden from the page",
    columns=(
        Column("page__label", "Page"),
        Column("label", "Section", link=True),
        Column("key", "Key", kind="muted"),
        Column("visible", "Shown", kind="bool", align="center"),
    ),
    search_fields=("label", "key", "blurb", "page__label"),
    filters=(
        # Not "page": the list uses that for paging.
        Filter("on_page", "Page", lookup="page__name", choices=page_choices),
        Filter("visible", "Shown", kind="bool"),
    ),
    ordering=("page__sort_order", "sort_order"),
    select_related=("page",),
    per_page=100,
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


# --- Projects and programmes ------------------------------------------------

def programme_choices():
    return [(p.key, p.label) for p in Programme.objects.all()]


registry.register(Module(
    slug="projects",
    pages=("projects",),
    model=Project,
    label="Project",
    label_plural="Projects",
    group="Projects",
    icon="layers",
    blurb="The projects: what each page says, how its card looks on the Projects page, "
          "and whether it is on the site or in the pipeline.",

    form_class=ProjectForm,
    inlines=(
        Inline(
            model=ProjectParagraph,
            label_plural="“About the project” paragraphs",
            fields=("body", "sort_order"),
            order_field="sort_order",
            extra=1,
        ),
        Inline(
            model=ProjectAttribute,
            label_plural="Project attributes",
            fields=("icon", "title", "details", "sort_order"),
            order_field="sort_order",
            extra=1,
        ),
        Inline(
            model=ProjectImage,
            label_plural="Photos on the project page",
            fields=("photo", "alt", "caption", "sort_order"),
            order_field="sort_order",
            extra=1,
        ),
    ),
    columns=(
        Column("title", "Project", link=True),
        Column("programme__label", "Programme", kind="muted"),
        Column("location", "Where", truncate=40),
        Column("stage", "Stage", kind="badge"),
        Column("gs_id", "Gold Standard", kind="muted"),
        Column("show_on_website", "On the site", kind="bool", align="center"),
        Column("in_pipeline", "Pipeline", kind="bool", align="center"),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("title", "summary", "location", "stage", "gs_id", "slug"),
    filters=(
        Filter("programme", "Programme", lookup="programme__key", choices=programme_choices),
        Filter("stove_detail", "Green ICS detail", kind="bool"),
        Filter("show_on_website", "On the site", kind="bool"),
        Filter("in_pipeline", "In the pipeline", kind="bool"),
    ),
    ordering=("sort_order", "pk"),
    select_related=("programme",),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.PUBLISHER,
))


registry.register(Module(
    slug="programmes",
    pages=(
        "programme_improved_cookstove",
        "programme_rooftop_solar",
        "programme_safe_drinking_water",
        "programme_solar_irrigation",
        "programme_rural_productive_use_solar",
        "programme_low_emission_rice",
    ),
    model=Programme,
    label="Programme",
    label_plural="Programmes",
    group="Projects",
    icon="page",
    blurb="The six programmes. “Show on website” is off for anything Green Spark has not made public.",

    form_class=ProgrammeForm,
    can_create=False,
    can_delete=False,
    publish_field="show_on_website",
    publish_text="Show on the site",
    unpublish_text="Hide from the site",
    publish_done="is shown on the site",
    unpublish_done="is hidden from the site",
    # A programme page's own words -- its attributes, its steps, all of it --
    # are under Page text, where they are read from. The attribute and step
    # rows this form used to carry were never shown on the site.
    columns=(
        Column("label", "Programme", link=True),
        Column("key", "Key", kind="muted"),
        Column("stage", "Stage", kind="badge"),
        Column("priority", "Lead", kind="bool", align="center"),
        Column("show_on_website", "On the site", kind="bool", align="center"),
    ),
    search_fields=("label", "key", "summary"),
    filters=(Filter("show_on_website", "On the site", kind="bool"),),
    ordering=("sort_order", "label"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


# --- The home page ----------------------------------------------------------

registry.register(Module(
    slug="approach",
    pages=("home", "about"),
    bands=("home.approach", "about.approach"),
    model=ApproachItem,
    label="Approach point",
    label_plural="Approach points",
    group="Home page",
    icon="layers",
    blurb="The “Why Green Spark” and “A holistic approach” points on the home page, and “Our approach” on About Us.",

    fields=("kind", "icon", "title", "body", "link_label", "link_route",
            "link_fragment", "sort_order"),
    columns=(
        Column("title", "Point", link=True),
        Column("kind", "Where", kind="badge"),
        Column("body", "Wording", kind="muted", sortable=False, truncate=60),
        Column("link_label", "Link", kind="muted"),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("title", "body", "link_label"),
    filters=(Filter("kind", "Where", choices=tuple(ApproachItem.KIND_CHOICES)),),
    ordering=("kind", "sort_order"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="counters",
    pages=("home", "programme_improved_cookstove"),
    model=Counter,
    label="Impact figure",
    label_plural="Impact figures",
    group="Home page",
    icon="history",
    blurb="The counters on the home and cookstove pages. A figure stays off the site until it is approved.",

    can_create=True,
    fields=("label", "display", "count", "suffix", "estimated", "note", "as_of", "sort_order"),
    publish_field="published",
    publish_text="Approve",
    unpublish_text="Withdraw",
    publish_done="is approved and will show on the site",
    unpublish_done="is withdrawn from the site",
    columns=(
        Column("display", "Figure", link=True),
        Column("label", "What it counts"),
        Column("estimated", "Estimated", kind="bool", align="center"),
        Column("as_of", "True as of", kind="date"),
        Column("published", "Approved", kind="bool", align="center"),
    ),
    search_fields=("label", "display", "note"),
    filters=(
        Filter("published", "Approved", kind="bool"),
        Filter("estimated", "Estimated", kind="bool"),
    ),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    # Publishing a figure is a claim about impact: that takes a publisher.
    edit_rank=roles.PUBLISHER,
    delete_rank=roles.PUBLISHER,
))


registry.register(Module(
    slug="districts",
    pages=("home", "programme_improved_cookstove"),
    bands=("home.where", "programme_improved_cookstove.where"),
    model=District,
    # "District" alone would be two different things in one menu: this is the
    # ten the home page's map lights up, and Region > Districts is where a
    # household lives.
    label="map district",
    label_plural="Map districts",
    group="Home page",
    icon="page",
    blurb="The districts highlighted on the Bangladesh map.",

    fields=("name", "division", "is_base", "sort_order"),
    columns=(
        Column("name", "District", link=True),
        Column("division", "Shown as"),
        Column("is_base", "Base", kind="bool", align="center"),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("name", "division"),
    ordering=("sort_order", "name"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


# --- About Us ---------------------------------------------------------------

registry.register(Module(
    slug="about-page",
    pages=("about",),
    model=AboutPage,
    label="About Us page",
    label_plural="About Us page",
    group="About us",
    icon="page",
    blurb="Every heading and paragraph on About Us that there is only one of, "
          "including the Careers band at the foot of it.",
    singleton=True,
    can_create=False,
    can_delete=False,
    fieldsets=(
        ("The hero", ("hero_tag", "hero_title", "hero_lead", "meet_label")),
        ("Who we are", ("intro_tag", "intro_text")),
        ("Our vision", ("vision_tag", "vision_title", "vision_lead")),
        ("Our approach", ("approach_tag", "approach_title", "approach_lead")),
        ("Who we work with", ("partners_tag", "partners_title")),
        ("Careers at GSSL", ("careers_tag", "careers_title", "careers_lead",
                             "roles_title", "no_roles_text", "cv_label",
                             "cv_email", "cv_subject", "enquire_label")),
    ),
    columns=(Column("hero_title", "Heading", link=True),),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="about-figures",
    pages=("about",),
    model=AboutStat,
    label="About Us figure",
    label_plural="About Us figures",
    group="About us",
    icon="history",
    blurb="The three figures beside “Who we are”. Not impact figures: these are "
          "facts about the company and need no approval.",
    fields=("value", "label", "sort_order"),
    columns=(
        Column("value", "Figure", link=True),
        Column("label", "Reads on as"),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("value", "label"),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="vision",
    pages=("about",),
    model=VisionAttribute,
    label="Vision point",
    label_plural="Vision points",
    group="About us",
    icon="layers",
    blurb="The points under “Our vision” on About Us.",
    fields=("title", "body", "sort_order"),
    columns=(
        Column("title", "Point", link=True),
        Column("body", "Wording", kind="muted", sortable=False, truncate=70),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("title", "body"),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="partners",
    pages=("about",),
    model=Audience,
    label="Partner type",
    label_plural="Partner types",
    group="About us",
    icon="people",
    blurb="Who Green Spark works with, on About Us: from households to carbon buyers.",
    fields=("icon", "title", "body", "sort_order"),
    columns=(
        Column("title", "Partner", link=True),
        Column("icon", "Icon", kind="muted"),
        Column("body", "Wording", kind="muted", sortable=False, truncate=60),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("title", "body"),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="career-areas",
    pages=("about",),
    model=CareerArea,
    label="Area of work",
    label_plural="Areas of work",
    group="About us",
    icon="layers",
    blurb="The kinds of work described in the Careers band on About Us.",
    fields=("title", "body", "sort_order"),
    columns=(
        Column("title", "Area", link=True),
        Column("body", "Wording", kind="muted", sortable=False, truncate=70),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("title", "body"),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="openings",
    pages=("about",),
    model=JobOpening,
    label="Open role",
    label_plural="Open roles",
    group="About us",
    icon="inbox",
    blurb="Roles listed on About Us. With none published the page shows its "
          "“no open roles right now” paragraph instead, which is how it ships.",
    fields=("title", "location", "employment_type", "summary", "closes_on",
            "apply_email", "apply_url", "apply_label", "sort_order"),
    publish_field="published",
    publish_text="Put on the website",
    unpublish_text="Take off the website",
    publish_done="is on the website",
    unpublish_done="is off the website",
    columns=(
        Column("title", "Role", link=True),
        Column("location", "Where"),
        Column("employment_type", "Type", kind="badge"),
        Column("closes_on", "Closes", kind="date"),
        Column("published", "On the site", kind="bool", align="center"),
    ),
    search_fields=("title", "location", "summary"),
    filters=(
        Filter("published", "On the site", kind="bool"),
        Filter("employment_type", "Type", choices=tuple(JobOpening.TYPE_CHOICES)),
    ),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


# --- Why GSSL ---------------------------------------------------------------

registry.register(Module(
    slug="why-page",
    pages=("why_gssl",),
    model=WhyGsslPage,
    label="Why GSSL page",
    label_plural="Why GSSL page",
    group="About us",
    icon="page",
    blurb="The headings on Why GSSL. The page is unlisted — reachable by link, "
          "kept out of search — which is set on its row under Pages.",
    singleton=True,
    can_create=False,
    can_delete=False,
    fieldsets=(
        ("The hero", ("hero_tag", "hero_title", "hero_lead", "enquire_label",
                      "whatsapp_label")),
        ("What sets us apart", ("reasons_tag", "reasons_title")),
        ("Working with us", ("expectations_tag", "expectations_title")),
        ("How we work", ("steps_tag", "steps_title")),
    ),
    columns=(Column("hero_title", "Heading", link=True),),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="why-points",
    pages=("why_gssl",),
    model=WhyItem,
    label="Why GSSL point",
    label_plural="Why GSSL points",
    group="About us",
    icon="layers",
    blurb="The reasons, the expectations and the numbered steps on Why GSSL.",
    fields=("kind", "icon", "title", "body", "sort_order"),
    columns=(
        Column("title", "Point", link=True),
        Column("kind", "Band", kind="badge"),
        Column("icon", "Icon", kind="muted"),
        Column("body", "Wording", kind="muted", sortable=False, truncate=60),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("title", "body"),
    filters=(Filter("kind", "Band", choices=tuple(WhyItem.KIND_CHOICES)),),
    ordering=("kind", "sort_order"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


# --- Our team ---------------------------------------------------------------

registry.register(Module(
    slug="team-page",
    pages=("team",),
    model=TeamPage,
    label="Our team page",
    label_plural="Our team page",
    group="About us",
    icon="page",
    blurb="The headings and the hero picture on Our team, and the button that points "
          "at the Careers band.",
    singleton=True,
    can_create=False,
    can_delete=False,
    fieldsets=(
        ("The hero", ("hero_tag", "hero_title", "hero_lead", "hero_image")),
        ("Leadership", ("leaders_tag", "leaders_title", "leaders_lead")),
        ("How we are organised", ("groups_tag", "groups_title", "groups_lead")),
        ("Join the team", ("join_tag", "join_title", "join_lead", "join_label")),
    ),
    columns=(Column("hero_title", "Heading", link=True),),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="team-leaders",
    pages=("team",),
    model=TeamLeader,
    label="Team leader",
    label_plural="Team leaders",
    group="About us",
    icon="people",
    blurb="The people on the leadership band. The circle shows their photo, or "
          "initials worked out from the name when there is none.",
    fields=("name", "role", "organisation", "bio", "photo", "initials", "sort_order"),
    columns=(
        Column("name", "Name", link=True),
        Column("role", "Role"),
        Column("organisation", "Company and office", kind="muted", truncate=50),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("name", "role", "organisation", "bio"),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="teams",
    pages=("team",),
    model=TeamGroup,
    label="Team",
    label_plural="Teams",
    group="About us",
    icon="layers",
    blurb="How the work is divided, on Our team. The standfirst above them "
          "counts them in words, so check it when you add one.",
    fields=("title", "body", "sort_order"),
    columns=(
        Column("title", "Team", link=True),
        Column("body", "What they do", kind="muted", sortable=False, truncate=70),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("title", "body"),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


# --- Events -----------------------------------------------------------------

def event_kind_choices():
    """The types already in use, so the filter lists what is there."""
    return [(kind, kind) for kind in
            Event.objects.order_by("kind").values_list("kind", flat=True).distinct()]


registry.register(Module(
    slug="events",
    group="Events",
    pages=("events",),
    model=Event,
    label="Event",
    label_plural="Events",
    icon="calendar",
    blurb="The consultations, feedback rounds and briefings. “Upcoming”, “Open for "
          "feedback” and “Closed” are worked out from the dates, so no badge goes "
          "stale.",

    publish_field="published",
    publish_text="Show on the site",
    unpublish_text="Hide from the site",
    publish_done="is shown on the site",
    unpublish_done="is hidden from the site",
    inlines=(
        Inline(
            model=EventAgendaItem,
            label="Agenda item",
            label_plural="The agenda, item by item",
            fields=("at", "title", "detail", "sort_order"),
            order_field="sort_order",
            extra=1,
        ),
        Inline(
            model=EventStep,
            label="Way to take part",
            label_plural="How to take part",
            fields=("icon", "title", "text", "sort_order"),
            order_field="sort_order",
            extra=1,
        ),
        Inline(
            model=EventSlide,
            label="Slide",
            label_plural="The presentation, slide by slide (the first is the event's picture)",
            fields=("upload", "image", "alt", "sort_order"),
            order_field="sort_order",
            extra=1,
        ),
    ),
    fieldsets=(
        ("The notice", ("layout", "kind", "title", "short_title", "slug", "summary", "about")),
        ("When", ("starts_on", "start_time", "end_time", "ends_on")),
        ("Feedback window", ("feedback_starts_on", "feedback_ends_on")),
        ("Where", ("location", "map_query", "language", "organiser")),
        ("Published", ("published_on", "notice_url")),
        ("On the site", ("published", "publish_at")),
    ),
    columns=(
        Column("starts_on", "Date", kind="date"),
        Column("title", "Event", link=True, truncate=70),
        Column("kind", "Type", kind="badge"),
        Column("get_layout_display", "Page", kind="muted", sortable=False, truncate=28),
        Column("status_label", "Status", kind="badge", sortable=False),
        Column("location", "Where", kind="muted", truncate=36),
        Column("state", "On the site", kind="badge", sortable=False),
    ),
    search_fields=("title", "slug", "kind", "location", "notice_url"),
    filters=(
        Filter("published", "On the site", kind="bool"),
        Filter("kind", "Type", choices=event_kind_choices),
    ),
    # Newest first, the order the page itself uses. There is no sort_order on
    # an event: the dates are the order (see Event.Meta).
    ordering=("-starts_on", "-published_on", "-pk"),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.PUBLISHER,
))


# --- The gallery ------------------------------------------------------------

def album_choices():
    return [(slug, title) for slug, title in
            Album.objects.order_by("sort_order", "pk").values_list("slug", "title")]



registry.register(Module(
    slug="albums",
    group="Gallery",
    pages=("gallery", "gallery_album"),
    model=Album,
    label="Album",
    label_plural="Gallery albums",
    icon="image",
    blurb="The photo albums. The count on a card is the number of photographs in "
          "the album, so it cannot go stale.",

    publish_field="published",
    publish_text="Show on the site",
    unpublish_text="Hide from the site",
    publish_done="is shown on the site",
    unpublish_done="is hidden from the site",
    inlines=(
        Inline(
            model=AlbumImage,
            label_plural="Photographs",
            fields=("upload", "photo", "widths", "alt", "caption",
                    "width", "height", "sort_order"),
            order_field="sort_order",
            extra=1,
        ),
    ),
    fields=(
        "title", "slug", "lead", "meta_description", "year",
        "cover_upload", "cover_photo", "cover_widths", "published", "sort_order",
    ),
    columns=(
        Column("title", "Album", link=True),
        Column("photo_count", "Photos", kind="number", align="center", sortable=False),
        Column("year", "Year", kind="muted"),
        Column("slug", "Address", kind="muted"),
        Column("published", "On the site", kind="bool", align="center"),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("title", "slug", "lead", "meta_description"),
    filters=(Filter("published", "On the site", kind="bool"),),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.PUBLISHER,
))


registry.register(Module(
    slug="album-photos",
    group="Gallery",
    pages=("gallery_album",),
    model=AlbumImage,
    label="Photograph",
    label_plural="Photographs",
    icon="image",
    blurb="Every photograph in the gallery. Upload one here, or pick the album it "
          "belongs to and reorder it there.",

    fields=("album", "upload", "photo", "widths", "alt", "caption",
            "width", "height", "sort_order"),
    columns=(
        Column("src", "Picture", kind="thumb", sortable=False),
        Column("alt", "What it shows", link=True, truncate=60),
        Column("album", "Album", kind="muted"),
        Column("caption", "Caption", kind="muted", truncate=40),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("alt", "caption", "photo", "album__title"),
    filters=(Filter("album", "Album", lookup="album__slug", choices=album_choices),),
    ordering=("album__sort_order", "sort_order", "pk"),
    select_related=("album",),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.PUBLISHER,
))


# --- News & Insights --------------------------------------------------------

def post_category_choices():
    return [(key, name) for key, name in
            PostCategory.objects.order_by("sort_order").values_list("key", "name")]


registry.register(Module(
    slug="posts",
    group="News",
    pages=("news", "news_article", "home"),
    bands=("news.all_posts", "news_article.article", "home.news"),
    model=Post,
    label="Article",
    label_plural="News & insights",
    icon="page",
    blurb="Articles for News & Insights. The section itself answers “page not "
          "found” until the first one is published — see Pages.",

    publish_field="published",
    publish_text="Publish",
    unpublish_text="Unpublish",
    publish_done="is on the site",
    unpublish_done="is off the site",
    inlines=(
        Inline(
            model=PostSection,
            label_plural="The article, section by section",
            fields=("heading", "body", "sort_order"),
            order_field="sort_order",
            extra=1,
        ),
    ),
    fieldsets=(
        ("The article", ("title", "slug", "category", "excerpt", "author", "published_on")),
        ("Pictures", ("upload", "photo", "photo_widths", "hero_illustration")),
        ("On the site", ("featured", "published", "publish_at")),
    ),
    columns=(
        Column("published_on", "Date", kind="date"),
        Column("title", "Article", link=True, truncate=60),
        Column("category", "Category", kind="badge"),
        Column("reading_minutes", "Minutes", kind="number", align="center", sortable=False),
        Column("featured", "Featured", kind="bool", align="center"),
        # Not the flag: what the flag and the clock together come to. An
        # article cleared for Tuesday says so instead of showing a tick
        # beside a page that is not there yet.
        Column("state", "On the site", kind="badge", sortable=False),
    ),
    search_fields=("title", "slug", "excerpt", "author", "sections__body"),
    filters=(
        Filter("published", "On the site", kind="bool"),
        Filter("featured", "Featured", kind="bool"),
        Filter("category", "Category", lookup="category__key", choices=post_category_choices),
    ),
    ordering=("-published_on", "-pk"),
    select_related=("category",),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.PUBLISHER,
))


registry.register(Module(
    slug="post-categories",
    group="News",
    pages=("news",),
    model=PostCategory,
    label="Category",
    label_plural="Categories",
    icon="layers",
    blurb="The filter chips on the News page. A category with nothing published "
          "in it is not offered as a filter.",

    fields=("name", "key", "sort_order"),
    columns=(
        Column("name", "Category", link=True),
        Column("key", "Filter chip", kind="muted"),
        Column("posts", "Articles", kind="number", align="center", sortable=False),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("name", "key"),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


# --- Questions and answers --------------------------------------------------

registry.register(Module(
    slug="faq-page",
    pages=("faq",),
    model=FaqPage,
    label="FAQ page",
    label_plural="FAQ page",
    group="FAQ",
    icon="page",
    blurb="The headings on the FAQ page. The page is unlisted — reachable by "
          "link, kept out of search — which is set on its row under Pages.",
    singleton=True,
    can_create=False,
    can_delete=False,
    fieldsets=(
        ("The hero", ("hero_tag", "hero_title", "hero_lead")),
        ("Still have a question?", ("closing_title", "closing_text",
                                    "enquire_label")),
    ),
    columns=(Column("hero_title", "Heading", link=True),),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


def faq_topic_choices():
    return [(group.anchor, group.title) for group in FaqGroup.objects.all()]


registry.register(Module(
    slug="questions",
    pages=("faq", "programme_improved_cookstove"),
    model=FaqItem,
    label="question",
    # "FAQ list" and "Create question" is how Green Spark name these.
    label_plural="FAQ",
    group="FAQ",
    icon="inbox",
    blurb="Every question and answer, including the ones on a programme page. "
          "Editing a topic shows only its own, in the order they appear.",
    fields=("group", "programme", "question", "answer", "sort_order"),
    columns=(
        Column("question", "Question", link=True, truncate=60),
        Column("where", "Shown on", kind="muted", sortable=False),
        Column("answer_words", "Answer", kind="muted", sortable=False, truncate=60),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("question", "answer"),
    filters=(
        Filter("topic", "Topic", lookup="group__anchor", choices=faq_topic_choices),
        Filter("on_programme", "Programme", lookup="programme__key",
               choices=programme_choices),
    ),
    ordering=("group__sort_order", "sort_order"),
    select_related=("group", "programme"),
    order_field="sort_order",
    per_page=50,
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


# --- The privacy policy -----------------------------------------------------

registry.register(Module(
    slug="faq-topics",
    pages=("faq", "programme_improved_cookstove"),
    model=FaqGroup,
    label="FAQ topic",
    label_plural="FAQ topics",
    group="FAQ",
    icon="layers",
    blurb="The five headings on the FAQ page, and the questions under each one. "
          "The topic list at the top of the page is built from these.",
    fields=("title", "anchor", "sort_order"),
    inlines=(
        Inline(
            model=FaqItem,
            label="Question",
            label_plural="Questions under this topic",
            fields=("question", "answer", "sort_order"),
            fk_name="group",
            order_field="sort_order",
            extra=1,
        ),
    ),
    columns=(
        Column("title", "Topic", link=True),
        Column("anchor", "Link", kind="muted"),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("title", "anchor"),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="privacy-page",
    pages=("privacy",),
    model=PrivacyPage,
    label="Privacy policy",
    label_plural="Privacy policy",
    group="Privacy policy",
    icon="page",
    blurb="The heading and the “last updated” date. Change the date whenever "
          "you change a section below.",
    singleton=True,
    can_create=False,
    can_delete=False,
    fields=("hero_tag", "hero_title", "updated_label", "updated_on"),
    columns=(Column("hero_title", "Heading", link=True),),
    view_rank=roles.EDITOR,
    # A privacy policy is a legal statement about what Green Spark does with
    # people's information, so changing one takes a publisher.
    edit_rank=roles.PUBLISHER,
))


registry.register(Module(
    slug="policy-sections",
    pages=("privacy",),
    model=PolicySection,
    label="Policy section",
    label_plural="Policy sections",
    group="Privacy policy",
    icon="layers",
    blurb="The thirteen sections of the privacy policy. The contents list at "
          "the top of the page is built from these, so renaming one renames "
          "its own link.",
    fields=("title", "anchor", "body", "sort_order"),
    columns=(
        Column("title", "Section", link=True),
        Column("anchor", "Link", kind="muted"),
        Column("body_words", "Wording", kind="muted", sortable=False, truncate=60),
        Column("sort_order", "Order", align="center"),
    ),
    search_fields=("title", "anchor", "body"),
    ordering=("sort_order", "pk"),
    order_field="sort_order",
    per_page=30,
    view_rank=roles.EDITOR,
    edit_rank=roles.PUBLISHER,
    delete_rank=roles.ADMINISTRATOR,
))


# --- Settings ---------------------------------------------------------------

registry.register(Module(
    slug="carousel",
    pages=("home",),
    bands=("home.project_carousel",),
    model=CarouselSlide,
    label="Carousel card",
    label_plural="Home carousel",
    group="Home page",
    icon="page",
    blurb="The five project cards that slide across the home page.",
    fields=("title", "text", "project", "programme", "link_label", "registered",
            "sort_order"),
    inlines=(
        Inline(
            model=SlideBadge, label="Badge", label_plural="Badges",
            fields=("label", "variant", "sort_order"),
            fk_name="slide", order_field="sort_order", extra=1,
        ),
        Inline(
            model=SlideFact, label="Fact", label_plural="Facts",
            fields=("label", "value", "sort_order"),
            fk_name="slide", order_field="sort_order", extra=1,
        ),
    ),
    columns=(
        Column("title", "Card", link=True),
        Column("link_label", "Links to"),
    ),
    order_field="sort_order",
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="home-page",
    pages=("home",),
    model=HomePage,
    label="Home page",
    label_plural="Home page",
    group="Home page",
    icon="page",
    blurb="The hero: its wording, and the video behind it on computers and phones.",
    singleton=True,
    can_create=False,
    can_delete=False,
    fields=(
        "title", "welcome_tag", "welcome_text", "lead", "meet_label",
        "scroll_label", "heading", "pause_label",
        "hero_video_wide", "hero_poster_wide", "hero_video_tall", "hero_poster_tall",
    ),
    columns=(Column("title", "Headline", link=True),),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="videos",
    pages=("home", "about", "programme_rooftop_solar"),
    model=Video,
    label="Video",
    label_plural="Videos",
    group="Home page",
    icon="page",
    blurb="Meet GSSL and the Solar MRV platform: a cut for computers and one for "
          "phones, each at two sizes, with posters and captions.",
    can_create=False,
    can_delete=False,
    fieldsets=(
        ("The video", ("title",)),
        ("For computers (16:9)", ("web_1080", "web_720", "poster_web")),
        ("For phones (9:16)", ("mobile_1080", "mobile_720", "poster_mobile")),
        ("Captions", ("captions", "captions_mobile")),
    ),
    columns=(Column("title", "Video", link=True),),
    ordering=("pk",),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="site-settings",
    model=SiteSettings,
    label="Site settings",
    label_plural="Site settings",
    group="Settings",
    icon="page",
    blurb="The site's name, the picture used when a page is shared, and how many "
          "projects the Projects page shows per page.",
    singleton=True,
    can_create=False,
    can_delete=False,
    fields=("site_name", "legal_name", "abn", "default_og_image", "show_topbar", "projects_per_page"),
    columns=(Column("site_name", "Site name", link=True),),
    view_rank=roles.EDITOR,
    edit_rank=roles.PUBLISHER,
))


registry.register(Module(
    slug="contact",
    model=ContactDetails,
    label="Contact details",
    label_plural="Contact details",
    group="Settings",
    icon="inbox",
    blurb="The phone number, email and hours in the top bar and footer.",
    singleton=True,
    can_create=False,
    can_delete=False,
    fields=(
        "whatsapp_number", "phone_display", "email", "hours",
        "australia_address", "australia_map_url",
        "bangladesh_address", "bangladesh_map_url",
    ),
    columns=(Column("email", "Email", link=True),),
    view_rank=roles.EDITOR,
    edit_rank=roles.PUBLISHER,
))


registry.register(Module(
    slug="social",
    model=SocialLinks,
    label="Social links",
    label_plural="Social links",
    group="Settings",
    icon="people",
    blurb="Leave one empty and its icon disappears from the site.",
    singleton=True,
    can_create=False,
    can_delete=False,
    fields=("facebook", "youtube", "linkedin", "whatsapp", "x"),
    columns=(Column("id", "Social links", link=True),),
    view_rank=roles.EDITOR,
    edit_rank=roles.PUBLISHER,
))


registry.register(Module(
    slug="notice-bar",
    model=NoticeBar,
    label="Notice bar",
    label_plural="Notice bar",
    group="Settings",
    icon="warn",
    blurb="The strip above the header. It shows only between its two dates.",
    singleton=True,
    can_create=False,
    can_delete=False,
    fields=("enabled", "text", "link_label", "link_url", "starts_at", "ends_at"),
    columns=(Column("text", "Notice", link=True),),
    view_rank=roles.EDITOR,
    edit_rank=roles.PUBLISHER,
))


# --- Messages ---------------------------------------------------------------

registry.register(Module(
    slug="enquiries",
    model=Enquiry,
    label="Enquiry",
    label_plural="Enquiries",
    group="Messages",
    icon="inbox",
    blurb="Everything sent through the contact form. Nothing here is written by us.",

    # An enquiry is a visitor's own words: it is read, never edited. What
    # staff write -- whether it has been answered, and a note for whoever
    # picks it up next -- is the switch below and a small form on the detail
    # screen, so there is no form anywhere that could change the message.
    readonly=True,
    staff_fields=("notes",),
    extra={
        "exportable": True,
        "export_columns": [
            "created_at", "name", "email", "phone", "enquiry_type", "subject",
            "message", "handled", "notes", "emailed_at",
        ],
    },
    publish_field="handled",
    publish_text="Mark answered",
    unpublish_text="Reopen",
    publish_done="is marked answered",
    unpublish_done="is back in the queue",

    columns=(
        Column("created_at", "Received", kind="datetime"),
        Column("name", "From", link=True),
        Column("email", "Email", kind="email"),
        Column("subject", "About", kind="badge"),
        Column("enquiry_type", "They are", kind="muted"),
        Column("message", "Message", kind="muted", sortable=False, truncate=70),
        Column("emailed_at", "Emailed", kind="datetime"),
        Column("handled", "Answered", kind="bool", align="center"),
    ),
    search_fields=("name", "email", "phone", "message"),
    filters=(
        Filter("handled", "Answered", kind="bool"),
        Filter("subject", "About", choices=tuple(ENQUIRY_SUBJECTS)),
        Filter("enquiry_type", "They are", choices=tuple(ENQUIRY_TYPES)),
    ),
    ordering=("-created_at",),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="feedback",
    group="Messages",
    pages=("feedback",),
    model=Feedback,
    label="Feedback",
    label_plural="Feedback",
    icon="inbox",
    blurb="Comments, questions and grievances. Gold Standard asks for these to be "
          "kept and answered, so the reply is kept with the feedback.",

    # Same rule as an enquiry: what came in is read, never rewritten. The
    # status, the reply and the internal note are what Green Spark writes.
    readonly=True,
    staff_fields=("status", "reply", "notes"),
    publish_field="handled",
    publish_text="Mark answered",
    unpublish_text="Reopen",
    publish_done="is marked answered",
    unpublish_done="is back in the queue",
    extra={
        "exportable": True,
        "export_columns": [
            "reference", "created_at", "event", "stakeholder_type", "name",
            "organisation", "email", "phone", "message", "status", "reply",
            "handled", "emailed_at",
        ],
        # Handed over by a console view: these are not on the public web.
        "file_fields": ("attachment",),
    },
    columns=(
        Column("reference", "Reference", link=True),
        Column("created_at", "Received", kind="datetime"),
        Column("name", "From"),
        Column("about", "About", kind="muted", truncate=40, sortable=False),
        Column("stakeholder_type", "They are", kind="badge"),
        Column("status", "Status", kind="badge"),
        Column("attachment", "File", kind="bool", align="center", sortable=False),
        Column("handled", "Answered", kind="bool", align="center"),
    ),
    search_fields=("reference", "name", "organisation", "email", "phone", "message"),
    filters=(
        Filter("handled", "Answered", kind="bool"),
        Filter("status", "Status", choices=tuple(Feedback.STATUSES)),
        Filter("stakeholder_type", "They are", choices=tuple(STAKEHOLDER_TYPES)),
    ),
    ordering=("-created_at",),
    select_related=("event",),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
))


registry.register(Module(
    slug="email",
    group="Settings",
    model=MailSettings,
    label="Email",
    label_plural="Email",
    icon="inbox",
    blurb="Where a message from the contact form or the feedback form is sent, and "
          "who it comes from. A value set on the server wins over what is typed "
          "here.",

    singleton=True,
    can_create=False,
    can_delete=False,
    fields=("recipients", "from_email"),
    columns=(Column("from_email", "From", link=True),),
    view_rank=roles.ADMINISTRATOR,
    edit_rank=roles.ADMINISTRATOR,
))


# --- The programme's own records --------------------------------------------
#
# What an empty one of these lists says. "Previous data not showing" was
# asked of the Clients screen, so that is where the answer belongs.
EMPTY_HINT = (
    "These come from the old panel. The Dashboard says how to bring them over "
    "- until then the list is empty because nothing has been imported, not "
    "because nothing exists."
)
#
# Clients, surveys, products and sales: the menus the panel Green Spark had
# before carried, rebuilt here. These hold personal data -- a household's
# name, their NID, their phone number and the location of their home -- so
# they are kept above an editor's rank, and nothing here can be deleted by
# anyone below an administrator. The old panel's four field roles (admin,
# manager, field supervisor, field user) are not built; Phase 9 owns roles.

def region_choices():
    return [(str(pk), name) for pk, name in
            Region.objects.order_by("name").values_list("pk", "name")]


def division_choices():
    return [(str(pk), name) for pk, name in
            Division.objects.order_by("name").values_list("pk", "name")]


def photographs(model) -> Inline:
    """
    The photographs on a client, survey or sale: three upload boxes, as the
    old panel had ("Images, max 3 images").
    """
    return Inline(
        model=model,
        label="Photo",
        label_plural="Photographs",
        fields=("image", "caption", "sort_order"),
        order_field="sort_order",
        extra=PHOTOS_PER_RECORD,
        max_num=PHOTOS_PER_RECORD,
    )


registry.register(Module(
    slug="clients",
    group="Clients",
    model=Client,
    label="Client",
    label_plural="Clients",
    icon="people",
    blurb="Households the programme has registered: who they are, how they cook "
          "today, and when their stove was collected, installed and is next due "
          "to be monitored.",
    form_base=UpazilaPickForm,

    inlines=(photographs(ClientImage),),
    fieldsets=(
        ("The household", ("name", "date_of_birth", "sex", "national_id",
                           "contact_no_mobile", "email")),
        ("Where they live", ("address", "house_no", "village", "union", "upazila",
                             "region", "home_location_latitude",
                             "home_location_longitude")),
        ("Who is in the house", ("no_of_adult_household", "no_of_children")),
        ("How they cook now", ("cooking_device", "place_for_cooking",
                               "type_of_fuel_used", "times_cook_per_day")),
        ("The stove", ("type_of_green_ics_offered", "date_of_collection",
                       "date_of_installation", "date_of_scheduled_monitoring")),
        ("Who registered them", ("introducer_date", "representative_name",
                                 "representative_id", "area_manager",
                                 "field_supervisor", "field_user",
                                 "head_office_location")),
        # A step of its own: the signed form is what people come looking
        # for, and it was buried at the foot of "Who registered them".
        ("Signed form", ("pdf_file",)),
        ("Handling", ("status", "notes")),
    ),
    columns=(
        Column("name", "Household", link=True, style="title"),
        Column("where", "Where", kind="muted", truncate=40, sortable=False, style="place"),
        Column("region", "Region", style="region"),
        Column("contact_no_mobile", "Mobile", style="phone"),
        Column("representative_name", "Representative", kind="muted", truncate=28),
        Column("type_of_green_ics_offered", "Stove", kind="badge", style="tag"),
        Column("date_of_installation", "Installed", kind="date", style="date"),
        Column("date_of_scheduled_monitoring", "Monitor due", kind="date", style="due"),
        Column("status", "Status", kind="badge", style="status"),
    ),
    search_fields=("name", "national_id", "contact_no_mobile", "representative_name",
                   "village", "union",
                   "upazila", "address", "representative_name"),
    filters=(
        Filter("status", "Status", choices=tuple(RECORD_STATUSES)),
        Filter("region", "Region", lookup="region__pk", choices=region_choices),
        Filter("type_of_green_ics_offered", "Stove", choices=tuple(ICS_TYPES)),
        Filter("sex", "Male or female", choices=(("male", "Male"), ("female", "Female"))),
        Filter("installed", "Installed", kind="daterange", lookup="date_of_installation"),
    ),
    ordering=("-created_at", "-pk"),
    select_related=("region",),
    extra={
        "exportable": True,
        "empty_hint": EMPTY_HINT,
        "file_fields": ("pdf_file",),
        "form_button": "pdf_file",
        "form_button_legacy": "legacy_pdf",
        "map": {"lat": "home_location_latitude", "lng": "home_location_longitude",
                "label": "Client map view"},
        "export_columns": [
            "legacy_id", "name", "date_of_birth", "sex", "national_id",
            "contact_no_mobile", "email", "address", "house_no", "village",
            "union", "upazila", "region", "home_location_latitude",
            "home_location_longitude", "no_of_adult_household", "no_of_children",
            "cooking_device", "place_for_cooking", "type_of_fuel_used",
            "times_cook_per_day", "type_of_green_ics_offered",
            "date_of_collection", "date_of_installation",
            "date_of_scheduled_monitoring", "representative_name", "area_manager",
            "field_supervisor", "field_user", "status",
        ],
    },
    view_rank=roles.PUBLISHER,
    edit_rank=roles.PUBLISHER,
    delete_rank=roles.ADMINISTRATOR,
    drafts="name",
))


registry.register(Module(
    slug="surveys",
    group="Survey",
    model=Survey,
    label="Survey",
    label_plural="Surveys",
    icon="clipboard",
    blurb="Household surveys from the field. The signed form and the photographs "
          "are kept off the public web, like any other record of a named person.",
    form_base=UpazilaPickForm,

    inlines=(photographs(SurveyImage),),
    fieldsets=(
        ("The household", ("name", "household_address", "union", "upazila",
                           "client", "region")),
        ("The visit", ("survey_date", "surveyor_name", "latitude", "longitude")),
        ("Signed form", ("pdf_file",)),
        ("Who lives there", ("total_family_members", "total_female_members",
                             "total_male_members", "family_members_age_group",
                             "main_source_of_income", "meals_cooked_per_day")),
        ("How they cook", ("cooking_device_types", "place_for_cooking",
                           "type_of_fuel_used", "stove_burning_hours",
                           "other_stove_usage", "ash_disposal_method")),
        ("Fuel", ("quantity_fuel_month", "baseline_fuel_procurement", "other_fuel",
                  "quantity_other_fuel", "distance_to_collect_fuel",
                  "time_spent_collecting_fuel", "enough_fuel", "purchase_frequency",
                  "estimated_monthly_spending")),
        ("Anything else the questionnaire asked", ("extra",)),
    ),
    columns=(
        Column("survey_date", "Surveyed", kind="date"),
        Column("name", "Household", link=True),
        Column("where", "Where", kind="muted", truncate=40, sortable=False),
        Column("surveyor_name", "Surveyor", kind="muted"),
        Column("total_family_members", "People", kind="number", align="center"),
        Column("type_of_fuel_used", "Fuel", kind="muted", truncate=24),
        Column("pdf_file", "Form", kind="bool", align="center", sortable=False),
    ),
    search_fields=("name", "household_address", "union", "upazila", "surveyor_name"),
    filters=(Filter("region", "Region", lookup="region__pk", choices=region_choices),),
    ordering=("-survey_date", "-pk"),
    select_related=("region", "client"),
    extra={
        "exportable": True,
        "empty_hint": EMPTY_HINT,
        "file_fields": ("pdf_file",),
        "form_button": "pdf_file",
        "form_button_legacy": "legacy_pdf",
        "map": {"lat": "latitude", "lng": "longitude", "label": "Survey map view"},
    },
    view_rank=roles.PUBLISHER,
    edit_rank=roles.PUBLISHER,
    delete_rank=roles.ADMINISTRATOR,
    drafts="name",
))


registry.register(Module(
    slug="products",
    group="Product",
    model=Product,
    label="Product",
    label_plural="Products",
    icon="box",
    blurb="Stoves and anything else the programme distributes, and how many are "
          "on hand.",

    inlines=(
        Inline(
            model=ProductImage,
            label_plural="Photographs",
            fields=("image", "alt", "sort_order"),
            order_field="sort_order",
            extra=1,
        ),
    ),
    fields=("title", "quantity", "description"),
    columns=(
        Column("thumbnail", "Picture", kind="thumb", sortable=False),
        Column("title", "Product", link=True),
        Column("quantity", "In stock", kind="number", align="center"),
        Column("sales_count", "Sales", kind="number", align="center"),
        Column("description", "Description", kind="muted", truncate=50),
    ),
        prefetch_related=("images",),
    annotations=(("sales_count", Count("sales", distinct=True)),),
search_fields=("title", "description"),
    ordering=("title",),
    extra={"exportable": True, "empty_hint": EMPTY_HINT},
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.ADMINISTRATOR,
))


registry.register(Module(
    slug="raw-materials",
    group="Product",
    model=RawMaterial,
    label="Raw material",
    label_plural="Raw materials",
    icon="box",
    blurb="The parts the stoves are built from, and how many are on hand. A "
          "delivery adds to them; a sale takes one of each part its stove uses.",

    fields=("name", "quantity", "products", "description"),
    columns=(
        Column("name", "Raw material", link=True),
        Column("quantity", "In stock", kind="number", align="center"),
        Column("used_in", "Goes into", kind="muted", sortable=False),
        Column("description", "Description", kind="muted", truncate=50),
    ),
    search_fields=("name", "description"),
    ordering=("sort_order", "name"),
    order_field="sort_order",
    extra={"exportable": True},
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.ADMINISTRATOR,
))


registry.register(Module(
    slug="raw-material-deliveries",
    group="Product",
    model=RawMaterialDelivery,
    label="Delivery",
    label_plural="Raw material deliveries",
    icon="box",
    blurb="Parts received into a store. Saving one adds its parts to the raw "
          "materials' stock; changing or deleting it moves the difference.",

    inlines=(
        Inline(
            model=RawMaterialDeliveryItem,
            label="Part",
            label_plural="Parts delivered",
            fields=("material", "quantity"),
            extra=3,
        ),
    ),
    fields=("received_on", "product", "region", "remarks"),
    columns=(
        Column("received_on", "Received", kind="date", link=True),
        Column("product", "For", kind="muted"),
        Column("region", "Store", kind="muted"),
        Column("contents", "Parts", kind="muted", sortable=False, truncate=80),
        Column("remarks", "Remarks", kind="muted", truncate=30),
    ),
    search_fields=("remarks", "product__title", "region__name"),
    filters=(Filter("region", "Store", lookup="region__pk", choices=region_choices),),
    ordering=("-received_on", "-pk"),
    select_related=("product", "region"),
    extra={"exportable": True},
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.ADMINISTRATOR,
))


registry.register(Module(
    slug="sales",
    group="Sales",
    model=Sale,
    label="Sale",
    label_plural="Sales",
    icon="cart",
    blurb="One stove going to one household.",

    inlines=(photographs(SaleImage),),
    fieldsets=(
        ("The sale", ("client", "product", "region", "quantity", "price", "sold_on",
                      "status", "notes")),
        ("The installation", ("form_no", "installation_date", "green_ics_serial_no",
                              "installed_area", "next_monitoring_date",
                              "location_latitude", "location_longitude", "ics_code",
                              "pdf_file")),
        ("Who installed it", ("installer_name", "installer_id", "area_manager",
                              "head_office_location", "device_id")),
    ),
    columns=(
        Column("sold_on", "Sold", kind="date"),
        Column("product", "Product", link=True),
        Column("client", "Household", kind="muted"),
        Column("region", "Region", kind="muted"),
        Column("quantity", "Quantity", kind="number", align="center"),
        Column("status", "Status", kind="badge"),
    ),
    search_fields=("client__name", "product__title", "notes", "form_no",
                   "green_ics_serial_no", "installer_name"),
    filters=(
        Filter("status", "Status", choices=tuple(RECORD_STATUSES)),
        Filter("region", "Region", lookup="region__pk", choices=region_choices),
    ),
    ordering=("-sold_on", "-pk"),
    select_related=("client", "product", "region"),
    extra={
        "exportable": True,
        "empty_hint": EMPTY_HINT,
        "file_fields": ("pdf_file",),
        "map": {"lat": "location_latitude", "lng": "location_longitude",
                "label": "Sales map view"},
    },
    view_rank=roles.PUBLISHER,
    edit_rank=roles.PUBLISHER,
    delete_rank=roles.ADMINISTRATOR,
    drafts="client",
))


registry.register(Module(
    slug="divisions",
    group="Region",
    model=Division,
    label="Division",
    label_plural="Divisions",
    icon="layers",
    blurb="The eight divisions of Bangladesh, as the programme's records use them.",
    nav_parent="regions",

    fields=("name",),
    columns=(
        Column("name", "Division", link=True),
        Column("districts", "Districts", kind="number", align="center", sortable=False),
    ),
    search_fields=("name",),
    ordering=("name",),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.ADMINISTRATOR,
))


registry.register(Module(
    # Not "districts": that slug belongs to the ten the home page's map lights
    # up, and two different things with one address is how the wrong list gets
    # edited.
    slug="region-districts",
    group="Region",
    model=OpsDistrict,
    label="District",
    label_plural="Districts",
    icon="layers",
    blurb="Districts, under their division. Not the list the home page's map "
          "lights up — that is Home page › Districts.",
    nav_parent="regions",

    form_class=DistrictForm,
    columns=(
        Column("name", "District", link=True),
        Column("division", "Division", kind="muted"),
        Column("upazilas", "Upazilas", kind="number", align="center", sortable=False),
    ),
    search_fields=("name", "division__name"),
    filters=(Filter("division", "Division", lookup="division__pk", choices=division_choices),),
    ordering=("division__name", "name"),
    select_related=("division",),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.ADMINISTRATOR,
))


registry.register(Module(
    slug="upazilas",
    group="Region",
    model=Upazila,
    label="Upazila",
    label_plural="Upazilas",
    icon="layers",
    blurb="Upazilas, under their district.",
    nav_parent="regions",

    form_class=UpazilaForm,
    columns=(
        Column("name", "Upazila", link=True),
        Column("district", "District", kind="muted"),
    ),
    search_fields=("name", "district__name"),
    ordering=("district__name", "name"),
    select_related=("district",),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.ADMINISTRATOR,
))


registry.register(Module(
    slug="unions",
    group="Region",
    model=Union,
    label="Union",
    label_plural="Unions",
    icon="layers",
    blurb="Unions, under their upazila. The client and survey forms offer them by upazila.",
    nav_parent="regions",

    form_class=UnionForm,
    columns=(
        Column("name", "Union", link=True),
        Column("upazila", "Upazila", kind="muted"),
    ),
    search_fields=("name", "upazila__name"),
    ordering=("upazila__name", "name"),
    select_related=("upazila",),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.ADMINISTRATOR,
))


registry.register(Module(
    slug="villages",
    group="Region",
    model=Village,
    label="Village",
    label_plural="Villages",
    icon="layers",
    blurb="Villages, under their union. The client form offers them by union.",
    nav_parent="regions",

    form_class=VillageForm,
    columns=(
        Column("name", "Village", link=True),
        Column("union", "Union", kind="muted"),
    ),
    search_fields=("name", "union__name"),
    ordering=("union__name", "name"),
    select_related=("union",),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.ADMINISTRATOR,
))


registry.register(Module(
    slug="regions",
    group="Region",
    model=Region,
    label="Region",
    label_plural="Regions",
    icon="layers",
    blurb="Every working area, under the upazila, district and division it is in. "
          "Clients, sales and surveys are filed against a region.",

    form_class=RegionForm,
    columns=(
        Column("name", "Region", link=True),
        Column("division", "Division", kind="muted"),
        Column("district", "District", kind="muted"),
        Column("upazila", "Upazila", kind="muted"),
        Column("clients", "Clients", kind="number", align="center", sortable=False),
    ),
    search_fields=("name", "division__name", "district__name", "upazila__name"),
    filters=(Filter("division", "Division", lookup="division__pk", choices=division_choices),),
    ordering=("name",),
    select_related=("division", "district", "upazila"),
    view_rank=roles.EDITOR,
    edit_rank=roles.EDITOR,
    delete_rank=roles.ADMINISTRATOR,
))

# --- Settings ---------------------------------------------------------------

def role_choices():
    return Role.objects.order_by("name").values_list("group_id", "name")


registry.register(Module(
    slug="staff",
    model=User,
    label="Staff account",
    label_plural="Staff accounts",
    group="The Team",
    icon="people",
    blurb="Who can sign in to the console, and what each of them may do.",

    form_class=StaffForm,
    create_form_class=StaffCreateForm,
    columns=(
        Column("username", "Username", link=True),
        Column("email", "Email", kind="email"),
        Column("first_name", "First name"),
        Column("last_name", "Last name"),
        Column("is_active", "Active", kind="bool", align="center"),
        Column("last_login", "Last signed in", kind="datetime"),
    ),
    search_fields=("username", "email", "first_name", "last_name"),
    filters=(
        # The old panel had a list for each kind of account; this is that
        # list, and the menu links to it once per role.
        Filter("role", "Role", choices=role_choices, lookup="groups"),
        Filter("is_active", "Active", kind="bool"),
    ),
    ordering=("username",),

    # Accounts are an administrator's business, and nobody else's.
    view_rank=roles.ADMINISTRATOR,
    edit_rank=roles.ADMINISTRATOR,
    delete_rank=roles.ADMINISTRATOR,
    extra={
        # A super admin's account is changed by a super admin only: an
        # address changed by somebody else is a password reset sent to them.
        "locked": lambda account: account.is_superuser,
        # The password hash is never shown, not even read-only.
        "hidden_fields": ("password",),
    },
))


registry.register(Module(
    slug="roles",
    model=Role,
    label="Role",
    label_plural="Roles",
    group="The Team",
    icon="settings",
    blurb="What each kind of account may do, screen by screen. Give someone a "
          "role on their staff account.",

    form_class=RoleForm,
    columns=(
        Column("name", "Role", link=True, style="title"),
        Column("summary", "Allows", sortable=False),
        Column("validator_panel", "Validator panel", kind="bool", align="center"),
        Column("holders", "Accounts", kind="number", align="center", sortable=False),
        Column("description", "Who it is for", kind="muted", truncate=80, sortable=False),
    ),
    search_fields=("name", "description"),
    ordering=("name",),
    select_related=("group",),

    # Whoever can change roles can make themselves anything.
    view_rank=roles.ADMINISTRATOR,
    edit_rank=roles.ADMINISTRATOR,
    delete_rank=roles.ADMINISTRATOR,
))


registry.register(Module(
    slug="activity",
    model=AuditEntry,
    label="Activity entry",
    label_plural="Activity",
    group="The Team",
    icon="history",
    blurb="Every change made in the console, who made it and when.",

    readonly=True,
    can_create=False,
    can_delete=False,
    columns=(
        Column("at", "When", kind="datetime", link=True),
        Column("actor_label", "Who"),
        Column("action", "Did", kind="badge"),
        Column("module", "In", kind="muted"),
        Column("object_label", "To", truncate=60),
        Column("note", "Note", kind="muted", sortable=False, truncate=50),
    ),
    search_fields=("actor_label", "object_label", "module", "note"),
    filters=(
        Filter("action", "Action", choices=tuple(AuditEntry.ACTIONS)),
    ),
    ordering=("-at",),
    select_related=("actor",),
    view_rank=roles.ADMINISTRATOR,
))
