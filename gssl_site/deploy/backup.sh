#!/usr/bin/env bash
# One night's backup: the database, the uploads, and the private attachments.
#
#   sudo -u gssl /srv/gssl/app/gssl_site/deploy/backup.sh
#   sudo -u gssl /srv/gssl/app/gssl_site/deploy/backup.sh /mnt/elsewhere
#
# Three things have to be copied, not one. The database holds the content, the
# logins and every enquiry. The uploads folder holds the photographs, which are
# files and are not in the database -- restoring the database alone gives you a
# gallery where every photograph 404s. The private folder holds what visitors
# attached to feedback and grievances, which may be a photograph of a person.
#
# The database is in WAL mode, so it is copied with sqlite3's own .backup and
# then checked, rather than with cp: cp of a live WAL database can produce a
# file that opens and is wrong.
#
# What this script does NOT do is get the copies off the droplet. A backup on
# the same disk as the thing it backs up is not a backup. Step 3 of the
# "Backups" section in RUNBOOK.md is the off-droplet copy, and it is the half
# that matters on the day.
set -euo pipefail

DEST="${1:-/srv/gssl/backups}"
KEEP_DAYS="${KEEP_DAYS:-30}"
STAMP="$(date +%F)"

VENV="${VENV:-/srv/gssl/venv}"
export DJANGO_ENV_FILE="${DJANGO_ENV_FILE:-/etc/gssl/gssl.env}"
export DJANGO_SETTINGS_MODULE=config.settings.prod

cd "$(dirname "$0")/.."

# The paths come from the settings, not from this file: one place decides
# where things live, and a backup that guessed would quietly copy nothing.
#
# Checked, not assumed. This used to read the command's output straight into
# `read`, which succeeds on an empty line -- so when the settings would not
# load, DB_PATH was "", sqlite3 created a 4 KB empty database at the
# destination, integrity_check called it "ok", and the script printed a
# successful backup. A backup that claims success and holds nothing is worse
# than one that fails, because nobody looks at it again until the day they
# need it.
if ! PATHS="$("$VENV/bin/python" - <<'SETTINGS'
import django
django.setup()
from django.conf import settings
print(settings.DATABASES["default"]["NAME"])
print(settings.MEDIA_ROOT)
print(settings.PRIVATE_ROOT)
SETTINGS
)"; then
  echo "Could not read the settings, so this script does not know what to" >&2
  echo "back up. Nothing was written. Fix the error above first." >&2
  exit 1
fi

DB_PATH="$(printf '%s\n' "$PATHS" | sed -n 1p)"
MEDIA_ROOT="$(printf '%s\n' "$PATHS" | sed -n 2p)"
PRIVATE_ROOT="$(printf '%s\n' "$PATHS" | sed -n 3p)"

for pair in "the database:$DB_PATH" "the uploads:$MEDIA_ROOT" "the attachments:$PRIVATE_ROOT"; do
  if [ -z "${pair#*:}" ]; then
    echo "The settings gave no path for ${pair%%:*}. Nothing was written." >&2
    exit 1
  fi
done

if [ ! -f "$DB_PATH" ]; then
  echo "There is no database at $DB_PATH. Nothing was written." >&2
  exit 1
fi

# 0700: this directory ends up holding national IDs and photographs of people.
mkdir -p "$DEST"
chmod 700 "$DEST"

echo "Backing up to $DEST"

# --- 1. the database ---------------------------------------------------------
DB_OUT="$DEST/db-$STAMP.sqlite3"
sqlite3 "$DB_PATH" ".backup '$DB_OUT'"
# A copy that cannot be read is worse than no copy, because it is believed.
CHECK="$(sqlite3 "$DB_OUT" 'PRAGMA integrity_check;')"
if [ "$CHECK" != "ok" ]; then
  echo "The database copy did not pass integrity_check: $CHECK" >&2
  rm -f "$DB_OUT"
  exit 1
fi
# integrity_check says "ok" about an empty file too, so look for the tables
# as well. A copy with nothing in it is the failure that looks like success.
TABLES="$(sqlite3 "$DB_OUT" "SELECT count(*) FROM sqlite_master WHERE type='table';")"
if [ "${TABLES:-0}" -lt 10 ]; then
  echo "The copy at $DB_OUT holds ${TABLES:-0} table(s), so it is not this" >&2
  echo "site's database. It has been deleted rather than left to be trusted." >&2
  rm -f "$DB_OUT"
  exit 1
fi
chmod 600 "$DB_OUT"
echo "  database:    $DB_OUT ($(du -h "$DB_OUT" | cut -f1))"

# --- 2. the uploads and the attachments -------------------------------------
# Separate archives, because they are restored in different circumstances and
# handed to different people: the uploads are published photographs, the
# attachments are not for anybody who has not signed in.
for pair in "media:$MEDIA_ROOT" "private:$PRIVATE_ROOT"; do
  name="${pair%%:*}"
  path="${pair#*:}"
  out="$DEST/$name-$STAMP.tar.gz"
  if [ ! -d "$path" ]; then
    echo "  $name: $path is not there yet -- nothing to copy"
    continue
  fi
  tar czf "$out" -C "$(dirname "$path")" "$(basename "$path")"
  chmod 600 "$out"
  echo "  $name:$(printf '%*s' $((12 - ${#name})) '')$out ($(du -h "$out" | cut -f1))"
done

# --- 3. throw away the old ones ---------------------------------------------
# A disk that fills up takes the site down, which is the one way a backup
# script can cause the outage it exists for.
find "$DEST" -maxdepth 1 -type f \
  \( -name 'db-*.sqlite3' -o -name 'media-*.tar.gz' -o -name 'private-*.tar.gz' \) \
  -mtime "+$KEEP_DAYS" -delete

echo "Kept $KEEP_DAYS days. Now copy $DEST off this droplet -- see RUNBOOK.md."
