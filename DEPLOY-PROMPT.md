# Context prompt — put this project in a fresh GitHub repo and on a live server

Paste everything below the line into a new AI assistant session, or follow it
yourself. It is written to be enough on its own: what the project is, how to
get it into an empty GitHub repository, and how to get it onto a server with
its database, including the data that is deliberately not in git.

---

## What you are working on

**Green Spark Solutions Australia** — the website for a carbon project
developer working in Bangladesh, Nepal and Cambodia, plus the panel their
staff edit it with. It is production work on a real company's live site, not
a prototype.

- **Django 5.2 LTS, Python 3.12, SQLite** in WAL mode. No other database, no
  Redis, no queue, no Node at runtime. It is meant to run on one small
  droplet.
- **Four Django apps**: `apps/website` (the public pages, the contact and
  feedback forms), `apps/content` (about forty models holding every word of
  the site), `apps/console` (the panel at `/office/`), `apps/operations`
  (the programme's own records — clients, surveys, products, sales).
- **There is no Django admin.** `django.contrib.admin` is not installed and
  `/admin/` answers 404. The console is the only way in, and a test walks
  every model in the project against the console's registry to keep it that
  way.
- The repository root holds `CMS-PLAN.md` (the ten phases the content system
  was built in, and why each decision went the way it did), `HANDOFF.md` (the
  current state of the code) and `AI-HANDOFF.md` (the older context prompt,
  written before the content moved into the database — read the first two
  first). `gssl_site/README.md` is the developer guide;
  `gssl_site/deploy/RUNBOOK.md` is the step-by-step server build, and it is
  more detailed than this file — follow it for anything this file only
  summarises.

### Two things about this project that are not optional

**1. The golden-HTML harness.** Every published page is rendered and stored
byte for byte under `gssl_site/apps/website/golden/`. Content moved into the
database without the markup moving, and that is proved on every run:

    python manage.py snapshot_pages --check     # 26 pages, byte for byte

**Never re-record a golden file to make a failure go away.** If a page no
longer matches, the change is the bug. `manage.py snapshot_pages` (without
`--check`) rewrites them and is only run when someone has deliberately
changed what a page says.

**2. Nothing invented is ever published.** The design build this was made
from carried sample articles, events and albums. None of them were seeded,
the sections that would show them are `OFFLINE` until Green Spark has real
content, and there is no `--demo` flag anywhere. Do not add placeholder text,
and do not turn a section on to make a page look fuller.

### The four checks, before every push

Run all four from `gssl_site/`, with that project's own virtualenv:

    python manage.py test                        # 608 tests
    python manage.py snapshot_pages --check      # 26 pages, byte for byte
    python tools/check_static_refs.py            # every /static/ reference exists
    python manage.py makemigrations --check --dry-run

On Windows the interpreter is `.venv\Scripts\python.exe`; on the server it is
`/srv/gssl/venv/bin/python`.

---

## Part 1 — into an empty GitHub repository

### Before you push anything

1. **Check what the history contains.** This pushes every commit, not just
   the current files. Secrets are kept out by `.gitignore` (`.env`, `*.sqlite3`,
   `gssl_site/private/`, `gssl_site/media/`), but confirm rather than assume:

       git log --all --name-only --pretty=format: | sort -u | grep -Ei '\.env$|\.sqlite3$|private/|credential|secret'

   That should print nothing. If it prints something, stop and say so — a
   secret in history is not fixed by deleting the file in a new commit.

2. **Know which branch holds the work.** In the existing repository `main`
   holds only the frozen static design build; everything since is on
   `claude/loving-hopper-gc5fhq`. In a fresh repository that branch should
   almost certainly become `main`.

3. **Decide public or private.** The current public mirror is public on
   purpose — the server clones it with no credentials. If the new repository
   is private, the server needs a deploy key, and the clone command in
   `RUNBOOK.md` §3 changes.

### The push

Create the empty repository on GitHub first — no README, no .gitignore, no
licence, so there is nothing to merge with. Then, from the repository root:

    git remote add newrepo https://github.com/OWNER/NAME.git
    git push newrepo claude/loving-hopper-gc5fhq:main

That makes the work the new repository's `main`. If you want the whole
history of every branch instead:

    git push newrepo --all
    git push newrepo --tags

Then set the default branch on GitHub if it is not already `main`, and check
the result: `git ls-remote newrepo` should show what you expect.

### What is deliberately **not** in the repository

- `gssl_site/db.sqlite3` — the database.
- `gssl_site/media/` — photographs uploaded through the console.
- `gssl_site/private/` — files visitors attached to feedback and grievances.
- `gssl_site/.env` — the secrets. `gssl_site/.env.example` lists every
  variable with a comment; copy it and fill it in.

Those four are the whole of "what git does not have", and Part 2 covers each.

---

## Part 2 — onto a live server, with the database

`gssl_site/deploy/RUNBOOK.md` is the real procedure, numbered 0 to 12, and it
covers nginx, the systemd unit, Let's Encrypt, and the DNS cutover. Follow
it. What is below is the database and content half of it, which is the part
people get wrong.

### The content is in the migrations, so `migrate` loads the site

Every word of the website — the home page, the programmes, the seven
projects, the FAQ, the privacy policy, the site map — ships in
`apps/content/migrations/`. There are no fixtures and nothing to import. On
an empty database:

    cd /srv/gssl/app/gssl_site
    sudo -u gssl DJANGO_ENV_FILE=/etc/gssl/gssl.env \
      DJANGO_SETTINGS_MODULE=config.settings.prod \
      /srv/gssl/venv/bin/python manage.py migrate

and the site is there, complete. Confirm it, and get an inventory:

    ... manage.py seed_content --check

`seed_content` also repairs the two things a *restored* or squashed database
can be missing — the three console role groups, and a `Page` row per route —
so run it without `--check` on any database that did not start empty.

### The first console account

    ... manage.py seed_content --admin NAME

It asks for the password twice, at a prompt. Never pass a password as an
argument: it goes into the shell's history and into `ps`.

A superuser also ranks as an administrator. Accounts created later start
read-only until someone puts them in a group, so adding staff never hands out
write access by accident.

### The one thing `migrate` does **not** bring: the programme's records

`apps/operations` — 200 clients, 1383 surveys, the products, the regions —
came out of Green Spark's old Next.js panel and is **not** in any migration,
because it is real personal data: names, phone numbers, national IDs and the
locations of people's homes. Two ways to get it onto the server, and no third:

**Either** run the importer on the server, straight from the old panel:

    ... manage.py import_operations old/ --api https://ics.greensparksolutions.com --username NAME

It signs in itself and asks for the password at a prompt (or reads
`OLD_PANEL_PASSWORD` for an unattended run). It can be run twice — every row
is matched on the id it had there — it names any field it has no column for
rather than dropping it quietly, and it does not fetch photographs or signed
forms. It drops a `.gitignore` holding `*` into whatever folder you give it,
because that folder will contain personal data. Delete the folder afterwards.

**Or** copy the database file up, if a machine already has it:

    sqlite3 db.sqlite3 ".backup 'send.sqlite3'"     # WAL: never plain cp
    scp send.sqlite3 user@server:/tmp/
    # then, as the gssl user, stop the service, move it into place, start it

Over `scp`, never through git, never through a file-sharing link. If you take
this route the database arrives with the site content *and* the records in
one file, so do not run `migrate` into a different file afterwards and wonder
where everything went.

### Uploads and attachments

    /srv/gssl/media/      photographs uploaded through the console — nginx serves these
    /srv/gssl/private/    feedback and grievance attachments — nginx must NOT serve these

`deploy/release.sh` creates both and prints their paths. The private one is
`0750` and is handed out one file at a time by the console to signed-in
staff; a grievance may carry a photograph of a person, so if you find an
nginx `location` for it, that is a bug — remove it.

### Backups, which are the actual reason the above matters

    sudo -u gssl /srv/gssl/app/gssl_site/deploy/backup.sh

Three things, not one: the database through sqlite3's own `.backup` with an
`integrity_check` on the copy, and `media/` and `private/` as separate
archives. A backup of the database alone restores a gallery in which every
photograph 404s. Put it in cron (the line is in `RUNBOOK.md`), copy the
result **off** the droplet, and once — properly once — restore one somewhere
else to prove it works.

### Updating, from then on

    sudo -u gssl git -C /srv/gssl/app pull
    sudo -u gssl /srv/gssl/app/gssl_site/deploy/release.sh
    systemctl reload gssl

`release.sh` installs, runs `check --deploy`, migrates, collects static, and
stops at the first failure, so a broken release never reaches the reload.

### Environment variables you cannot skip

`config.settings.prod` refuses to start without them, on purpose:

    DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, DJANGO_SITE_URL (https://),
    DJANGO_DB_PATH, DJANGO_STATIC_ROOT, DJANGO_MEDIA_ROOT, DJANGO_CONSOLE_URL

`DJANGO_CONSOLE_URL` should be something less guessable than `office/`.
There is no `DJANGO_ADMIN_URL` any more. `gssl_site/.env.example` has the
full list with comments; `RUNBOOK.md` §5 has the values for this site.

### Before any visitor sees it

- `curl -I https://HOST/` — 200, and a `Content-Security-Policy` header with
  no `'unsafe-inline'` anywhere in it.
- `https://HOST/robots.txt` and `/sitemap.xml` name the real hostname, not
  `localhost`.
- Sign in to the console, change one line of text, and see it on the site.
  That is the whole point of the thing.
- Send one enquiry through the contact form and confirm it both arrives by
  email and appears in the console's Messages list.
- `RUNBOOK.md` §9 tests against the real hostname before DNS moves, and §11
  is the cutover with a rollback.
