#!/usr/bin/env bash
# Release the current checkout: install, check, migrate, collect static.
#
# Run as the gssl user, after `git pull`:
#   sudo -u gssl /srv/gssl/app/gssl_site/deploy/release.sh
# then reload the site:
#   sudo systemctl reload gssl
#
# Stops at the first failure, so a broken release never reaches the reload.
set -euo pipefail

VENV="${VENV:-/srv/gssl/venv}"
export DJANGO_ENV_FILE="${DJANGO_ENV_FILE:-/etc/gssl/gssl.env}"
export DJANGO_SETTINGS_MODULE=config.settings.prod

cd "$(dirname "$0")/.."

# The settings read DJANGO_ENV_FILE with python-dotenv, as whoever is running
# this. systemd reads the same file as root before dropping to gssl, so the
# service can be running happily while this script cannot see a single
# variable -- and what you get then is "DJANGO_SECRET_KEY must be set in
# production", which reads like the key is missing rather than unreadable.
# Say which it is.
if [ ! -e "$DJANGO_ENV_FILE" ]; then
  echo "No environment file at $DJANGO_ENV_FILE." >&2
  echo "Copy gssl_site/.env.example to it and fill it in -- RUNBOOK.md step 5." >&2
  exit 1
fi
if [ ! -r "$DJANGO_ENV_FILE" ]; then
  echo "$DJANGO_ENV_FILE is not readable by $(id -un)." >&2
  echo "Fix it with: chown root:gssl $DJANGO_ENV_FILE && chmod 640 $DJANGO_ENV_FILE" >&2
  exit 1
fi

"$VENV/bin/pip" install --quiet -r requirements.txt
"$VENV/bin/python" manage.py check --deploy --fail-level WARNING
"$VENV/bin/python" manage.py migrate --noinput
"$VENV/bin/python" manage.py createcachetable
"$VENV/bin/python" manage.py collectstatic --noinput --verbosity 0

# Uploaded photographs. Unlike static, nothing recreates these -- the release
# only has to make sure the directory is there and ours, because nginx serves
# it directly and the first upload would otherwise fail on a fresh server.
# config.settings.prod creates it too; this prints it, so a release makes the
# path visible rather than leaving it to be discovered when a photo 404s.
MEDIA_ROOT="$("$VENV/bin/python" -c 'import django; django.setup(); from django.conf import settings; print(settings.MEDIA_ROOT)')"
mkdir -p "$MEDIA_ROOT"
echo "Uploads: $MEDIA_ROOT  (nginx must serve /media/ from here; back it up)"

# Files a visitor attached to a grievance. The opposite of the above: nginx
# must NOT serve these, because a grievance may carry a photograph of
# somebody. They are handed over by the console, to signed-in staff.
PRIVATE_ROOT="$("$VENV/bin/python" -c 'import django; django.setup(); from django.conf import settings; print(settings.PRIVATE_ROOT)')"
mkdir -p "$PRIVATE_ROOT"
chmod 750 "$PRIVATE_ROOT"
echo "Attachments: $PRIVATE_ROOT  (nginx must NOT serve this; back it up)"

echo "Ready: $(git rev-parse --short HEAD). Now run: sudo systemctl reload gssl"
