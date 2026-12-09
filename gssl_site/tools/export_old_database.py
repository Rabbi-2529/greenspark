"""
Make the old system's SQLite snapshot from its own live PostgreSQL database.

    sudo -u am /home/am/code/.venv/bin/python export_old_database.py /tmp/old.sqlite3

Then import it the usual way:

    sudo -u gssl .../manage.py import_old_database /tmp/old.sqlite3

Why this exists
---------------
``import_old_database`` reads a SQLite file -- the backup repository holds one
at ``5-django-backend/db.sqlite3``. But that file is only a snapshot of the
PostgreSQL database the old system is still running on this same server, so
when the backup is out of reach the snapshot can be taken here instead. The
result is fresher than the backup, not staler.

It reads the thirteen tables the importer actually asks for and nothing else:
no passwords are copied beyond the hashes Django already stores, and the
photographs are untouched -- those stay where they are and the importer links
to them.

It is read-only on the old database: every statement is a SELECT.

Credentials
-----------
None are typed and none are passed in. The script loads the old project's own
Django settings, so the database details come from the file that application
already reads. Run it as the user that owns the old code.
"""

from __future__ import annotations

import os
import sqlite3
import sys
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from uuid import UUID

OLD_CODE = Path(os.environ.get("OLD_CODE", "/home/am/code"))

# Exactly what apps/operations/management/commands/import_old_database.py
# reads. Anything not on this list is left behind on purpose.
TABLES = [
    "accounts_user",
    "api_division",
    "api_district",
    "api_upazila",
    "api_union",
    "api_village",
    "api_region",
    "api_client",
    "api_product",
    "api_productimage",
    "api_saleinstallation",
    "api_inventorytransaction",
    "survey_surveydata",
]


def settings_module() -> str:
    """The old project's settings package, found rather than guessed."""
    for candidate in sorted(OLD_CODE.glob("*/settings.py")):
        if "DATABASES" in candidate.read_text(encoding="utf-8", errors="replace"):
            return f"{candidate.parent.name}.settings"
    sys.exit(f"No settings.py with a DATABASES block under {OLD_CODE}")


def plain(value):
    """
    SQLite stores a handful of types; PostgreSQL hands back more than that.

    Dates and decimals become the strings the importer already expects from a
    SQLite file, and anything else unusual (arrays, JSON, intervals) becomes
    its text form rather than stopping the export.
    """
    if value is None or isinstance(value, (int, float, str, bytes)):
        return value
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, (Decimal, UUID)):
        return str(value)
    if isinstance(value, (list, dict, tuple, set)):
        import json

        return json.dumps(list(value) if isinstance(value, (tuple, set)) else value, default=str)
    return str(value)


def main() -> int:
    if len(sys.argv) != 2:
        sys.exit("usage: export_old_database.py <output.sqlite3>")
    out = Path(sys.argv[1])
    if out.exists():
        sys.exit(f"{out} exists already. Move it aside; this never overwrites.")

    sys.path.insert(0, str(OLD_CODE))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", settings_module())
    try:
        import django
    except ImportError:
        sys.exit("Run this with the old project's own python, which has Django "
                 "and psycopg installed.")
    django.setup()
    from django.db import connection

    new = sqlite3.connect(out)
    total = 0
    with connection.cursor() as cur:
        for table in TABLES:
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = %s ORDER BY ordinal_position",
                [table],
            )
            columns = [row[0] for row in cur.fetchall()]
            if not columns:
                print(f"  {table}: not in this database, skipped")
                continue

            quoted = ", ".join(f'"{c}"' for c in columns)
            new.execute(f'CREATE TABLE "{table}" ({quoted})')

            cur.execute(f'SELECT {quoted} FROM "{table}"')
            rows = [tuple(plain(v) for v in row) for row in cur.fetchall()]
            if rows:
                marks = ", ".join("?" * len(columns))
                new.executemany(f'INSERT INTO "{table}" VALUES ({marks})', rows)
            total += len(rows)
            print(f"  {table}: {len(rows)} rows")

    new.commit()
    new.close()
    size = out.stat().st_size / 1024 / 1024
    print(f"\n{out}: {total} rows, {size:.1f} MB")
    print("Now: manage.py import_old_database --dry-run first, then without it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
