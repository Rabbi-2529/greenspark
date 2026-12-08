# Server upload prompt: put greensparksolutions.com live

Paste everything below the line into a new AI assistant session that has a
shell on the server, or follow it yourself, step by step. It is written to
stand on its own. `gssl_site/deploy/RUNBOOK.md` is the detailed version of
every step. When this file only summarises something, follow the runbook.

**Is the site already live?** Then this is not the file you need: use
`SERVER-UPDATE-PROMPT.md`, which updates the code and brings in the whole old
database.

---

## What you are deploying

**Green Spark Solutions** is the website of a carbon project developer
working in Bangladesh. It also includes the console its staff use to edit the
site and keep the programme's records. This is production work on a real
company's live domain.

- **Code.** It is in `https://github.com/Rabbi-2529/greenspark`, branch
  `main`, folder `gssl_site/`. The repository is public, so the server clones
  it without credentials.
- **Stack.** Django 5.2 on Python 3.12 or later, with SQLite in WAL mode.
  - gunicorn runs under systemd (`deploy/gssl.service`, `deploy/gunicorn.conf.py`).
  - nginx sits in front (`deploy/nginx.conf`).
  - There is no Redis, no Node and no queue.
- **Server.** The `green-ics` DigitalOcean droplet, Ubuntu 24.04, `170.64.218.194`.
  - Cloudflare sits in front of the domain.
  - The current live site is a Next.js app on DigitalOcean App Platform. It
    keeps running until DNS is switched, and switching DNS back is the
    rollback.
- **No Django admin.** The console at `/office/` is the only way in, and
  `/admin/` answers 404.

## Rules that are not optional

1. **Never put these in git:**
   - `.env` or `/etc/gssl/gssl.env`;
   - any `*.sqlite3` file;
   - `media/` or `private/`;
   - the old system's backup.

   They hold secrets or personal data: names, phone numbers, national IDs,
   home locations and signed forms. Move them over `scp`, or let
   `deploy/import_backup.sh` fetch them on the server (step 6).
2. **Never pass a password on the command line.** Use the prompts.
3. **Nobody may change the super admin's password except the super admin.**
   The console enforces this. Do not work around it in the shell for anyone
   else.
4. **Don't invent content.** Sections the company has no real content for
   are offline on purpose.

## Step by step (run as `root`)

### 0. Pre-flight

    df -h /                         # needs ~500 MB free; apt clean && journalctl --vacuum-time=7d if not
    ss -ltn | grep ':8000'          # must print nothing

In Cloudflare, write down the current apex and `www` DNS records before
changing anything. They are your rollback.

### 1. Packages, account, layout

    apt update && apt install -y python3-venv python3-pip sqlite3 nginx git
    adduser --system --group --home /srv/gssl gssl
    mkdir -p /srv/gssl/{app,data,static,media,private} /etc/gssl
    chown -R gssl:gssl /srv/gssl

### 2. The code and the virtualenv

    sudo -u gssl git clone https://github.com/Rabbi-2529/greenspark.git /srv/gssl/app
    sudo -u gssl git -C /srv/gssl/app checkout main
    sudo -u gssl python3 -m venv /srv/gssl/venv
    sudo -u gssl /srv/gssl/venv/bin/pip install -U pip

### 3. The environment file

    /srv/gssl/venv/bin/python -c "import secrets; print(secrets.token_urlsafe(64))"   # copy the output
    cp /srv/gssl/app/gssl_site/.env.example /etc/gssl/gssl.env
    nano /etc/gssl/gssl.env
    chown root:gssl /etc/gssl/gssl.env && chmod 640 /etc/gssl/gssl.env

Set at least these values:

    DJANGO_SECRET_KEY=<the string you just generated>
    DJANGO_ALLOWED_HOSTS=greensparksolutions.com,www.greensparksolutions.com
    DJANGO_SITE_URL=https://greensparksolutions.com
    DJANGO_DB_PATH=/srv/gssl/data/db.sqlite3
    DJANGO_STATIC_ROOT=/srv/gssl/static
    DJANGO_MEDIA_ROOT=/srv/gssl/media
    DJANGO_PRIVATE_ROOT=/srv/gssl/private
    DJANGO_CONSOLE_URL=office/
    DJANGO_BEHIND_PROXY=1
    DJANGO_SECURE_SSL_REDIRECT=1
    DJANGO_HSTS_SECONDS=300
    DJANGO_HSTS_INCLUDE_SUBDOMAINS=0
    DJANGO_HSTS_PRELOAD=0

- **HSTS** starts at 300 seconds on purpose. Raise it to 31536000 only after
  a week of the site running well (RUNBOOK step 12).
- **Email.** `DJANGO_EMAIL_HOST` can stay empty for now. Enquiries are still
  saved and listed in the console.

### 4. Install, check, migrate, collect static

    sudo -u gssl /srv/gssl/app/gssl_site/deploy/release.sh

The script stops at the first failure. In order, it:
- installs the requirements;
- runs `check --deploy` and refuses on any warning;
- migrates, which loads every page of the website;
- creates the cache table;
- collects static files;
- creates `media/` and `private/`.

### 5. The first console account (the super admin)

    cd /srv/gssl/app/gssl_site
    sudo -u gssl DJANGO_ENV_FILE=/etc/gssl/gssl.env DJANGO_SETTINGS_MODULE=config.settings.prod \
      /srv/gssl/venv/bin/python manage.py createsuperuser

It asks for the username, email and password at a prompt. Only this account
can change its own password.

Every later account is made in the console. Each starts read-only until it is
given a role.

### 6. The programme's records, from the old system's backup

`migrate` does not bring the clients, surveys, sales, products, raw
materials, stock, regions or staff, nor their photographs and signed forms,
because they are personal data. They come from the backup of the old system,
which is kept in a private GitHub repository. One script fetches it on the
server and imports it. It needs step 4 done (the release and its folders),
not the running site, so it can run now or any time later:

1. **Make a token that can only read the backup.** On GitHub: Settings →
   Developer settings → Fine-grained tokens → Generate new token.
   - Repository access: *Only select repositories*, and pick only the backup
     repository.
   - Permissions: *Contents: Read-only*. Nothing else.
   - Expiry: 1 day.

2. **Check the disk.** The photographs and forms come to about 15.5 GB, and
   the script needs 22 GB free while it works. It checks this itself and
   stops before downloading anything if there is not enough room.

       df -h /srv/gssl

3. **Run the script, as root,** with the backup repository's `OWNER/NAME`:

       /srv/gssl/app/gssl_site/deploy/import_backup.sh OWNER/NAME

   It asks for the token at a hidden prompt; do not pass it any other way.
   Then it:
   - downloads the old database, does a dry run, then the import;
   - downloads the photographs and signed forms one kind at a time, checks
     each zip against the backup's `SHA256SUMS.txt`, puts the files on their
     records, and deletes the zips before the next kind;
   - deletes everything it downloaded when it finishes, or if it stops.

   It can safely be run twice: rows are matched on their old ids, and a
   record that already has its form or photograph keeps it. It reports
   anything it could not bring across.

4. **Delete the token on GitHub** once it has finished.

5. **Staff accounts come in switched off and without passwords,** each in the
   role that matches its old one. In the console, an administrator sets
   passwords and switches on the ones still in use.

**If the backup is on a disk rather than on GitHub,** copy the two items over
`scp` and run the import by hand:

    install -d -o gssl -g gssl -m 700 /srv/gssl/import
    # from the machine with the backup:
    scp -r "5-django-backend/db.sqlite3" "4-backend-media-files" root@170.64.218.194:/srv/gssl/import/
    # on the server:
    chown -R gssl:gssl /srv/gssl/import
    cd /srv/gssl/app/gssl_site
    E="sudo -u gssl DJANGO_ENV_FILE=/etc/gssl/gssl.env DJANGO_SETTINGS_MODULE=config.settings.prod /srv/gssl/venv/bin/python manage.py"
    $E import_old_database /srv/gssl/import/db.sqlite3 --dry-run
    $E import_old_database /srv/gssl/import/db.sqlite3 --media /srv/gssl/import/4-backend-media-files
    rm -rf /srv/gssl/import

### 7. Start the app, nginx and the certificate

    cp /srv/gssl/app/gssl_site/deploy/gssl.service /etc/systemd/system/
    systemctl daemon-reload && systemctl enable --now gssl && systemctl status gssl --no-pager
    cp /srv/gssl/app/gssl_site/deploy/nginx.conf /etc/nginx/sites-available/gssl
    ln -s /etc/nginx/sites-available/gssl /etc/nginx/sites-enabled/gssl
    grep -l 'localhost:3000' /etc/nginx/sites-enabled/*   # the old, dead apex block. Remove only that one:
    rm /etc/nginx/sites-enabled/website                     # leave admin and ics alone

**Certificate.** Use a Cloudflare Origin Certificate (RUNBOOK step 8,
option A):
1. In Cloudflare, go to SSL/TLS → Origin Server → Create Certificate, for
   `greensparksolutions.com` and `*.greensparksolutions.com`.
2. Save the certificate as `/etc/ssl/cloudflare/gssl.pem` and the key as
   `/etc/ssl/cloudflare/gssl.key` (`chmod 600` the key).
3. Point `ssl_certificate` and `ssl_certificate_key` in
   `/etc/nginx/sites-available/gssl` at those files.
4. Run `nginx -t && systemctl reload nginx`.

Then pass real visitor addresses through Cloudflare (RUNBOOK step 10):

    { curl -s https://www.cloudflare.com/ips-v4; curl -s https://www.cloudflare.com/ips-v6; } \
      | sed 's/^/set_real_ip_from /; s/$/;/' > /etc/nginx/conf.d/cloudflare-realip.conf
    printf 'real_ip_header CF-Connecting-IP;\nreal_ip_recursive on;\n' >> /etc/nginx/conf.d/cloudflare-realip.conf
    nginx -t && systemctl reload nginx

### 8. Test it before any visitor sees it

    curl -skI -H 'Host: greensparksolutions.com' https://170.64.218.194/ | head -6
    curl -sk  -H 'Host: greensparksolutions.com' https://170.64.218.194/sitemap.xml | head -5
    sudo -u gssl touch /srv/gssl/media/probe.txt
    curl -skI -H 'Host: greensparksolutions.com' https://170.64.218.194/media/probe.txt | head -1   # 200
    rm /srv/gssl/media/probe.txt

What to look for:
- The home page returns 200 with a `Content-Security-Policy` header.
- The sitemap names `https://greensparksolutions.com`.

Then browse the site from your own computer. Add
`170.64.218.194  greensparksolutions.com` to its hosts file and check:
- the home page and a project page;
- the Events page;
- one enquiry through the contact form, which should appear in the console's
  Messages;
- sign in at `/office/`, change one line of text, and see it on the site.

Remove the hosts line afterwards.

### 9. Go live: the DNS switch, in Cloudflare

1. In DNS → Records, point the apex `A` record and `www` at
   `170.64.218.194`, with the orange cloud on.
2. Leave the App Platform app running.
3. Watch the switch:

       curl -sI https://greensparksolutions.com/ | head -6    # no more "x-powered-by: Next.js"
       journalctl -u gssl -f

**Rollback.** Put the apex and `www` records back to what step 0 wrote down.

### 10. Backups, from day one

    sudo -u gssl /srv/gssl/app/gssl_site/deploy/backup.sh

The backup covers three things: the database (via sqlite `.backup`, with an
integrity check), `media/` and `private/`.
- Put it in cron. The line is in the RUNBOOK's Backups section.
- Copy the archives off the droplet.
- Restore one somewhere else once, to prove the backups work.

### Updating, from then on

    sudo -u gssl git -C /srv/gssl/app pull
    sudo -u gssl /srv/gssl/app/gssl_site/deploy/release.sh
    systemctl reload gssl

## After go-live

These are the next jobs:
- Connect Google Search Console and submit `https://greensparksolutions.com/sitemap.xml`.
- Then work through the SEO audit's fixes:
  - company structured data;
  - shorter titles;
  - gzip for HTML in nginx;
  - 301s for the three old notice addresses;
  - mobile load speed.
