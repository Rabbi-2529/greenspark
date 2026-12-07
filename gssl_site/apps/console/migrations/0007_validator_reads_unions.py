"""
The Validator role reads every list of places; unions are a new one.

Only the role as it was made is changed: if an administrator has since taken
the places away from it, it is left alone.
"""

from django.db import migrations


def give(apps, schema_editor):
    Role = apps.get_model("console", "Role")
    role = Role.objects.filter(name="Validator").first()
    if role is None or "upazilas" not in (role.permissions or {}):
        return
    permissions = dict(role.permissions)
    permissions.setdefault("unions", ["view"])
    role.permissions = permissions
    role.save(update_fields=["permissions"])


def take(apps, schema_editor):
    Role = apps.get_model("console", "Role")
    role = Role.objects.filter(name="Validator").first()
    if role is not None and "unions" in (role.permissions or {}):
        permissions = dict(role.permissions)
        permissions.pop("unions")
        role.permissions = permissions
        role.save(update_fields=["permissions"])


class Migration(migrations.Migration):
    dependencies = [
        ("console", "0006_preset_roles"),
        ("operations", "0004_unions"),
    ]

    operations = [migrations.RunPython(give, take)]
