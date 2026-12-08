"""Take the password hash out of every copy of a staff account kept so far."""

import json

from django.conf import settings
from django.db import migrations


def forwards(apps, schema_editor):
    Revision = apps.get_model("console", "Revision")
    for revision in Revision.objects.filter(model_label=settings.AUTH_USER_MODEL.lower()):
        try:
            rows = json.loads(revision.data)
        except (TypeError, ValueError):
            continue
        if any("password" in row.get("fields", {}) for row in rows):
            for row in rows:
                row.get("fields", {}).pop("password", None)
            revision.data = json.dumps(rows)
            revision.save(update_fields=["data"])


class Migration(migrations.Migration):

    dependencies = [("console", "0010_sent_draft")]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
