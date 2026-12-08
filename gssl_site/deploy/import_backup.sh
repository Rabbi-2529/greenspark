#!/usr/bin/env bash
# Bring the old system's records and files in, straight from its backup
# repository on GitHub.
#
# Run as root on the server, once the site is up:
#   /srv/gssl/app/gssl_site/deploy/import_backup.sh OWNER/REPO
#
# OWNER/REPO is the private repository that holds "Green Spark Existing
# Backup". The script asks for a GitHub token that can read it: a
# fine-grained token with "Contents: Read-only" on that one repository. The
# token is typed at the prompt, never passed as an argument, and never saved.
#
# What it does:
#   1. Downloads the old database, does a dry run of the import, then the
#      import itself: places, clients, sales, surveys, products, raw
#      materials, stock and staff accounts (with their roles).
#   2. Downloads the photographs and signed forms one kind at a time (client
#      photos, installation photos, signed forms, survey photos). It checks
#      each zip against the backup's SHA256SUMS.txt, copies the files onto
#      their records, and deletes the zips before the next kind. That way the
#      disk never holds both the zips and the copies for all 15 GB.
#   3. Deletes everything it downloaded, even if it stops half-way.
#
# Without 22 GB free where the files go, it does step 1 only and says so:
# the records do not need the room, only the files do. Give the disk more
# room and run it again for the files.
#
# It can safely be run again: records are matched on their old ids, and a
# record that already has its form or a photograph keeps it.
set -euo pipefail

REPO="${1:-}"
if [[ ! "$REPO" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]; then
  echo "Usage: $0 OWNER/REPO   (the backup repository on GitHub)" >&2
  exit 2
fi
if [ "$(id -u)" -ne 0 ]; then
  echo "Run this as root: it works in /srv/gssl/import and runs the import as gssl." >&2
  exit 1
fi

APP="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${VENV:-/srv/gssl/venv}"
ENV_FILE="${DJANGO_ENV_FILE:-/etc/gssl/gssl.env}"
WORK="${IMPORT_DIR:-/srv/gssl/import}"
BACKUP="Green Spark Existing Backup"
API="https://api.github.com/repos/$REPO/contents"
# The photographs and forms, by the start of their zips' names. The website's
# own pictures (media-website-images-*) are not needed: the site ships its own.
KINDS=(client installation forms-pdf survey-image)

manage() {
  (cd "$APP" && sudo -u gssl env DJANGO_ENV_FILE="$ENV_FILE" \
    DJANGO_SETTINGS_MODULE=config.settings.prod "$VENV/bin/python" manage.py "$@")
}

# The files go to PRIVATE_ROOT. They come to about 15.5 GB, and the largest
# kind's zips need another 5.6 GB while it is copied.
NEED_GB=22
PRIVATE_ROOT="$(manage shell -c 'from django.conf import settings; print(settings.PRIVATE_ROOT)' | tail -1)"
if [ ! -d "$PRIVATE_ROOT" ]; then
  echo "$PRIVATE_ROOT does not exist yet: run deploy/release.sh first." >&2
  exit 1
fi
free_gb() { df -BG --output=avail "$1" | tail -1 | tr -dc '0-9'; }
FREE_GB=$(free_gb "$PRIVATE_ROOT")
FILES=1
if [ "$FREE_GB" -lt "$NEED_GB" ]; then
  FILES=0
  echo "Only ${FREE_GB} GB free where the files go ($PRIVATE_ROOT); the files need ${NEED_GB} GB." >&2
  echo "The records will be imported now; the photographs and forms will not." >&2
fi
if [ "$(free_gb "$(dirname "$WORK")")" -lt 1 ]; then
  echo "Less than 1 GB free in $(dirname "$WORK"): make room and run it again." >&2
  exit 1
fi

read -rsp "GitHub token that can read $REPO: " TOKEN; echo
[ -n "$TOKEN" ] || { echo "No token given." >&2; exit 1; }
# The token goes to curl through a file only root can read, not its arguments.
AUTH="$(mktemp)"
chmod 600 "$AUTH"
printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" > "$AUTH"
unset TOKEN

install -d -o gssl -g gssl -m 700 "$WORK"
cleanup() { rm -f "$AUTH"; rm -rf "$WORK"; }
trap cleanup EXIT

fetch() {   # fetch PATH-IN-BACKUP DESTINATION
  local path="$BACKUP/$1"
  curl --config "$AUTH" -fsSL --retry 4 --retry-delay 5 \
    -H "Accept: application/vnd.github.raw" -H "X-GitHub-Api-Version: 2022-11-28" \
    -o "$2" "$API/${path// /%20}"
}

echo "== The old database"
fetch "5-django-backend/db.sqlite3" "$WORK/db.sqlite3"
fetch "SHA256SUMS.txt" "$WORK/SHA256SUMS.txt"
chown gssl:gssl "$WORK/db.sqlite3"
manage import_old_database "$WORK/db.sqlite3" --dry-run
manage import_old_database "$WORK/db.sqlite3"

if [ "$FILES" -eq 0 ]; then
  echo
  echo "The records are in. The photographs and signed forms were skipped: they need"
  echo "${NEED_GB} GB free in $PRIVATE_ROOT and there are ${FREE_GB} GB. Resize the droplet's"
  echo "disk (or mount a larger volume there), then run this again for the files."
  exit 0
fi

for kind in "${KINDS[@]}"; do
  echo
  echo "== Files: $kind"
  folder="$WORK/media-$kind"
  install -d -o gssl -g gssl -m 700 "$folder"
  { grep " 4-backend-media-files/media-$kind-[0-9]*\.zip$" "$WORK/SHA256SUMS.txt" || true; } \
    | sed "s# 4-backend-media-files/# #" > "$folder/SUMS"
  count=$(wc -l < "$folder/SUMS")
  if [ "$count" -eq 0 ]; then
    echo "  The backup lists no zips of this kind; skipped."
    rm -rf "$folder"
    continue
  fi
  n=0
  while read -r _sum name; do
    n=$((n + 1))
    printf '  %s (%d of %d)\n' "$name" "$n" "$count"
    fetch "4-backend-media-files/$name" "$folder/$name"
  done < "$folder/SUMS"
  (cd "$folder" && sha256sum --quiet -c SUMS)
  rm "$folder/SUMS"
  chown -R gssl:gssl "$folder"
  manage import_old_database "$WORK/db.sqlite3" --media "$folder"
  rm -rf "$folder"
done

echo
echo "Done. Everything downloaded has been deleted; the records and files are in the site."
