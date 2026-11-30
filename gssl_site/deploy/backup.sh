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
read -r DB_PATH MEDIA_ROOT PRIVATE_ROOT <<EOF
$("$VENV/bin/python" - <<'PY'
import django
django.setup()
from django.conf import settings
print(settings.DATABASES["default"]["NAME"], settings.MEDIA_ROOT, settings.PRIVATE_ROOT)
PY
)
EOF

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
