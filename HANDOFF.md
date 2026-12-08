# Green Spark — where this stands, 29 November 2026

A pasteable brief for picking this up: what is live, how to deploy, what is
broken, and what to do next. `CMS-PLAN.md` is the phase plan; `AI-HANDOFF.md`
is the original project brief (site conventions, traps, the design build).
This file is the operational state on top of them.

## The repository

    github.com/Rabbi-2529/greenspark        PUBLIC -- check before committing anything
    branch: claude/loving-hopper-gc5fhq     the Django site; HEAD 01a930c
    branch: main                            the frozen static design build only

That frozen build was removed on 3 December 2026; its README is
`docs/design-build-README.md` and the build is in git history at `aa3a2c5`.
`gssl_site/` is the Django project. Pushes go to the `rabbi` remote, not `origin`: the
stored credential is `Rabbi-2529`, which has no write access to the original
`Deep-RB/Green-Spark-Solutions-LTD-Main-site`.

## Setting up on a new machine

Python 3.12 or newer. Nothing else is needed: development settings have
working defaults, there is no .env to create, and `migrate` builds the
database complete with every page, programme, project and the home page
content, because the seed data lives in the migrations.

    git clone https://github.com/Rabbi-2529/greenspark.git
    cd greenspark
    git checkout claude/loving-hopper-gc5fhq
    cd gssl_site
    python -m venv .venv

Then, on Windows:

    .venv\Scripts\pip install -r requirements.txt
    .venv\Scripts\python manage.py migrate
    .venv\Scripts\python manage.py runserver

or on macOS and Linux:

    .venv/bin/pip install -r requirements.txt
    .venv/bin/python manage.py migrate
    .venv/bin/python manage.py runserver

`manage.py` defaults to `config.settings.dev`, so no environment variable
is needed. The site is then on http://localhost:8000 and the console on
http://localhost:8000/office/ — `manage.py createsuperuser` gives you an
account, which ranks as an administrator there.

Install the requirements file rather than `pip install Django`: Django is
pinned to `>=5.2,<6.0` and a bare install picks up 6.x, which this is not
tested against.

## The server

One DigitalOcean droplet, `170.64.218.194`, hostname `green-ics`, Ubuntu
24.04, root login over SSH. It serves three things:

| Host | What | Where |
|---|---|---|
| `greensparksolutions.com`, `www.` | **this Django site** | `/srv/gssl/app`, gunicorn on `127.0.0.1:8000` |
| `admin.greensparksolutions.com` | a Next.js app on `:3001` | `/var/www/admin`, pm2 under user `am` |
| `ics.greensparksolutions.com` | another Django app | `/home/am/code`, gunicorn over a unix socket |

`/var/www/website` holds the **old** main site's source (the Next.js app that
used to serve the apex from DigitalOcean App Platform). Disk was 86% full
after a journal vacuum; keep an eye on it.

### Layout this site expects

    /srv/gssl/app           the checkout
    /srv/gssl/venv          the virtualenv
    /srv/gssl/data          db.sqlite3 -- the only thing not in git
    /srv/gssl/static        collectstatic output, served by nginx
    /srv/gssl/media         photographs uploaded in the console, served at /media/
    /srv/gssl/private       feedback attachments -- nginx must NOT serve these
    /etc/gssl/gssl.env      the environment file, root:gssl, mode 640
    /etc/systemd/system/gssl.service
    /etc/nginx/sites-available/gssl

`deploy/RUNBOOK.md` is the full first-time setup. `deploy/DNS-INVENTORY.md`
records the DNS zone as it was before it moved.

## Deploying a change

Three commands, every time:

    sudo -u gssl git -C /srv/gssl/app pull
    sudo -u gssl /srv/gssl/app/gssl_site/deploy/release.sh
    systemctl reload gssl

`release.sh` installs requirements, runs `check --deploy` refusing on any
warning, migrates, and runs collectstatic. It stops at the first failure, so a
broken release never reaches the reload. **A CSS or template change still needs
`release.sh`**, not just the reload: static files are hashed and have to be
re-collected.

Rolling back is `git -C /srv/gssl/app checkout <sha>` then the same two
commands. Migrations are not reversed by that, so check whether the commit
added one.

## Verifying before you push

Run all four from `gssl_site/` with the venv's python. They are the contract:

    python manage.py test                       # 562 tests
    python manage.py snapshot_pages --check     # 25 pages, byte for byte
    python tools/check_static_refs.py           # 263 static references
    python manage.py makemigrations --check --dry-run

**The golden-HTML harness is the thing that makes this safe.** It records every
published page to `apps/website/golden/` and compares later renders byte for
byte. It has caught four silent regressions that would have changed the live
site: a grid card with a shorter summary than its project, a card pointing at
a 1600px photo that does not exist, `data-programme` rendering a label where
the CSS expected a key, and a privacy-policy date whose field default was the
string `"2026-11-25"` rather than a `date`, which rendered
`<time datetime=""></time>` on a page nobody would have reread. Re-record it
(`snapshot_pages`, no `--check`) **only** when you have deliberately changed
the markup, and say in the commit what the diff was and how you confirmed
nothing else moved.

Also confirm the migrations replay from nothing, because the seed data lives in
them and a migration that only works against the current database is a broken
install waiting to happen:

    DJANGO_DB_PATH=/tmp/replay.sqlite3 python manage.py migrate
    DJANGO_DB_PATH=/tmp/replay.sqlite3 python manage.py snapshot_pages --check

## Broken right now, in priority order

1. **Email is down.** The zone moved from Cloudflare to Namecheap BasicDNS on
   26 November and the Google Workspace MX records were never recreated.
   Nothing is bouncing yet -- senders defer and retry for days -- but
   `info@greensparksolutions.com` is not receiving. Fix: Namecheap → Advanced
   DNS → **MAIL SETTINGS** (a separate section below HOST RECORDS) → **Gmail**.
   Then the three apex TXT records from `deploy/DNS-INVENTORY.md`: the SPF line
   and both `google-*-verification` values.
2. **The site serves a self-signed certificate.** Every visitor sees a security
   warning. certbot has never run. The nginx config now serves
   `/.well-known/acme-challenge/` from `/var/www/certbot` ahead of the HTTPS
   redirect, so:

       certbot certonly --webroot -w /var/www/certbot \
         -d greensparksolutions.com -d www.greensparksolutions.com

   then point `/etc/nginx/sites-available/gssl` at
   `/etc/letsencrypt/live/greensparksolutions.com/` and reload nginx. Raise
   `DJANGO_HSTS_SECONDS` from 300 to 31536000 in `/etc/gssl/gssl.env` once it
   holds.
3. **`admin.` is down and has been for a long time.** `/var/www/admin/.next`
   does not exist, so `next start` exits immediately and pm2 has restarted it
   500+ times; nginx answers 502. Fix: `cd /var/www/admin && sudo -u am npm
   install && sudo -u am npm run build && sudo -u am pm2 restart admin`. Check
   for a missing `.env` if the build fails. Nothing to do with this site.
4. **Three Gold Standard consultation notices 404.** The events page links to
   `/events/green-ics-bangladesh`, `-part-two` and `-part-three`. They were on
   the old site; the apex now points here and we do not have their text. Each
   path currently 302s to the events listing so they are not dead ends. They
   are public compliance records, so they need the **real** wording, which is
   most likely in `/var/www/website` on the droplet, or on the App Platform app
   (still running, reachable by its own `*.ondigitalocean.app` hostname from
   the DigitalOcean panel). Do not write replacements.

   Phase 6 gave all three a home: each is an `Event` row carrying its type,
   full title, dates, feedback window, venue and published date, and the card
   on the Events page links out to the path where its notice belongs. Only the
   text is missing. `CMS-PLAN.md` §6 Phase 6 lists what entering it takes.

## Where the CMS phases stand

Phases are in `CMS-PLAN.md`, which carries the detail and the decisions taken
against the plan.

| Phase | State |
|---|---|
| 0 Foundations | done |
| 1 The console shell | built. Select2, DataTables, jQuery and CKEditor are vendored into `static/console/vendor/`; FullCalendar and SortableJS are not. The menu lists every content list again — see below |
| 2 Site map, hideable sections, settings | mostly built. `SiteSettings` / `ContactDetails` / `SocialLinks` / `NoticeBar` exist but only `show_topbar` is wired into a template; the rest of the chrome still reads literals. **`Page.title` and `Page.meta_description` are editable in the console and no template reads them** — see below |
| 3 Programmes and Projects | built |
| 4 Home page and impact data | done |
| 5 About, Why GSSL, Team, FAQ, Careers, Privacy | **done** |
| 6 Events and Gallery | **done**. Every event has a page of its own at `events/<slug>/`, in one of two layouts (consultation notice or feedback round) chosen by its `layout` field. The agenda and "how to take part" tables ship empty and each page leaves out every band it has no rows for. The design build's two event pages were **deleted** — they shared the `event_detail` row and kept the real notices out of search — so the harness is 24 pages, not 26 |
| 7 News & Insights | **done**. The section is still offline: no real post exists |
| 8 Enquiries and feedback | **done**, and the feedback page is **live** since Green Spark asked for it. Still out of the menus at their earlier request — it is reached from an event's own page |
| 9 Editorial safety | **done**: revisions and restore, a trash, the read-only view, signed preview links, scheduled publishing |
| 10 Cut over and harden | **done**: no django.contrib.admin, no `'unsafe-inline'`, backups, `seed_content`, the query-count pass |

### Phase 4, precisely where it stops

Built: `ApproachItem`, `Counter`, `District`; both approach bands on the home
page read from the database; console modules for all three; impact figures
carry an "as of" date and an approval flag and are seeded **unapproved**,
because the design build's README lists every one as sample data awaiting
Green Spark's sign-off.

The impact figures and the district list are now database-driven too, on both
the home page and the cookstove page, which share them through
`ImpactBandMixin`. Only approved figures are listed, so the band ships
showing none. Proving that was awkward, because both bands are hidden and the
golden harness therefore cannot see them: the band was switched on and every
figure approved in a scratch database, both pages recorded, the templates
rewired, and the pages re-rendered under the same conditions — byte for byte
identical — then the database put back as it ships. Do the same for anything
else that lives inside a hidden section.

The hero is a `HomePage` singleton: headline, welcome line, lead, button and
scroll labels, the hidden `<h1>`, and the video. One `video_name` drives all
six files and the two preload hints in `<head>`. The hero band is visible, so
the golden harness proves it directly.

The home page project carousel is `CarouselSlide`, with its badges and its three
facts as inline rows. It is not the Projects grid filtered: five of the seven
projects, in a chosen order, with shorter copy, facts picked per card, and one
card pointing at a programme. The slide number, the active flag and the Gold
Standard registry link are all derived, and a card saved before its target is
chosen renders without a link rather than taking the home page down with a
`NoReverseMatch`.

Not built:

- The Bangladesh map SVG hard-codes its ten active districts as
  `class="bd-map__district is-active"`. The list is dynamic now; the map is
  not, so a district added in the console will not light up on it.

### Phase 5, precisely where it stops

Built: the About, Why GSSL, Team, FAQ, Careers and Privacy pages all read from
the database, sixteen new models, sixteen console modules, and the cookstove
programme page's FAQ band as well. All 26 pages are still byte-identical and
nothing was re-recorded.

Two pieces of shared machinery came first, because they did not exist:

- **`apps/content/icons.py`** — the site's 35 icons as named pairs of SVG paths
  (a stroke and its "echo"), keyed by the design build's own names. A content
  row stores the name; the template asks it for `icon_path` / `icon_echo`. An
  unknown name draws nothing rather than an empty `<svg>`. A test walks every
  template and fails if it finds an icon the library cannot draw, so adding a
  new icon to a template means adding it here too.
- **`apps/content/richtext.py`** — the ten tags an editor may type, checked when
  the record is saved. This is the question Phase 4 deferred, answered as
  narrowly as the privacy policy and the FAQ answers allowed. Internal links
  are stored as `href="route:enquire"` and resolved through `reverse()` at
  render time, so routes stay in code and a link to a page that has moved
  degrades to its own words rather than raising `NoReverseMatch`. It also
  unblocks the home page's intro `<mark>`, which Phase 4 left open — not done,
  because the home page is Phase 4's.

Read `CMS-PLAN.md` §6 Phase 5 before changing any of it. The short version of
what is **derived and must stay derived**: the FAQ accordion's `faq-0`…`faq-19`
ids run across all five topics, not within each one, and the aria wiring breaks
silently for screen-reader users if they stop agreeing; the FAQ topic nav and
the privacy policy's table of contents are rendered from the same rows as the
headings; Why GSSL's six cards stagger per row of three (`{% cycle %}`, not
`forloop.counter0`) while the single-column bands count up the list;
`process--4` is the step count driving a CSS grid; a team leader's initials come
from the name.

Not built:

- **A page's browser title and search description do nothing.** `Page.title`,
  `Page.meta_description` and `Page.og_image` are seeded and editable under
  Pages in the console, and no site template reads them — all 25 pages pass
  literals to `partials/page_meta.html`. This is the most misleading thing in
  the console today and it is Phase 2's remaining work; it touches all 25
  templates at once, which is why it was not done mid-phase.
- **The cookstove page's `benefits` loop**, which Phase 5's scope listed. It
  sits beside `programme-attributes` and `process-steps`, both still literal
  because no programme template reads the Phase 3 models yet. That page wants
  one pass, not a sliver.
- **Photographs are still template literals.** A photo-name field would be one
  typo away from a 500 under hashed static files, which is a latent risk
  `HomePage.video_name` already carries. Photographs need the plan's
  `MediaImage` model.
- **An editor who may see a list but not edit it gets a 403 on clicking a row**
  rather than a read-only view — true since Phase 1 for the impact figures and
  the settings records, and now for the privacy policy too. Two tests document
  it; Phase 9 owns the fix.

### Phase 6, precisely where it stops

Built: the Events page and both Gallery pages read from the database — `Event`,
`Album`, `AlbumImage`, two console modules (34 now), and
`apps/content/photos.py`, which resolves a photograph's renditions. All 26
pages match the golden HTML; one file was re-recorded on purpose and the commit
says exactly what moved in it.

The three consultation notices on the Events page are `Event` rows now, seeded
out of the page's own markup by `tools/generate_event_seed.py` rather than
retyped. The status badge — "Upcoming", "Open for feedback", "Happening today",
"Closed" — is worked out from each event's dates by the same rule
`static/js/components/events.js` uses in the browser, and two tests hold the
two in step, one of them by reading the labels out of the JavaScript. There is
no `sort_order` on an event: the dates are the order.

The gallery's photo count is counted, not stored, and it counts the
photographs whose files actually resolve, so the badge and the grid cannot
disagree. A photograph is a base name plus the widths that exist for it; the
URLs are built in `apps/content/photos.py` rather than with `{% static %}`,
because `{% static %}` raises under hashed static files for a name that is not
in the manifest — the 500 this file has warned about since Phase 4. A mistyped
photo name now leaves a gap instead.

Not built, deliberately:

- **The two event detail pages, and `EventAgendaItem` / `EventStep`.** Every
  word on them is invented — a January 2027 Manikganj consultation, a feedback
  round to 9 January 2027, an agenda, a venue, an organiser. Seeding a
  fabricated Gold Standard consultation notice would put it two clicks from
  being published as fact by somebody who does not know it was invented; today
  it takes a developer editing `pages.py`. Both pages stay UNLISTED. The models
  and the route those templates need are listed in `CMS-PLAN.md` §6 Phase 6,
  along with what entering the three real notices would take.
- **The notice bar.** Green Spark asked for it to be removed, its only content
  is invented, and a bar that appears on its own when a feedback window opens
  would change the HTML of every page with nobody touching the code. It belongs
  with Phase 8, driven by the `Event` whose window is open.
- **FullCalendar in the console.** The vendored library is not downloaded and
  nothing here downloads anything without asking. The events list sorts by
  date, filters by type and shows the derived status.
- **Uploading a new photograph.** These rows name files that ship with the
  site. An upload needs its renditions generating — the plan's `MediaImage` —
  and the server side is ready (`MEDIA_ROOT`, the nginx block, the 12 MB body
  limit, Pillow). It is the next thing worth doing for the gallery and it is
  what the project, team and programme pages need too.

Two bugs found by measuring rather than looking, both reproduced rather than
fixed, because fixing either changes the HTML:

- **`gallery-3` is served as `height="671"` and the file is 649; `gallery-8` as
  `680` and the file is 661.** The grid shifts slightly as those two load.
  Clearing the two fields in the console and saving measures the file instead.
- **"Published 24 June 2025" sits inside `<time datetime="2025-06-25">`** on
  all three event cards — the start date, not the publication date. Machine
  metadata contradicting the words.

One trap this used to carry, **fixed in Phase 9**: a field that ran the
limited-HTML validator got the rich-text editor, and CKEditor writes
`<p>…</p>`, so a template printing such a field as text — as
`<p class="lead">{{ about.hero_lead }}</p>` does — would have shown the tags
to visitors the first time an editor touched it. Several standfirsts wired in
Phase 5 carried that mismatch. The editor is now decided by the model's
`MARKUP_FIELDS`, which names the four fields a page actually renders as
markup, and two tests hold it. The validator still runs on the wider set:
those fields accept `<strong>` and print it escaped, which is the old
behaviour and is what their templates expect.

### The console menu, and uploading a photograph

Green Spark asked for the lists in the side menu — Gallery with Album and
Image under it, the images listed with an upload button at the top and edit
and delete on each row, and the same for Projects, Events and the FAQ, with
Web left as just the page settings. The menu had gone the other way: anything
belonging to a page was reachable only through that page.

So the sidebar groups all 36 modules by the part of the website they belong to
— Home page, About us, Projects, Events, Gallery, News, FAQ, Privacy, then
Messages, Settings, People — and a page screen under Web is the page's
address, browser title, search description, status and bands, with links to
its content at the foot. A test walks the registry and fails if a module is
missing from the sidebar; another checks every icon a module names against the
console's sprite, because a name with no symbol behind it draws nothing at all
and says nothing about it.

Photographs are their own list now, with a thumbnail column, and **a
photograph can be uploaded**: jpg, png or webp up to 10 MB, scaled down to
1600 pixels on the way in, measured from the file that is kept. An album's
cover can be uploaded too, and an album with no cover falls back to its first
photograph, so a new album is usable as soon as it has one picture in it.
What is still missing is renditions — an upload is one file at one size — and
that is the plan's `MediaImage`.

### Phase 7, precisely where it stops

Built: `Post`, `PostCategory`, `PostSection`, two console modules, the two
news templates and the home page's news band reading from them. **The section
still answers 404**, because every post the design build carried was invented
and none of it is seeded. It comes back when Green Spark publishes a real post
and sets News and the article page live in the console.

The four categories are seeded — they are the filter chips, not content — and
a category with nothing published in it is not offered as a chip.

Three bugs in those templates were fixed rather than carried over, because no
visitor has ever seen them: the share buttons named `gssl.thingbd.com` (they
are built from `SITE_URL` now), the reading time did not match the body (it is
counted from the words), and `data-photo` was a leftover nothing reads.

The article body is **headed sections**, like the privacy policy, so a heading
cannot arrive inside the markup an editor types. The article page is
slug-driven at `news-insights/<slug>/`, sharing the `news_article` row in the
`Page` table as its switch. An illustration name that is not on disk is
refused when the post is saved, because `{% static %}` raises for it in
production and the share-card image goes through it.

Those two pages are **not** in the golden harness — an offline page serves 404
and there is nothing of it to keep identical. `apps/content/tests_news.py`
holds the templates to the design build's markup instead.

### Phase 8, precisely where it stops

Built: a working feedback and grievance channel, and the handling both it and
the contact form needed.

- **The feedback form is real.** The design build's was a demo —
  `action="#"`, an attribute that faked success, an invented reference number.
  It now has the same honeypot and throttle as the contact form, is stored
  before it is emailed, and carries a reference derived from the row's id,
  shown once to the sender and kept out of the URL. **The page stays
  OFFLINE**, because Green Spark asked for no feedback page; it is a switch in
  the console when they want it.
- **An attachment is not public.** A grievance may carry a photograph of a
  person, so attachments go to `PRIVATE_ROOT` (outside `MEDIA_ROOT`, no nginx
  location, and a test fails if the shipped config ever names it), the storage
  class refuses to produce a URL at all, and the only way to one is a console
  view that requires signed-in staff and writes to the activity log. The
  release script creates the directory. **Back it up** — see the Backups
  section of `deploy/RUNBOOK.md`.
- **What came in is read, never rewritten.** No console form can change a
  visitor's words. The status, the reply and internal notes are a separate
  small form on the detail screen, over fields the module declares; a module
  can be read-only and still take one.
- **Both lists export to CSV**, with the search and filters that are on
  screen, and the export is logged.
- **Where mail goes is editable** under Settings › Email, with a value set in
  the environment still winning.

Not built, and Phase 9's: drafts and preview, scheduled publishing, revisions
with a diff and restore, an audit trail beyond what is already logged, soft
delete, and the read-only view an editor should get instead of a 403.

### The programme's own records, and the old panel

Green Spark asked for the old panel's Client, Survey, Product and Sales menus
in this console, with their data. `apps/operations/` holds the models and the
console lists; **the data is not here**, and loading it is one command away
from being done:

1. `manage.py import_operations old/ --api https://ics.greensparksolutions.com
   --username NAME --dry-run` — signs in, fetches every endpoint, saves what
   comes back into `old/`, reports what it found, and writes **no** rows. The
   password is asked for at the prompt; it is deliberately not an argument,
   because an argument is in the shell's history and in the process list.
   (`OLD_PANEL_PASSWORD` works for a run nobody is watching.)
2. The same without `--dry-run` loads it. Run it again whenever: rows are
   matched on the id they had in the old system, so a second run updates.
3. Delete `old/` afterwards. The command writes a `.gitignore` into it so it
   cannot be committed, but it is still names, phone numbers and national IDs
   sitting on a laptop.

The API is the Django app at `/home/am/code` on the droplet
(`ics.greensparksolutions.com`), the one the dead Next.js panel at `admin.`
talked to. It answers 401 without a login, so the records are not public.
Saved files still work instead of `--api`, for when the server can only be
reached from somewhere else — `manage.py import_operations --help` lists the
URLs and the file names.

**This has been run once, on 30 November 2026**, and the models were fitted to
what came back rather than to what the old panel's source suggested. What it
holds: 8 divisions, 3 districts, 9 upazilas, 9 regions, **200 clients**, 2
products, **1383 surveys**, no sales. Four things that only the real data
showed:

- Survey dates are `19.08.2024` and `15.08.24`, not ISO, and one is
  `6/26/24`. A parser that reads ISO only empties the column for all 1383.
- `meals_cooked_per_day` is "2-3", not a number.
- A client's upazila, union, village and field officer come back as whole
  objects, not names.
- One client has **-1 children** and one survey a longitude of **8999476**;
  both are refused by a positive-integer or a ten-digit column, and the first
  run stopped on it after importing nothing. One bad row no longer stops the
  rest: it is reported with the id it had, and the import carries on.

**What the import says is worth a look** — reported, never corrected, because
it is Green Spark's data: 10 surveys dated in the future (2028 to 2035), 1
with no readable date (its date field says "Surver Data of Sample"), 1 with a
location outside Bangladesh, and 1 client with a negative number of children.

Photographs and signed forms are **not** copied: the addresses they had on
the old server are kept in `legacy_pdf` and `legacy_images` on each row, so
whoever copies the files later knows where they came from. 600 client files
and 4106 survey files are waiting there.

Photographs and signed forms are **not** fetched: they are files on the old
server, and copying them is a separate job with its own permissions. The
survey questionnaire asks more than its own list shows, so whatever the
importer does not recognise is kept in that survey's `extra` rather than
lost — the full schema has to come from the API's serializer.

The models use the old panel's own field names on purpose. Clients, surveys
and sales are above an editor's rank; nothing there deletes below an
administrator; a signed survey form is stored like a grievance attachment,
off the public web. The old panel's four field roles are not built.

**Use the backup, not the API, for the full set.** The API above has no
sales, no stock, no staff and no files, which is why a server loaded only from
it shows 0 sales and products at 0. The old system's own backup has all of it,
and `deploy/import_backup.sh OWNER/NAME` (DEPLOY-PROMPT step 6) fetches it on
the server and runs `import_old_database`. That brings the 200 sales, the
stock deliveries as raw materials (Product › Raw material deliveries), the
products' and parts' stock, the 13 staff accounts (switched off, without
passwords, each in the role matching its old one: admin as Office admin,
field_user as Field officer, field_supervisor as Supervisor), and the
photographs and signed forms. It is safe to run on top of the API import:
rows are matched on their old ids. A survey dated after the year it was
recorded (the 2028 to 2035 dates) is moved to the year it was recorded, and
the date as written is kept in its `extra`.

### Phase 9 and Phase 10

Both done. The detail is in `CMS-PLAN.md`; what you need before touching the
code:

- **A revision on every save**, listed on the form screen as "Earlier
  versions" with a button to put one back. A restore keeps what it replaces,
  so it can be undone. Twenty per record. It puts back the record's own
  fields, **not** its child rows.
- **A trash**, at the foot of the Settings menu. Deleting keeps the copy. A
  publisher restores, an administrator empties, emptying is POST-only and
  logged. What cascaded with a record does not come back with it.
- **The read-only view** an editor gets instead of the 403 this file listed as
  a rough edge from Phase 5 onwards.
- **Preview** — `apps/website/preview.py`. A signature over a model and a
  primary key, good for a day, on the record's real page with a bar saying so
  and `noindex` + `no-store`. Minted by the console's Preview button. It is
  not a login and writes nothing. Only records with a page of their own: an
  article and a gallery album.
- **Scheduled publishing** — `apps/content/publishing.py`. Live is
  `published AND (publish_at IS NULL OR publish_at <= now)`. **Nothing runs at
  the appointed hour**; the state is derived in the query and on the record,
  which are written side by side so they cannot drift. Do not add a cron job
  that flips the flag: that is two sources of truth and the plan says why.
- **`MARKUP_FIELDS` on a model** is what puts the rich-text editor on a field,
  not the limited-HTML validator. Eight fields accept `<strong>` and print it
  escaped; four are rendered as markup. Two tests hold the ends together.
- **Calendars and clocks** on date and time fields: flatpickr 4.6.13,
  vendored, the same build and the same `Y-m-d` as the panel Green Spark had.
  The inputs stay `type="text"` — which is what flatpickr attaches to, and
  what still takes a typed date if the script never loads.
- **Light and dark mode.** Both palettes are read off that panel's own
  Tailwind config. The mode is a cookie, read by the view and written on
  `<body>` as `data-cns-theme`, so the right one is in the first byte: the
  usual head-script trick is an inline script, which the CSP refuses.
- **`django.contrib.admin` is gone.** There is no `/admin/`, no
  `ADMIN_URL`, no `DJANGO_ADMIN_URL`. A test walks every model in
  `apps.content`, `apps.website` and `apps.operations` against the console
  registry — **add a model and that test fails until it has a screen.**
- **No policy carries `'unsafe-inline'`** any more, and a test says so.
- **`manage.py seed_content`** repairs the role groups and the Page rows a
  restored database can be missing, and prints an inventory. `--check` writes
  nothing. There is no `--demo`, deliberately; a test asserts the flag's
  absence with the reason beside it.
- **`deploy/backup.sh`** covers the database, `MEDIA_ROOT` and
  `PRIVATE_ROOT`. `RUNBOOK.md` has the cron line and the two steps it does
  not do.
- **CKEditor is the npm distribution, 47.6.1, not the CDN build.** From v44
  the `GPL` licence key is only accepted on the npm channel; the CDN build
  refuses it and the editor comes up read-only. `enhance.js` destroys a
  read-only editor and puts the plain textarea back, and a test reads the
  bundle's UMD preamble to check the global name matches. Both guards exist
  because the editor silently did not work at all for eight phases.
- **No page runs the same query twice**, and
  `apps/website/tests_performance.py` holds that. It is the rule that catches
  a deferred field or a loop over rows: the header was fetching each
  project's `stage` one row at a time, 332 queries across the 26 pages, now
  150 with the rendered bytes identical. **The site map is not cached**, on
  purpose — that file's second class says why.

### When the golden check "fails" and nothing is wrong

`snapshot_pages --check` renders against whatever database is configured, and
several of the 24 pages are content-driven. Add a real event in the console
and `/events/` legitimately changes: a fourth card, and "4 items shown"
instead of three. That is the harness doing its job, not a bug — the whole
point is that a change to what a page says has to be seen and agreed rather
than slipping through.

So when it reports a difference, read the diff before anything else.

- **Content you meant to add** → re-record with `manage.py snapshot_pages`
  and let the diff be the review. That is the one legitimate reason.
- **Markup you did not mean to change** → the change is the bug. Never
  re-record to make it go away.

If you want to check the code alone, run it against a fresh database, which
is what the test suite does anyway:

    DJANGO_DB_PATH=/tmp/parity.sqlite3 python manage.py migrate
    DJANGO_DB_PATH=/tmp/parity.sqlite3 python manage.py snapshot_pages --check

## Conventions worth knowing before you touch anything

- **Routes stay in code.** `apps/website/pages.py` is the route map; only
  content moved to the database. A URLconf is built once at startup, so
  DB-driven routes break a fresh install before `migrate` and need a restart
  after every edit. This is a deliberate deviation from the plan. A page that
  is one of many — a project, an album — is a slug route in `urls.py`
  instead, with its own view: the route is still code, and only which rows
  exist comes from the database. Both keep a row in the `Page` table for the
  sections and the status every one of those pages shares, and their golden
  files are named `project_<slug>` and `album_<slug>`.
- **An unknown section key means visible.** `SectionVisibility.__missing__`
  returns `True`. Wiping the table shows too much, which is recoverable;
  showing nothing is not. There is a test documenting the trade-off.
- **Strict CSP.** No inline styles, no inline scripts, no `on*=` handlers, no
  third-party loads — in the console as well as the site. Tests enforce it. A
  content field is not a way round it: the rich-text whitelist refuses `style=`
  and every `on*` attribute, and there are tests that a policy section and an
  FAQ answer cannot put either on a page.
- **Anything derivable from row order is derived in the template, never
  stored** — card numbers, "first one open" flags, reveal delays, "3 of 5"
  labels, accordion ids, step counts, a contents list. Reordering in the
  console cannot then put two things out of step. Phases 4 and 5 both lean on
  this; `CMS-PLAN.md` lists each case.
- **A view reads a singleton with `Model.objects.filter(pk=1).first() or
  Model()`**, never `load()`, so rendering a page cannot write a row. The
  field defaults carry the wording the template had, which is why most page
  singletons are not seeded at all.
- **Seed data lives in migrations, never in fixtures.** Phase 5's seed
  migrations were written by generators that read the templates and refuse to
  write a file unless reassembling the content gives back the markup byte for
  byte. That is how the curly apostrophe in “the community’s needs” and the
  `&amp;` inside a Gold Standard registry URL survived intact. Worth copying
  for any phase with more than a paragraph or two to move.
- **Invented content is never LIVE, and never seeded.** The news pages, the two
  event detail pages and the feedback page still carry the design build's
  sample content. `event_detail` and `event_feedback_round` are UNLISTED:
  reachable for review, linked from nothing, not indexed. A test asserts none
  of them is LIVE. Phase 6 held the same line in the database: the design
  build's six events and five of its six gallery albums were invented, and none
  of them is seeded, so the console lists the three real notices and the one
  real album and nothing made up.
- **Pages have three states**, in `pages.py`: LIVE, UNLISTED (routed, noindex,
  out of the sitemap), OFFLINE (404, template kept).
