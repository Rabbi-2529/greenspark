# Green Spark website — plan to make it fully dynamic

**Goal.** Every word, number, photo and video on the public site becomes editable
by Green Spark staff through an admin panel of our own, built in the site's own
theme. The public site must not change: same markup, same CSS, same JS, same
rendered HTML.

**Stack.** Python + Django 5.2 LTS + SQLite3 (already in place), Pillow for image
renditions. No new runtime services. No CDN.

---

## 1. What "without changing the frontend" means here

Making content dynamic means editing templates — there is no way around that.
What must not change is the **output**. So the rule for every phase is:

> Literal text and literal markup in a template may be replaced by a variable
> or a `{% for %}` over the same shape. Nothing else may change: no new
> classes, no restructured elements, no reordered attributes, no new wrappers.

This is enforced mechanically, not by eye — see Phase 0's parity harness. If a
phase changes one byte of rendered HTML that was not meant to change, CI fails.

The design build that was in `green-spark-website/` was the reference for what
the output must look like. It was removed on 3 December 2026 and is in git
history at `aa3a2c5`; its README is `docs/design-build-README.md`.

---

## 2. What is hardcoded today

| Where | Size | What is in it |
|---|---|---|
| `apps/website/pages.py` | 104 lines | The site map: 22 pages, route, template, nav key, LIVE/UNLISTED/OFFLINE |
| `apps/website/content.py` | 239 lines | 7 projects as frozen dataclasses, 2 programmes, badge classes |
| `templates/` | 41 files, 703 KB | All page copy, headings, stats, FAQ, team, events, gallery, footer, contact details |
| `static/img/photos/` | 133 files | Every photo, pre-rendered at 480/600/960/1600 in jpg + webp |
| `static/video/` | 31 files | Hero videos (wide + tall, WebM + MP4) and section clips |
| `apps/website/models.py` | 54 lines | `Enquiry` only — the single existing model |
| `apps/website/admin.py` | 33 lines | One `django.contrib.admin` ModelAdmin for enquiries |

The design build already did the hard part of the analysis for us: every
repeatable block in the templates is wrapped in `<!-- loop:start NAME -->` /
`<!-- loop:end NAME -->`, and `docs/design-build-README.md` §7–§8 is a CMS
field map naming the fields each one needs. There are **35 distinct loops**
across 20 templates. That inventory is the content model, and it is reproduced
in §4 below.

---

## 3. Architecture

Three apps instead of one, so the public site stays thin and the panel stays
generic:

```
apps/website/     The public site. Views, URLs, templates, the Enquiry model.
                  Loses pages.py and content.py; gains nothing else.
apps/content/     The CMS. All content models, split into modules:
                    models/site.py       settings, contact, social, notice bar, pages
                    models/programmes.py programmes and their attributes/steps
                    models/projects.py   projects, paragraphs, attributes, gallery
                    models/home.py       hero slides, highlights, counters, districts
                    models/editorial.py  posts, events, albums, FAQ, team, careers
                    models/media.py      MediaImage / MediaVideo + renditions
                    models/audit.py      revisions, audit log
apps/console/     The custom admin panel. Own URLs, own auth views, own
                  templates and CSS, own CRUD framework. Mounted at /office/.
```

`django.contrib.admin` stays available as a safety net until the panel reaches
parity, then comes out of `INSTALLED_APPS` in Phase 10.

**Panel URL.** `CONSOLE_URL` env var, default `office/`, same pattern as the
existing `DJANGO_ADMIN_URL`. The CSP middleware must learn this prefix.

---

## 4. Content model inventory

Every loop marker in the templates, mapped to the model that will feed it.
Singletons are one-row models edited as a single form, not a list.

### Singletons

| Model | Feeds | Fields |
|---|---|---|
| `SiteSettings` | base, meta | site name, default OG image, Meet GSSL video + poster, ABN |
| `ContactDetails` | topbar, footer, enquire | AU address + map link, BD address + map link, WhatsApp/phone, email, hours per office with time zone |
| `SocialLinks` | topbar, footer | facebook, youtube, linkedin, whatsapp, x — empty value hides the icon |
| `NoticeBar` | notice bar | text, link, window start/end, active |
| `HomePage` | `home.html` | hero title/subtitle/buttons, hero video (wide + tall, WebM + MP4), intro eyebrow/heading/body, every section heading and eyebrow |
| `AboutPage` | `about.html` | vision block, approach block, careers intro and empty-state text |
| `WhyGsslPage` | `why_gssl.html` | intro, lead copy |
| `EnquirePage` | `enquire.html` | intro copy, thank-you copy, enquiry type and subject choices |
| `PrivacyPage` | `privacy.html` | rich text body, retention periods, last-updated date |

### Collections

| Loop marker(s) | Model | Key fields |
|---|---|---|
| `programmes`, `other-programmes` | `Programme` | title, slug, stage, stage_step (Concept/Feasibility/Pilot/Active), summary, body, icon, image, priority, sort_order, show_on_website, animation strip + card |
| `programme-attributes` | `ProgrammeAttribute` | programme FK, icon, title, text, sort_order |
| `process-steps` | `ProgrammeStep` | programme FK, title, text, sort_order |
| `projects`, `related-projects` | `Project` | slug, title, summary, location, stage, programme FK, gs_id, standard, proponent, status_label, status_note, card_badge, stove_detail, hero image, sort_order |
| `project-description` | `ProjectParagraph` | project FK, body, sort_order |
| `project-attributes` | `ProjectAttribute` | project FK, icon, title, details |
| `project-gallery` | `ProjectImage` | project FK, image, alt, caption, sort_order |
| — (filter chips) | `ProjectTag` | slug, label, badge class |
| `impact-counters` | `Counter` | label, value, suffix, as_of date, note, published, sort_order |
| `areas` | `District` | division, name, highlighted, is_base, sort_order |
| `approach-highlights`, `approach-attributes` | `ApproachItem` | kind (highlight/attribute), icon, title, text, sort_order |
| `vision-attributes` | `VisionAttribute` | icon, title, text, sort_order |
| `audiences`, `why-audiences` | `Audience` | scope, icon, title, text, sort_order |
| `benefits` | `Benefit` | programme FK, icon, title, text, sort_order |
| `why-reasons`, `why-steps` | `WhyItem` | kind, icon, title, text, sort_order |
| `faq`, `faq-groups` | `FaqGroup` + `FaqItem` | group title, question, answer, programme FK (nullable), sort_order |
| `team-leaders`, `team-groups` | `TeamLeader`, `TeamGroup` + `TeamMember` | name, role, photo, bio, group, sort_order |
| `career-areas`, `job-openings` | `CareerArea`, `JobOpening` | title, location, type, summary, closing date, apply link/email, published |
| `events`, `related-events` | `Event` | type, title, slug, start/end, venue, district, language, organiser, feedback window, summary, body, documents, status |
| `agenda` | `EventAgendaItem` | event FK, time, title, text, sort_order |
| `participation`, `feedback-steps` | `EventStep` | event FK, kind, title, text, sort_order |
| `albums` | `Album` | title, slug, summary, cover image, published, sort_order |
| `gallery-images` | `AlbumImage` | album FK, image, alt, caption, sort_order |
| `posts`, `latest-posts`, `related-posts` | `Post` + `PostCategory` | title, slug, category, excerpt, cover, body, author, published_at, reading time, featured, published |
| hero | `HeroSlide` | image, video (wide + tall), headline, text, button label + link, alt, active, sort_order |

### Infrastructure models

| Model | Purpose |
|---|---|
| `Page` | Replaces `pages.py`. name, route, template, nav key, status (LIVE/UNLISTED/OFFLINE), `<title>`, meta description, canonical override. URLs and `sitemap.xml` build from this. |
| `MediaImage` | One upload, many renditions. Stores the original and the generated 480/600/960/1600 jpg + webp set, with alt text and credit. |
| `MediaVideo` | MP4 + WebM pair with a poster frame. |
| `Revision` | A JSON snapshot per save, per object, with author and timestamp. Restorable. |
| `AuditEntry` | Who changed what, when, and the field-level diff. |
| `Feedback` | The feedback form the design build never wired up: event FK, stakeholder type, name, organisation, contact, message, attachment, consent, reference, status, reply. |
| `Enquiry` | Already exists. Moves from `django.contrib.admin` into the panel. |

Roughly **38 models**. Most are small ordered lists of `icon / title / text`,
which is why the panel needs one good generic inline editor rather than 38
bespoke screens.

---

## 5. The parity harness (the thing that makes this safe)

Before any model exists:

1. `manage.py snapshot_pages` renders every published page plus all 7 project
   pages and writes them to `apps/website/tests/golden/<name>.html`.
2. A new test renders the same pages and asserts byte-equality with the golden
   file, after masking the CSRF token and any nonce.
3. The goldens are committed. They are the contract.

From then on, every phase follows the same loop: move content into the database,
seed it from the values that were in the template, re-run the tests. A diff in
the golden comparison means the migration was lossy — fix it, do not update the
golden. The golden file changes only when Green Spark asks for a content change,
and then the diff in the pull request shows exactly what visitors will see
differently.

This also protects the 58 tests already in `apps/website/tests.py`, which check
nav state, CSP safety, unique titles, sitemap membership, offline pages and the
Gold Standard claims. They keep running unchanged.

---

## 6. Phases

Each phase ends with: migrations applied, content seeded, 58 + N tests green,
golden HTML unchanged, `check_static_refs.py` clean.

### Phase 0 — Foundations

- Create the venv, install requirements, run the existing 58 tests, confirm green.
- Add Pillow to `requirements.txt`.
- Build the parity harness above.
- Create `apps/content` and `apps/console` skeletons; wire `INSTALLED_APPS`,
  `CONSOLE_URL`, and teach `SecurityHeadersMiddleware` the panel prefix.
- Serve `MEDIA_URL` in dev; add the `location /media/` block to `deploy/nginx.conf`
  with the same cache headers static gets.
- Image pipeline: `MediaImage` + a Pillow renditions service that turns one
  upload into the exact `-480/-600/-960/-1600` x `jpg`/`webp` set the templates
  expect, plus a `manage.py import_static_photos` that ingests the 133 existing
  photos so nothing is orphaned when templates switch over.
- Extend `check_static_refs.py` to also prove every media reference resolves.

### Phase 1 — The admin panel shell — **built, except FullCalendar and SortableJS**

Done and tested (79 console tests; `apps/console/`, `templates/console/`,
`static/console/`). The one piece still open is the vendored UI libraries,
marked below.

The panel, with no content models behind it yet:

- Own auth: login, logout, password change, idle timeout, staff-only access,
  three roles (Editor, Publisher, Administrator). Login is rate-limited and
  never reveals whether an address exists.
- Layout in the site's own theme: sidebar, topbar, breadcrumbs, dashboard.
  Built on `static/css/tokens.css` — the same `--gs-*` palette, Open Sauce Sans,
  leaf green and spark lime — in a new `static/console/css/console.css`. The
  panel looks like the site, not like Django.
- **Still open.** Vendored UI libraries, self-hosted under
  `static/console/vendor/<name>-<version>/` because the CSP is `'self'` only and
  the design build forbids third-party loads: **Select2** for every relation and
  multi-select, **DataTables** in server-side mode for every list, **FullCalendar**
  for the events calendar, **SortableJS** for drag ordering, and one small
  rich-text editor for the few long-form fields.

  This needs the files downloaded and committed, so it waits for a go-ahead.
  Nothing depends on it: every list is already searched, filtered, sorted and
  paginated **on the server**, every select is a real `<select>`, and ordering
  already works by dragging. The libraries are an upgrade on top of screens that
  work without them — which is also why the console still works with JavaScript
  off. `console:data` already answers DataTables' own parameters
  (`draw`, `start`, `length`, `search[value]`, `order[0][column]`), so turning
  the table on is a JavaScript change with no Python behind it.
- A generic CRUD framework: register a model, get a server-side DataTables list
  with search and filters, a themed form, inline formsets with drag ordering, a
  media picker, publish/unpublish, delete with a real confirmation, and an audit
  entry on every write.
- Dashboard: unread enquiries, unpublished drafts, counters past their "as of"
  date, recent changes.

**Every list in the menu has a Create beside it**, the way that panel had
"Survey List" and "Create Survey" side by side: adding one is the other half
of what a menu is for, and going in through the list to reach the button is a
step for nothing. A record there is only one of has neither -- its single
entry opens its form.

**The menu lists every list.** For a while it did not: a module that belonged
to a page was reachable only by going in through that page, on the reasoning
that listing it in both places was the same menu twice. Green Spark asked for
the other arrangement in their own words — Gallery in the side menu with
Album and Image under it, the images listed with an upload button at the top
and edit and delete on each row, and the same for Projects, Events and the
FAQ. So the sidebar groups every module by the part of the site it belongs
to, and a test walks the registry and fails if any module is missing from it.

**The order, which took three goes to get right**, because each correction
came back in Green Spark's own words:

- **Web last, and shut unless you are in it.** It was first and always open:
  twenty-three pages, which pushed everything else below the fold. That is
  what "web show in last ... than always open the web" was about. The panel
  they had before ended with Web too.
- **The programme's own records first** — Clients, Survey, Product, Sales,
  Region — then the website's content, then Messages, Settings, People, then
  Web. That is the order that panel used.
- **FAQ, Privacy policy and Messages are menus of their own.** They were
  moved into Settings and that was wrong: "take in another option, not
  Setting", each with its own entries beneath it the way Settings has. FAQ
  reads FAQ page, FAQ list, Create question, then the topics — the list
  somebody opens daily above the one they set up once.

A page screen under Web is the page's own settings: its address, browser
title, search description, status and bands, with links to its content at the
foot.

**Still to vendor**: FullCalendar (the events month view) and SortableJS.
jQuery, Select2, DataTables and CKEditor are in `static/console/vendor/`.
Nothing here downloads anything without asking first.

### Phase 2 — Site map, hideable sections and settings — **mostly built**

Done: the parity harness, the `Page` and `Section` models, all 84 section
switches, and the console screens. Still open: the four settings records are
modelled and editable but do not yet feed the templates — see the end of this
section.

- **The parity harness** (Phase 0's, built here because this is the first phase
  that touches a template). 24 golden files under `apps/website/golden/`,
  compared byte for byte by `GoldenHtmlTests`. Verified to have teeth: a
  one-character change fails it and names the page, line and column.
- **`Page`** — title, search description, share image and status, read per
  request. **Routes stay in `apps/website/pages.py`**: a URLconf is built once
  at startup, so reading routes from the database would break a fresh install
  before `migrate` and would not pick up a change without a restart. Routes are
  structure; the wording and the status are content. A page with no row falls
  back to the code map, so the site serves even with an empty table.
- **`Section`** — one row per band of each page, 84 of them, each with the
  wording it carries so staff can tell which is which. Templates wrap each
  `<section>` in `{% if sections.<key> %}`, hard against the markup so a shown
  section renders byte for byte what it did before. **An unknown key means
  shown**, so a typo or a missing row can never silently delete a band.
- **Four bands that were hidden in code** (`{% comment %}` on the home page's
  district map, news and events, and the cookstove page's district map) are now
  switches, off by default, each carrying the reason it is off. Hiding them no
  longer needs a deploy.
- Console screens: Pages, Page sections, Site settings, Contact details, Social
  links, Notice bar. Singleton records open their form directly instead of a
  list with one row in it.

**Still open — the settings records do not feed the site yet.** `SiteSettings`,
`ContactDetails`, `SocialLinks` and `NoticeBar` exist, are seeded with the
values the templates already carry, and can be edited in the console, but the
chrome still reads its own hard-coded copies. Editing them changes nothing on
the site until these are switched over:

- `site_topbar.html` — phone, email, hours
- `social_links.html` — the icon list, driven by which addresses are filled in.
  Note this one legitimately changes the golden files: the partial carries an
  HTML comment (`<!-- twitter: URL empty … -->`) that a dynamic version drops.
- `contact_details.html` and `site_footer.html` — the two office addresses
- `page_meta.html` — title, description and share image from the `Page` row
  (the rows already hold the right values)
- the notice bar, which has no markup on the site yet

### Phase 3 — Programmes and Projects — **built**

- Models: `Programme`, `ProgrammeAttribute`, `ProgrammeStep`, `Project`,
  `ProjectParagraph`, `ProjectAttribute`, `ProjectImage`. The model mirrors the
  frozen dataclass property for property (`filters`, `badge_class`,
  `is_registered`, `programme_label`, `programme_url_name`, `description`), so
  the card and the detail page read the same names and barely moved.
- All 7 rows of `content.py` copied in by migration, paragraphs included, and
  `content.py` deleted. Its data is frozen in `apps/content/seed_projects.py`
  so the migration still replays on an empty database (verified).
- `projects.html`'s hand-written grid is now a loop; `project_detail.html` and
  the related-projects list are database-driven. All 24 pages byte-identical.
- Gold Standard claims stay guarded: `is_registered` is derived from `gs_id`,
  and the model refuses an ID that is not a Gold Standard one.
- Console: Projects (with inline paragraphs, key details and photos) and
  Programmes (with a "show on the site" switch).

**Three things the parity test caught**, each of which would have quietly
changed the live site:

- The rooftop card on the Projects page carried a **shorter summary** than the
  project's own. Stored as `card_summary` and used on the grid only, so the
  card still says what it said.
- `stove-manufacturing` has **no 1600px photo**. The hand-written card knew;
  a shared partial did not, and would have pointed at a missing file.
  `photo_has_large` is set from what is actually on disk.
- `data-programme` is the programme **key**, not its name — the colour hook
  would have broken on every project page.

**Not done:** the six programme templates were *not* collapsed into one
slug-driven view. They differ in structure (rooftop has a platform video and a
steps band, water has steps, the other three have neither), so one template
would be a pile of conditionals for no gain to Green Spark. They stay as six.

**Not done:** the home page's project carousel is still hand-written. It is a
different component from the grid — `fcard` markup, only 5 of the 7 projects,
and slide indices in `aria-label="1 of 5"` — so it needs its own pass.

### Phase 4 — Home page and impact data — **built**

Done:

- Models `ApproachItem`, `Counter` and `District`, seeded from the page's own
  wording, with console screens for each.
- **Both approach bands on the home page are database-driven** and byte-identical:
  the expanding “Why Green Spark” cards and the “A holistic approach” points
  (the band in the screenshot that started this). Neither stores a card number,
  an open/closed flag or a reveal delay — those follow from the order the rows
  are in, so reordering in the console cannot put them out of step. There is a
  test that reorders the cards and checks the open one moves with them.
- Counters carry an “as of” date and an **approval** flag, and all six are
  seeded unapproved, because README §11 lists every one as sample data awaiting
  Green Spark's sign-off. Approving a figure needs the publisher role, not the
  editor role: a number on that page is a claim about impact.

- **The impact figures and the district map are database-driven** on both the
  home page and the cookstove programme page, which share the band through
  `ImpactBandMixin`. Only approved figures are listed, so as shipped the band
  renders no numbers at all — that is the point of the approval flag.
  A figure with no number yet (`is_pending`) is badged “Published once
  measured” rather than animating to zero.

  Both bands are hidden, so the golden harness could not see them and could
  not prove the loops were faithful. Instead the band was switched on and
  every figure approved in a scratch database, both pages recorded, the
  templates rewired, and the pages re-rendered under the same conditions:
  **byte for byte identical**, 213,998 and 214,072 bytes. The database was
  then put back as it ships.

- **The hero is a `HomePage` singleton**: the headline, the welcome line, the
  lead, the button and scroll labels, the hidden `<h1>` and the video. One
  `video_name` drives all six files — `<name>-poster.jpg/.webp`,
  `<name>.webm/.mp4` and the `-mobile` pair — including the two preload hints
  in `<head>`, which would otherwise keep pointing at the old poster and
  fetch a file that is no longer used. The hero band is visible, so the
  golden harness proved this one directly: all 26 pages still match.

  No `HeroSlide`. The plan assumed a slideshow; there is one hero with a
  background video, and a model for slides that never have more than one row
  is a worse thing to hand Green Spark than a form with nine fields on it.

- **The project carousel** is `CarouselSlide`, with its badges and its three
  facts as inline rows. It is not the Projects grid filtered: it shows five of
  the seven, in a chosen order, with shorter copy, facts picked per card
  (“Stoves: 20,000+ installed”, “Visits: Every year”) and one card pointing at
  a programme rather than a project. The slide number, the active flag and the
  Gold Standard registry link are all derived — from row order and from the
  project's own `gs_id` — so reordering cannot put them out of step. A card
  saved before its target is chosen renders without a link rather than taking
  the home page down with a `NoReverseMatch`; there is a test for that.

Still open:
- The intro band below the hero. Its reveal paragraph contains a `<mark>`
  element, so making it editable means first deciding how much HTML an editor
  may type — which is Phase 9's question, not this one's.
- The Bangladesh map SVG hard-codes its ten active districts as
  `class="bd-map__district is-active"`. The district *list* is now dynamic;
  the map's highlighting is not, so a district added in the console appears
  in the list but does not light up on the map.

### Phase 5 — About, Why GSSL, Team, FAQ, Careers, Privacy — **built**

All six pages read from the database, and all 26 pages are still byte-identical
to the golden HTML. Nothing was re-recorded at any point in this phase.

**Two pieces of shared machinery had to come first**, because Phases 3 and 4
never needed them:

- **An icon library** (`apps/content/icons.py`). Four of this phase's loops
  carry an inline SVG icon; the loops Phase 4 wired had none. Every icon on the
  site is one drawing twice — a stroke path and a second, slightly offset
  "echo" path the CSS fades behind it — so an icon is a *pair* of paths. All 35
  used across the site are keyed by the design build's own names (`users`,
  `handshake`, `flask`, …), matched one for one against
  `green-spark-website/assets/img/icons` (in git history at `aa3a2c5`); the
  echo paths are not in those files
  and were read off the templates. A content row stores the name and the
  template asks it for `icon_path` / `icon_echo`. An empty or unknown name
  yields empty strings and the icon wrapper drops out, rather than an empty
  `<svg>`. One test walks every template and fails if it finds an icon the
  library cannot draw.

  Not an upload and not a markup field: an icon is part of the design, not part
  of the words, and the same handful recurs across the site — the people icon
  five times, the spanner three — so paths on each row would mean many copies
  of one drawing and a correction that only landed on one of them.

- **A limited-HTML field** (`apps/content/richtext.py`), which answers the
  question Phase 4 deferred. Phase 4 left the home page's intro paragraph in
  the template because it contains a `<mark>`, and called "how much HTML may an
  editor type" a Phase 9 question. Phase 5 could not: a privacy policy is prose
  with emphasis and lists, and six of the twenty FAQ answers contain a link.

  Answered narrowly. A whitelist of ten tags (`a br em li mark ol p span strong
  ul`), checked when the record is saved, so the console names the tag or
  attribute it refused. `span` may carry only `class="visually-hidden"`.
  Rendering re-emits rather than passing through, so content written straight
  into the database still cannot carry a script, a style or an event handler.
  And internal links are route names — `href="route:enquire"` resolves through
  `reverse()` at render time — because routes stay in code here, so an answer
  cannot be left pointing at a page that has moved; a link to a route that has
  gone renders as its own words rather than raising `NoReverseMatch`.

  This also unblocks the home page's intro band, which Phase 4 left open. It
  was not done here, because the home page is Phase 4's and this phase had six
  of its own.

**Models built**: `AboutPage`, `AboutStat`, `VisionAttribute`, `Audience`,
`CareerArea`, `JobOpening`, `WhyGsslPage`, `WhyItem`, `TeamPage`, `TeamLeader`,
`TeamGroup`, `FaqPage`, `FaqGroup`, `FaqItem`, `PrivacyPage`, `PolicySection`.
`ApproachItem` gained an `icon` and a third kind. Sixteen console modules, taking the console to 32.

**What is derived rather than stored.** This is the part worth reading before
changing any of it:

- **The FAQ accordion ids.** Each item carries an `aria-expanded`, an
  `aria-controls`, an `id` and an `aria-labelledby` that must agree, and on the
  FAQ page they run `faq-0` to `faq-19` **across all five topics**, not from
  zero within each one. `number_questions` works the number out from the row's
  position when the page renders, so reordering a topic, reordering a question
  or moving a question between topics renumbers everything after it and the
  aria wiring follows. Stored, that would be an editor's problem and a silent
  one: a mismatched `aria-controls` breaks the accordion only for someone using
  a screen reader. A Django template cannot count across nested loops, so
  `FaqGroup.with_questions()` does it in two queries. Which panel starts open
  is derived the same way — exactly one per page, the first.
- **Both pages' in-page contents lists.** The FAQ topic nav and the privacy
  policy's thirteen-entry table of contents are rendered from the same rows as
  the headings below them, so renaming a section renames its own link. The way
  a policy page actually goes wrong is a heading edited and the link to it left
  behind.
- **Why GSSL's six reason cards stagger per row of three**, not up the whole
  list: the grid is `attr-grid--3`, so the markup is `""`, `d1`, `d2`, `""`,
  `d1`, `d2`. That is a `{% cycle %}`, not `forloop.counter0`, and a test pins
  all six classes. The single-column `attr-list` bands (vision points, areas of
  work, what each partner can expect) do count up the list, which is why they
  use `forloop.counter0` — the two look the same at three rows and diverge at
  four.
- **`process--4`** is not decoration: `flow.css` maps it to `--steps: 4`, the
  number of columns the steps are laid out in. It follows the number of steps
  now. Outside 3–6 the class is undefined and the grid falls back to
  `var(--steps, 6)` — a layout wobble, not a broken page.
- **A team leader's initials.** The circle held `PR` as a literal; it holds the
  initials worked out from `Pankaj Rajbangshi`, so correcting a spelling
  corrects the circle. There is an override field, empty as shipped, for the
  names the rule gets wrong: an honorific first, a mononym, a name that reads
  better with three letters.
- **A role's "Manikganj, Bangladesh · Full time" line**, composed from two
  optional fields and absent when both are empty. The privacy policy's date is
  one field rendered twice, as `datetime="2026-11-25"` and "25 November 2026".

**Deviations from this plan, and why:**

- **No `TeamMember`.** The plan asked for `TeamGroup` + `TeamMember`. There is
  nowhere on the page for a member to go: the teams band is five headed
  paragraphs about how the work is divided, and the design build's markup has
  no list of people under a team anywhere in it. A model for rows nothing
  renders is a worse thing to hand Green Spark than no model. If named staff
  under each team are wanted later, that is a markup decision first.
- **No shared `Audience` scope across two pages.** The plan put About's partner
  grid and Why GSSL's "what each partner can expect" on one model with a
  `scope` field. They share no markup — About's cards carry an icon and a
  different card entirely — so a scope field would have produced one console
  list in which half the rows could not be used on either page. Why GSSL's
  three are a third kind of `WhyItem`; About's six are `Audience`.
- **About's "Our approach" is a third kind of `ApproachItem`**, which *is* what
  the plan asked for and was right: they are the home page's cards said again,
  and the only difference is the icon.
- **The privacy policy is sections, not one body.** The plan asked for one
  rich-text body plus retention fields. Thirteen rows is what makes the
  contents list derivable (above). There is no retention field either: "how
  long we keep it" is one of the thirteen, written as prose, and splitting that
  sentence into a number and a unit would not survive its first reading by a
  lawyer.
- **`AboutStat` is not `Counter`.** The three figures beside "Who we are" — 2
  offices, 3 countries, 2 registered phases — are facts about the company. A
  `Counter` is a claim about impact that a publisher approves and that animates
  up to a number, and it renders in the impact band. Mixing them would have put
  "2 offices" among the impact figures.
- **`Module.fieldsets` now works.** It had been declared and documented in the
  registry since Phase 1 and never read: the only way to group a form's fields
  was a form subclass carrying nothing else. `AboutPage` has twenty fields
  across six bands and five more page singletons arrived in this phase, so the
  registry derives a module's field list from its fieldsets and hands them to
  the generated form. That is what "one good generic editor rather than 38
  bespoke screens" was supposed to mean.

**Careers keeps its empty state, and that is what ships.** `JobOpening` is
seeded empty, so the band shows its "no open roles right now" paragraph and the
two buttons exactly as before — which is the case the golden harness proves.
The design build never drew a role (its `job-openings` loop is empty in the
frozen build too), so the markup for one is new and uses only classes the site
already has; tests cover the populated case, including a role with no location,
no closing date and no way to apply yet, each rendering without an empty
element rather than with one.

**The cookstove page's FAQ came too.** Its six questions are `FaqItem` rows
against the programme — the plan's nullable `programme` FK — found by the route
the programme points at, so the other five programme pages pick theirs up the
same way. They are not a filtered view of the FAQ page's twenty: it asks
several of the same things in shorter words and one thing the FAQ page does not
ask at all. A question may belong to a topic, to a programme or to both; one
with neither is listed in the console as "Not shown anywhere yet" rather than
hidden. The accordion item markup is one partial, included by both pages:
nineteen attributes of interlocking aria wiring, which in two places would
eventually have come apart.

**Still open, in priority order:**

1. **The console can edit a page's browser title and search description, and
   nothing happens.** `Page.title`, `Page.meta_description` and `Page.og_image`
   are seeded, listed and editable under Pages — and no site template reads
   them. All 25 pages pass literals to `partials/page_meta.html`. This is
   Phase 2's remaining work rather than Phase 5's, and it is the most
   misleading thing in the console today: a field that looks editable and is
   not. Fixing it touches all 25 templates at once, which is why it was not
   done in the middle of this phase.
2. **The cookstove page's `benefits` loop**, which this phase's scope listed.
   It sits beside `programme-attributes` and `process-steps`, both still
   literal because no programme template reads the Phase 3 models yet. That
   page wants one coherent pass, not a sliver of one.
3. **Photographs stay in the templates.** Phase 4 made the hero's video a name
   field; under hashed static files a name with no matching file raises rather
   than rendering a broken image, so a photograph field would be one typo away
   from a 500 on that page. Photographs need the `MediaImage` model from §4,
   which is not built. The same latent risk already exists on `HomePage.
   video_name`.
4. **`ContactDetails` is still not wired**, so the WhatsApp number, the email
   address and the postal addresses remain literals — in Why GSSL's hero
   button, in an FAQ answer and in the policy's contact section as well as in
   the chrome. Phase 2's remaining work; doing it on one page only would make
   it worse.
5. **An editor who may see a list but not edit it gets a 403 on clicking a
   row**, rather than a read-only view. True since Phase 1 for the impact
   figures and all four settings records, and now for the privacy policy too.
   Phase 9 owns editorial safety and should fix it there. Two tests document
   the behaviour so the fix is a visible change rather than a surprise.
6. **Two counts are prose an editor has to keep in step**, and their help text
   says so: "Five teams share one way of working" and "Six reasons partners
   work with Green Spark". A number spelled out in a sentence is not derivable
   from a row count without rewriting the sentence.
7. **`about.html`'s "Our approach" section has `aria-labelledby="approach-title"`
   pointing at an id that is not on the page** — its `<h2>` carries no `id`.
   A pre-existing design-build bug, left alone because fixing it changes the
   markup; it belongs in an accessibility pass with the golden files
   re-recorded deliberately.

### Phase 6 — Events and Gallery — **done**

The Events page and both Gallery pages read from the database, and since
Green Spark asked for it, every event has a page of its own as well.

**Models built**: `Event`, `Album`, `AlbumImage`, and later
`EventAgendaItem` and `EventStep`. Plus `apps/content/photos.py`, which is
where a photograph's renditions are resolved.

#### Every event has an address of its own

The cards used to link out to wherever the notice happened to be published
elsewhere, so an event with no such address had no link at all and nothing on
this site said more about it than the card did. Now each event has
`events/<slug>/`.

**There are two pages, because the design has two**, and they are not a long
and a short version of one another. `pages/event_page.html` is the
consultation notice: agenda, how to take part, venue, a countdown to the
start. `pages/event_feedback_page.html` is the feedback round: a dark sticky
panel that counts down to the closing date, the window and how to comment,
and the ways to take part drawn as a numbered process rather than as cards.
Both were derived from the design templates by substitution, so the markup --
every class, every icon, every SVG -- is the design's own and none of it was
retyped.

Which one an event gets is its own `layout` field, two choices, set in the
console. The three notices already here had it set from Green Spark's own
`kind`: "Stakeholder Feedback Round" went to the feedback page and the
consultations to the notice page, so nobody had to go through them by hand.

The same `EventStep` rows serve both, drawn the way each design draws them.
That is one model and two presentations, chosen by the page, rather than two
models saying the same thing.

**The address is made from the title once, and then it is a fact.** These
titles are compliance headings — *Local Stakeholder Consultations (online &
physical) for Bagerhat, Bangladesh — Gold Standard Project Activity "GREEN ICS
BANGLADESH PART 3"* — which slugify to 130 characters nobody can read, type or
quote, so it is cut at the last whole word inside 70. That keeps the district,
which is the part that says which consultation this is, and drops the registry
boilerplate every one of them shares. It is **not** regenerated when the title
is edited: an address that followed the title would break every shared link
the moment somebody fixed a typo in a heading, and a consultation notice is
exactly the kind of link that gets shared and cited.

`notice_url` stays, renamed "notice elsewhere". The three published notices
still point at the addresses the world was given, and those three paths still
redirect — the slug route is registered **after** them on purpose, because
Django matches in order and an event whose address happened to equal one of
them would otherwise turn a published compliance record into a 404.

#### What the page refuses to invent

This is why the phase stopped here the first time, and the reasoning holds —
it just turned out to be a reason to build the models rather than not to.

Every word on `event_detail.html` and `event_feedback_round.html` is invented:
a consultation in Manikganj on 14 January 2027, an agenda, a venue, a phone
number, an organiser (README §11 lists all six of the design build's events as
sample data). **None of it is seeded, and none of it is left hard-coded in the
template.** `EventAgendaItem` and `EventStep` ship with no rows at all, and
the page leaves out every band it has nothing for: no agenda rows, no agenda
band; no ways to take part, no such band; no wording, no "about" band; no map
search, no directions button. With none of them the left column is dropped
entirely and the key details stand on their own rather than beside a hole.

A test holds that, listing the strings that could only have come from the
design page. It is a narrow list on purpose: Green Spark's own operations base
is in Manikganj and its map link is in the footer of every page, so the bare
word proves nothing.

**The two design pages are gone**, on Green Spark's say-so, and that is what
let the real ones go live. They were UNLISTED rather than deleted, which
looked harmless and was not: they shared the `event_detail` Page record with
the real event pages -- the row that decides whether any of them are indexed
-- so while two fabricated consultation notices were reachable, that row had
to stay UNLISTED, and Green Spark's own notices carried `noindex` and stayed
out of `sitemap.xml` with the fiction.

So: both rows out of `PAGES`, `event_detail` into `TEMPLATE_PAGES` where it
belongs beside `gallery_album`, both templates and both golden files deleted,
`event_feedback_round`'s row dropped because there is nothing left for it to
switch, and `event_detail` set LIVE. The harness is 24 pages now, down from
26, which is the deliberate part. The design itself is not lost: it is in
`green-spark-website/website/` in git history at `aa3a2c5`, and the two live
templates were built from it.

**The home page's events band came with it.** It is hidden, and it held the
same three invented events in the template, each linking to a page that no
longer exists -- so switching it on in the console would have published
fiction *and* raised `NoReverseMatch`. It reads the `Event` table now, with
the card markup lifted from the events page so the two cannot drift.

#### The one re-recording

`golden/events.html`, deliberately: six lines, the three cards' two links
each, from an external notice address to the event's own page. Nothing else in
that file moved and the other 25 pages are untouched.

Three reasons were given for stopping there, and they are worth keeping
because two of them shaped what was eventually built:

1. **Seeding a fabricated Gold Standard consultation notice is the one thing
   this phase must not do.** That still holds, and it is why the agenda and
   "how to take part" tables ship with no rows and the page leaves out every
   band it has nothing for.
2. **`EventAgendaItem` and `EventStep` would have no real rows.** A model for
   rows that nothing renders is a worse thing to hand Green Spark than none.
   What changed is that Green Spark asked for the pages, so the rows now have
   somewhere to go and somebody to write them.
3. **The badge on those two pages is already wrong, and wiring them would
   make the harness clock-dependent.** This is why `event_page.html` is a new
   file rather than a rewrite of the two design pages, and why it is not in
   the harness: the three real notices are all in the past, so the Events
   page's HTML does not move with the clock and the harness still holds it
   exactly. **If an upcoming event is ever added to the harness**, its status
   badge changes with the date and the comparison needs a mask for it next to
   the `data-now` one in `apps/website/parity.py` — narrow, matching only the
   class and the label on an element carrying `data-event-status`, so the
   dates it is derived from stay visible.

**The three real consultation notices still have no text.** Each row now
carries the type, the full title, the dates, the feedback window, the venue,
the published date and an address of its own, and has a page at that address.
What is missing is the notices themselves — the wording was on the old site
(HANDOFF.md, "Broken right now", item 4). Each page therefore shows its key
details and no body, which is honest and visibly incomplete, which is the
point. Entering it means recovering the text and pasting it into "About this
event" in the console; there is nothing left to build for it.

The three `RedirectView`s in `apps/website/urls.py` stay: those paths were
published to the world and still have to resolve. Once a real notice is on
this site, point each one at the event's own page instead of at the events
listing, or give that event the old path as its address and delete the
redirect. **Do not write replacements**: a consultation notice records a
meeting that happened, and inventing one is a false compliance claim.

**Decisions on the Events page**

- **The status is derived, never stored.** `Event.status_key` is the rule in
  `static/js/components/events.js` — the feedback window first, then upcoming,
  then the day itself, then closed — because that file recomputes the badge in
  the browser for a page served out of a cache, and its own comment asks Django
  to do the same server-side. Two tests hold the two together: one reads the
  four labels out of the JavaScript, one checks the filter chips against the
  four states. "Happening today" draws in the `badge--upcoming` colour; there
  is no `badge--today` in the stylesheet, and a test says so.
- **No `sort_order`** — the one place this phase departs from the convention.
  Every event has a date, so the date is the order, newest first, and a new
  event lands in the right place without being dragged there. Two notices went
  out for 25 June 2025, and the published date settles them.
- **The card's filter key is the derived status**, and the "3 items shown" line
  counts the cards. The empty state now shows when nothing is published,
  instead of waiting for JavaScript to unhide it.
- **A card with no notice address renders without a link**, the way a carousel
  slide with no target does.
- **One quirk reproduced, not fixed**: "Published 24 June 2025" sits inside
  `<time datetime="2025-06-25">` — the event's start date, not the publication
  date. It is wrong in the design build's markup on all three cards and it is
  reproduced exactly, because correcting it changes the HTML. It belongs with
  the `aria-labelledby` bug on About Us: an accessibility and metadata pass,
  with the golden files re-recorded deliberately.

**Decisions on the Gallery**

- **The photo count is counted, twice over.** The card's badge, the album
  page's badge and the grid all come from one list, and that list is the
  photographs whose files resolve, so the badge and the grid cannot disagree.
  The test that compares the stated count to the number of photos — which
  predates this phase — now walks every published album.
- **A photograph is a base name plus the widths that exist for it**, like
  `Project.photo`. `gallery-6` has a 1200 as well as a 600 and a 1600;
  `gallery-9` is one tall 573 and nothing else. The URLs are built in
  `apps/content/photos.py`, not with `{% static %}` in the template, because
  `{% static %}` *raises* under production's hashed static files for a name
  that is not in the manifest: a mistyped photo name would take the page down.
  A missing rendition is dropped from the markup instead.
- **Width and height are measured off the file when the row is saved.** They
  are what stops the grid jumping about as it loads, nobody knows a photo's
  pixel size from memory, and a wrong pair is worse than none — so a file that
  cannot be read leaves both empty and the markup goes out without them.
- **Two heights in the design build are wrong**, found by measuring all nine
  files: `gallery-3` is served as `height="671"` and the file is 649,
  `gallery-8` as `680` and the file is 661. Both are seeded as the markup has
  them, because correcting them changes the HTML. Clearing the two fields in
  the console and saving measures the file instead — and that is a deliberate
  markup change, to be re-recorded by whoever makes it.
- **The album page is slug-driven**, at `gallery/<slug>/`, the address it
  already had. The `gallery_album` row in the `Page` table stays on as the
  switch every album page shares: offline takes all of them down, unlisted
  marks them all noindex, and its two section switches apply to all of them.
- **The five albums beside the real one are not seeded.** Their titles, years
  and photo counts were invented and every card opened the same album. The note
  left in the template says where real ones go.
- **A photograph can be uploaded** (added after the phase, with the console
  menu below). A row is either a file that ships with the site — a base name
  and its widths — or one upload. An upload is checked by extension and size
  (jpg, jpeg, png, webp, 10 MB), scaled down to 1600 pixels on the way in so a
  phone photo is not a 6 MB download, and measured from the file that is kept.
  The markup carries a `srcset` only when there is more than one file to
  choose between, so an upload is served as the one picture it is. An album's
  cover can be uploaded too, and an album with no cover falls back to its
  first photograph.

  What is still missing is **renditions**: an upload is one file at one size,
  where a photograph that ships with the site has four. That is the plan's
  `MediaImage`, and it is what the project pages, the team page and the
  programme pages need before their photographs can move out of the
  templates.

**The notice bar is deliberately still not wired.** `NoticeBar` exists with a
window and an off switch, and the design build's README §6 says it should
render only while an event's feedback window is open. It stays unwired for
three reasons: Green Spark asked for the bar to be **removed** (README,
"Removed: the notice bar above the header"); its only content — the text and
the 10 Nov 2026 – 9 Jan 2027 window — is invented; and a bar that appears on
its own when a window opens would change the HTML of **every** page with nobody
touching the code, which the golden harness cannot tell from a regression. It
belongs with Phase 8, where there is a real feedback round to announce, and it
should be driven by the `Event` whose window is open rather than by text typed
twice.

**FullCalendar is not in the console.** The plan asks for a month view of
events with the feedback window as a band. The vendored library has to be
downloaded, and nothing here downloads anything without asking first; the list
view sorts by date, filters by type and shows the derived status, which is what
the screen is for. `static/console/vendor/` holds jQuery, Select2, DataTables
and CKEditor; FullCalendar and SortableJS are still missing, which is Phase 1's
open item.

**The one re-recording.** `events.html`, three lines: four `&mdash;`, three
`&ldquo;` and three `&rdquo;` in the three notice titles and one venue line are
now the characters they denote. A database field holds text and Django escapes
what it prints, so an entity typed into a field would come out as
`&amp;mdash;`; the characters are the only honest storage. Nothing else moved,
and that was checked rather than asserted: `html.unescape()` of the old golden
file and of the new one are **equal**, and the file is exactly 60 characters
shorter — ten entities, six characters each. `&amp;` and the `&ndash;` in a
date range are untouched: the first is what escaping produces, the second is
written in the template. Every other page was left alone. This is also why
Phase 5 needed no such change: of all the templates, only `events.html`
carried entities inside its content.

**Found here, and fixed in Phase 9**: a field that ran the limited-HTML
validator got the rich-text editor in the console, which is how `data-richtext`
was decided, and CKEditor writes `<p>…</p>`. A template that prints such a
field as text, as `<p class="lead">{{ about.hero_lead }}</p>` does, would
have shown the tags to visitors the first time an editor touched it. Several
standfirsts wired in Phase 5 carried that mismatch. `Album.lead` deliberately does not run the
validator, so it did not add to it. Phase 9 moved the decision onto the model:
a field gets the editor because its page renders it as markup -- which the
model states in MARKUP_FIELDS -- not because it validates as markup.

### Phase 7 — News & Insights — **built, and the section stays shut**

`Post`, `PostCategory` and `PostSection`; the two news templates and the home
page's news band read from them. **Not one invented post is seeded.** Every
post the design build carried was made up — five cards and a feature on the
listing, an article about rooftop solar MRV, three "keep reading" cards
(README §11) — so the section still answers 404. It comes back when Green
Spark publishes a real post and sets the two pages live in the console, which
is a switch rather than a deploy.

The four categories **are** seeded, because they are not sample content: the
filter chips are in the design build's markup and the key is what the filter
matches on. A category with nothing published in it is not offered as a chip,
so a fresh database shows none of them.

**What the harness can and cannot say here.** `news.html` and
`news_article.html` are OFFLINE, so they are not among the 26 pages it holds
and there is nothing of theirs a visitor can see. `apps/content/tests_news.py`
holds the templates to the design build's markup instead: a post with known
values renders the card the design build drew, the chips are the categories
in use, the empty state shows when nothing is published. That is the same idea
one level down, and it is the right standard for a page that serves 404 —
preserving the bytes of invented content nobody will ever see would be
preserving three bugs:

- **The share buttons named `gssl.thingbd.com`**, the domain the design build
  was built on, in three hard-coded URLs. They are built from `SITE_URL` and
  the post's own address now.
- **The reading time did not match the body**: "6 min read" over about two
  hundred words. It is counted from the words, 200 a minute, rounded up.
- **`data-photo` on some cards and not others** was a leftover from the design
  build's photo-slot idea. Nothing reads it; it is gone.

**Decisions**

- **The body is headed sections, not one rich-text field**, the way the
  privacy policy is. The heading stays out of the markup an editor types, so
  an article cannot arrive with an `<h1>` in the middle of it or a heading
  level that skips one — and it needed no change to the ten tags a content
  field may carry, which would have meant a heading button in the editor and
  headings loose in every other field.
- **The article page is slug-driven**, at `news-insights/<slug>/`, with the
  `news_article` row in the `Page` table as the switch every article shares.
- **One post card, in one partial.** The listing grid, the "keep reading" band
  and the home page's news band drew the same card three times.
- **An illustration that is not there is refused when the post is saved.**
  `{% static %}` raises under production's hashed files for a name it has
  never hashed, and the share-card image goes through it, so a typo in the
  name would take the article down rather than leave a gap.
- The home page's news band renders only when something is published, so
  turning it on before there is any news shows nothing rather than an empty
  row.

Also fixed, because this phase was the first to need it: a console column
naming the other side of a foreign key — "how many articles in this category"
— raised, because the registry called the related manager it found rather
than counting it.

### Phase 8 — Enquiries and feedback — **built**

The contact form has stored and emailed since Phase 0. This phase adds the
feedback and grievance channel Gold Standard asks a project to keep open, and
the handling both of them needed.

**The feedback form is real.** The design build's was a demo: `action="#"`, an
attribute that faked success, and an invented reference number (`GS-FB-1042`)
in the thank-you message. It now has the same honeypot and the same throttle
as the contact form, is stored before it is emailed, and carries a reference
derived from the row's own id — shown once, to the sender, and kept out of the
URL so a referrer cannot carry it anywhere. The page stays **OFFLINE**: Green
Spark asked for no feedback page, and that decision is theirs to reverse in
the console.

**An attachment is not public, and three things keep it that way.** A
grievance may carry a photograph of a person.

1. Attachments are written to `PRIVATE_ROOT`, outside `MEDIA_ROOT`, and nginx
   has no location for it. A test reads the shipped nginx config and fails if
   it ever names that directory.
2. `apps/website/storage.py` refuses to produce a URL at all. Django's
   `FileSystemStorage` falls back to `MEDIA_URL` when `base_url` is None,
   which would hand out the public address the class exists to avoid.
3. The only way to one is a console view that requires a signed-in member of
   staff and writes a line in the activity log.

The notification email says a file was attached and where to open it, rather
than carrying it to a mailbox nobody here controls. `deploy/release.sh`
creates the directory; the runbook says to back it up and keep the backup
away from any web server.

**What came in is read, never rewritten.** No form in the console can change a
visitor's words. What Green Spark writes is a separate small form on the
detail screen, over the fields the module declares as staff fields —
`status`, `reply` and an internal note for feedback; a note for an enquiry,
which closes the gap where the field existed and nothing could edit it. A
module can be read-only and still take one, the same way it can still have a
publish switch.

**Both lists export.** A CSV of what is on screen, with the search and the
filters applied, because exporting the whole table when somebody has narrowed
it to three rows is a surprise. It carries a BOM so Excel opens it as UTF-8,
and it is logged: this and the attachment download are the two places where
personal data leaves the console.

**Where mail goes is editable.** Settings › Email holds the recipients and the
from-address. A value set in the environment still wins — a server configured
deliberately is not overridden from a web form — and that needed two new
settings flags, because once `env()` has returned a default there is no way to
tell it from a value somebody set.

**Not done here, and why**: the `Feedback` model has `status`, but scheduled
publishing, drafts, revisions and a trash are Phase 9's, and the feedback
report Gold Standard asks for (an anonymised summary of what came in and how
it was answered) is a document Green Spark writes, not a page this site
renders. The CSV is what it is built from.

### Phase 9 — Editorial safety — **done**

What a console needs before it is safe for people who are not developers to
use on a live site with no staging.

**A way back from any save.** Every save from the console writes a revision:
the record as Django serialises it, with who saved it and when. The form
screen lists the last ten under "Earlier versions" with a button on each.
Restoring one keeps what is there now first, so a restore can itself be
undone — which is what makes it safe to press. Twenty are kept per record.

It restores **the record's own fields, not the rows listed under it**. An
album's revision is its title, slug and cover, not its photographs, which are
records in their own right with their own history. The screen says so above
the buttons rather than leaving it to be discovered.

**A trash.** A delete used to be final. The copy taken on the way out is kept
now, and `Trash` — at the foot of the Settings menu, where Green Spark asked
for it — is the way back: a publisher can put a record back, an administrator
can empty it, and emptying is POST-only and logged, because it is the one
place in the console where something stops being recoverable. Putting a
record back does **not** bring back what cascaded with it, which the screen
says as plainly as it says the rest.

**The read-only view, which Phase 5 left as a rough edge.** An editor
clicking a row in a list they may see but not change used to get a 403 —
true since Phase 1 for the impact figures, the settings records and the
privacy policy — and a refusal reads as a fault in the console rather than a
rule. It is the read-only record now. The guarantee that matters is untouched
and three tests hold it: there is no form anywhere that can rewrite an
enquiry or a piece of feedback. What staff write about one is a separate form
over separate fields.

**Draft and preview.** An editor writing the first news article could not see
it: unpublished means 404, and publishing it to check is publishing it. The
console now mints a signed link to one unpublished record on its real page —
`apps/website/preview.py`, a signature over the model and the primary key,
good for a day — and the Preview button on the edit screen is that link. The
page it opens is the real page, with a bar across the top saying it is not on
the website yet, `noindex` and `no-store`. A link to one article does not open
another: the token has to name the record whose address is being asked for.
It is not a login, it writes nothing, and it works while the whole News
section is still offline, which is the case that matters.

Two models have a page of their own and so can be previewed: an article and a
gallery album. A band on a page is not previewable this way, and the reason is
worth writing down — its "real page" is a page whose other bands are
published, so showing it would mean suspending the published filter for one
record inside somebody else's page. That is a request-scoped global, and this
project does not have one.

**Scheduled publishing** for articles and events. A `publish_at` beside the
switch: on, from Tuesday at nine. **Nothing runs at the appointed hour** —
there is no job, no queue and no flag flipped behind anybody's back. "Live" is
`published AND (publish_at IS NULL OR publish_at <= now)`, worked out in the
query and on the record, which are written side by side in
`apps/content/publishing.py` so they cannot drift. The site is right the first
second after the time passes, and right again if somebody moves the time back.
A console list shows the three states that follow — off, `Scheduled — 3 Dec,
09:00`, on — rather than a tick beside a page nobody can open yet.

**The rich-text marking fix** the Phase 6 notes asked for. The editor used to
appear wherever the limited-HTML validator ran, which is a dozen fields; only
four are actually rendered as markup by their page. The other eight accept
`<strong>` and then print it escaped, so an editor pressing bold there would
have watched the angle brackets come out on the website. Each model now names
its own rendered fields in `MARKUP_FIELDS`, beside the property that renders
them, and two tests hold the ends together: a declared field has to run the
validator, and a model that has a renderer has to have declared one.

**Also in this phase, because Green Spark asked while it was open**: calendars
on every date field and clocks on every time field — flatpickr, the same build
and the same `Y-m-d` as the panel they had before, rather than the browser's
own, which differs in every browser and cannot be styled; the create and edit
screens rebuilt in that panel's shape (a centred green section rule, two
columns at 60px, 7px radii, one wide centred Save); "Add another" on an inline
row; light and dark mode, following the operating system with a switch in the
bar, both palettes read off that panel's own Tailwind config; and the Overview
rebuilt as a dashboard — what is waiting, where the programme and the website
stand, and what changed.

### Phase 10 — Cut over and harden — **done**

**`django.contrib.admin` is gone**, out of `INSTALLED_APPS` and out of
`config/urls.py`, along with `apps/website/admin.py`, `ADMIN_URL` and
`DJANGO_ADMIN_URL`. It could only go once every model in the project was
reachable in the console, and that is now a test rather than a belief: it
walks `apps.content`, `apps.website` and `apps.operations` against the
registry and fails naming anything with no screen — which is also what catches
a new model added with nowhere to edit it. Two more tests keep the door shut:
nothing answers at `/admin/`, and the app is not installed.

On an existing database the `django_admin_log` table and the `admin`
migration rows stay behind. They are harmless and nothing reads them; drop
them if you like.

**No policy anywhere carries `'unsafe-inline'`.** The console never needed it
— its CSS and JS have been files since Phase 4, and three tests enforce that
no console template has a `style` attribute, an inline `<script>` or an `on*=`
handler. The Django admin was the one thing that did, so
`CONTENT_SECURITY_POLICY_ADMIN` went with it, and a test asserts it is not
coming back.

**Backups cover all three things, not one.** `deploy/backup.sh`: the database
through sqlite3's own `.backup` followed by `integrity_check` on the copy,
because a copy that cannot be read is worse than no copy; `MEDIA_ROOT` and
`PRIVATE_ROOT` as separate archives, because they are restored in different
circumstances and handed to different people; everything `0600` inside a
`0700` directory, since two of the three hold personal data; and 30 days kept,
because a full disk is the one way a backup script can cause the outage it
exists for. `RUNBOOK.md` has the cron line, and the two steps the script
deliberately does not do: get the copies off the droplet, and restore one once
to prove it works.

**`manage.py seed_content`.** Almost nothing to do, which is the design: every
word of this site ships in a migration, so `migrate` on an empty file produces
the whole site. What it adds is the two invariants a *restored* or squashed
database can be missing — the three role groups, and a Page row per route —
and the inventory nobody otherwise has. `--check` writes nothing and exits
non-zero; `--admin NAME` creates the first console account with the password
typed at a prompt.

**There is no `--demo`, deliberately.** Everything seeded in this project is
Green Spark's own wording, read off the site they had; the design build's
invented articles, events and albums were deliberately left out in Phase 2,
and a flag that writes plausible-looking text one tick away from being
published would put them back under another name. A test asserts the flag does
not exist, with that reason next to it.

**The rich-text editor had never worked.** Opening a policy section to check
the marking fix showed a plain textarea full of visible angle brackets.
`enhance.js` looked for `window.CKEDITOR5`; the UMD build defines
`window.CKEDITOR`. The check failed, the function returned, and because "the
library is not here" is a case that function is *supposed* to tolerate,
nothing errored — from the day the editor was vendored in Phase 1 until
somebody opened one of these fields and looked.

Fixing the name then exposed the next layer: the editor appeared and was
**read-only**. CKEditor 44 onwards accepts the `GPL` licence key only on the
npm distribution, and what had been vendored was the CDN build, which refuses
it. Swapped for the npm build (47.6.1), which takes the key, and the editor
now takes a keystroke. Two things guard it: `enhance.js` destroys an editor
that comes up read-only and puts the textarea back, because an editor nobody
can type in is worse than the box it replaced; and a test reads the vendored
bundle's UMD preamble and asserts the global it defines is the one
`enhance.js` reaches for.

The same shape of bug, twice over: **a graceful fallback hides a typo
forever.** The screen looked fine, nothing was logged, and the only way to
find either was to open the thing and use it.

Marking it also surfaced a third: an FAQ topic's questions carry the
rich-text field, not the topic itself, and the template asked only the parent
form whether to fetch the editor — six marked textareas on a screen that
never loaded it. The screen asks the inline rows too now, the same way it
does for the calendar.

**The performance pass found a bug, not a need for a cache.** Counting the
queries for all 26 pages: 332. The Projects menu in the header was fetching
each project's `stage` one row at a time, because the context processor's
`only()` named two fields and the menu printed three — seven extra queries on
every page of the site, more than half of all of them, and invisible, since
the page was correct and nothing was slow enough to notice. One field in one
`only()`: **332 queries down to 150, and the rendered bytes identical** — the
golden harness confirms the page weight has not moved, byte for byte, on all
26.

So the site map is **not** cached, and `apps/website/tests_performance.py`
says why next to the test that would have caught the bug: four to eleven
indexed SQLite reads, in-process, on the same disk as the application. A cache
in front of that saves microseconds and buys a class of failure where an
editor saves a change and the website does not move until something expires.
For a site whose whole point is that staff can edit it and see the result,
that is the wrong way round. What is held instead is the rule that catches the
real bug: **no page runs the same query twice.** A second identical query is a
loop over rows or a deferred field waking up, and both are mistakes.
---

### The programme's own records — Client, Survey, Product, Sales

Green Spark asked for the menus the old Next.js panel had, with their data.
`apps/operations/` is the first half: nine models — Division, District,
Upazila, Region, Client, Product (with photographs), Sale, Survey (with
photographs and the signed form) — and eight console lists under the menus
Clients, Survey, Product, Sales and Region.

**It is a separate app on purpose.** Everything in `apps/content` is words on
a page; these are records of work done, and nothing in them reaches the
public site. The golden harness cannot be affected by anything here, and a
fresh database ships with none of it.

**The field names are the old panel's own**, read out of its source at
`E:\greenspark\admin` rather than invented — `no_of_adult_household`,
`type_of_green_ics_offered`, the four statuses, the three cooking devices.
They read oddly and they stay: the records to be imported use them, and a
rename is one more place an import can put a number in the wrong column.

**The data is not here.** It is behind that panel's API, served by the Django
app on the droplet (`ics.greensparksolutions.com`, `/home/am/code`):
`/api/divisions/`, `/api/districts/`, `/api/upazilas/`, `/api/regions/`,
`/api/clients/`, `/api/products/`, `/api/sales/` and `/survey/survey-data/`.
`manage.py import_operations` loads them. It signs in and fetches by itself:

    manage.py import_operations old/ --api https://HOST --username NAME --dry-run

The password is typed at the prompt, never passed as an argument — an
argument is in the shell's history and in the process list — or put in
`OLD_PANEL_PASSWORD` for a run nobody is watching. Saved files still work,
for when the server can only be reached from somewhere else; the command's
own help says what to fetch and what to call each one.

It can be run twice (every row is matched on the id it had there), it names
any field it has no column for rather than dropping it quietly, and it does
not fetch photographs or signed forms — those are still on the old server,
and copying them is a separate job with its own permissions.

**What it writes is personal data**: names, phone numbers, national IDs and
the locations of homes. The folder is wherever somebody typed, which may well
be inside this repository, so the command drops a `.gitignore` holding `*`
into it the first time it uses one. `gssl_site/private/` — feedback
attachments and signed survey forms — is ignored for the same reason.

**The survey is the one honest gap.** The old list shows 28 columns and those
are built. Its questionnaire asks far more, and its form components use a
second set of names for them (`name_english` beside `name`, `house_id`,
`level_of_education`) — two generations of one form in one codebase. Guessing
the rest from component filenames would mean inventing a schema for
somebody's compliance data, so the importer keeps whatever it does not
recognise in the survey's `extra` until the API's own serializer is to hand.

**Who may read them.** A household record carries a name, an NID, a phone
number and the location of a home. Clients, surveys and sales sit above an
editor's rank, nothing here can be deleted below an administrator, and a
signed survey form is stored the way a grievance attachment is — outside
`MEDIA_ROOT`, with no URL, handed over by the console and logged. The old
panel's four field roles (admin, manager, field supervisor, field user) are
**not** built; roles are Phase 9's.

Two things from the old menu are deliberately not here: **Client Complain**,
which belongs with the feedback channel Phase 8 built rather than beside it,
and **User Management**, which is the roles question. The districts here are
not the home page map's ten — two tables, two console slugs, and a test that
says so.

---

## 7. Constraints to hold throughout

- **The design build is out of the tree.** It is in git history at `aa3a2c5`;
  its README is `docs/design-build-README.md`.
- **No third-party requests.** CSP is `default-src 'self'`. Every library the
  panel uses is vendored into `static/console/vendor/` with its licence, the
  way `bootstrap-grid` already is.
- **SQLite stays.** WAL and `IMMEDIATE` transactions are already configured for
  multiple gunicorn workers. Content editing is low-concurrency; this is fine.
  The one thing to add is media backup.
- **Sample data must not be published as fact.** README §11 lists every invented
  figure, event, album and ID. Seeded content starts unpublished, and counters
  need an "as of" date before they render.
- **Programme confidentiality.** README §13 governs which programmes in
  development may be shown; `show_on_website` is the switch and it defaults off.
- **Migrations are checked in CI** (`makemigrations --check`), so every model
  change ships with its migration.

---

## 8. Sizing

| Phase | Scope | Rough size |
|---|---|---|
| 0 | Foundations, parity harness, image pipeline | Medium |
| 1 | Panel shell, auth, CRUD framework, theme | Large |
| 2 | Chrome, settings, Page model | Medium |
| 3 | Programmes and Projects | Large |
| 4 | Home page and impact data | Large |
| 5 | About, Why, Team, FAQ, Careers, Privacy | Medium — **built** |
| 6 | Events and Gallery | Medium — **built**, bar the event detail pages |
| 7 | News & Insights | Small — **built**, section still offline |
| 8 | Enquiries and feedback | Medium — **built** |
| 9 | Drafts, revisions, roles | **done** |
| 10 | Cut over, harden, document | **done** |

Phases 0 and 1 are the investment; everything after them is the same pattern
repeated, which is why the generic CRUD framework in Phase 1 is worth building
properly rather than hand-writing 38 screens.

---

## 9. Suggested order of work

Phase 0 first, alone — the harness is what makes every later phase provable.
Then Phase 1, because nothing can be edited without it. Then Phase 2, which is
small enough to shake out the pattern across every page at once. After that,
Phases 3 to 8 can be done in any order Green Spark prefers, since each one owns
its own templates and models. Phases 9 and 10 close it out.
