"""
The content models.

Split by area so the file never becomes the 2,000-line module every Django
project grows. Phase 2 lands the site map, the hideable sections and the four
settings records; the rest arrive with their phases (see CMS-PLAN.md §6).
"""

from .about import (
    AboutPage, AboutStat, Audience, CareerArea, JobOpening, VisionAttribute,
)
from .carousel import CarouselSlide, SlideBadge, SlideFact
from .events import Event, EventAgendaItem, EventSlide, EventStep
from .faq import FaqGroup, FaqItem, FaqPage
from .gallery import Album, AlbumImage
from .home import ApproachItem, Counter, District, HomePage
from .news import Post, PostCategory, PostSection
from .pages import Page, Section, SectionVisibility
from .privacy import PolicySection, PrivacyPage
from .programmes import Programme, ProgrammeAttribute, ProgrammeStep
from .projects import Project, ProjectAttribute, ProjectImage, ProjectParagraph
from .site import ContactDetails, MailSettings, NoticeBar, SiteSettings, SocialLinks
from .team import TeamGroup, TeamLeader, TeamPage
from .videos import Video
from .why import WhyGsslPage, WhyItem

__all__ = [
    "Video",
    "AboutPage",
    "AboutStat",
    "Album",
    "AlbumImage",
    "ApproachItem",
    "Audience",
    "CareerArea",
    "ContactDetails",
    "Counter",
    "District",
    "Event",
    "EventAgendaItem",
    "EventSlide",
    "EventStep",
    "FaqGroup",
    "FaqItem",
    "FaqPage",
    "CarouselSlide",
    "HomePage",
    "JobOpening",
    "MailSettings",
    "SlideBadge",
    "SlideFact",
    "NoticeBar",
    "Page",
    "PolicySection",
    "Post",
    "PostCategory",
    "PostSection",
    "PrivacyPage",
    "Programme",
    "ProgrammeAttribute",
    "ProgrammeStep",
    "Project",
    "ProjectAttribute",
    "ProjectImage",
    "ProjectParagraph",
    "Section",
    "SectionVisibility",
    "SiteSettings",
    "SocialLinks",
    "TeamGroup",
    "TeamLeader",
    "TeamPage",
    "VisionAttribute",
    "WhyGsslPage",
    "WhyItem",
]
