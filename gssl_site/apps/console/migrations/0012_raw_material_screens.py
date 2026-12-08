"""
The raw materials and their deliveries are new screens. Whoever a preset
role lets work with products gets them too: the Manager everything it has on
products, the Validator reading, as it reads the stoves' stock.

A role that has since lost the products screen is left alone.
"""

from django.db import migrations

SCREENS = ("raw-materials", "raw-material-deliveries")


def give(apps, schema_editor):
    Role = apps.get_model("console", "Role")
    for role in Role.objects.filter(name__in=("Manager", "Validator")):
        permissions = dict(role.permissions or {})
        on_products = permissions.get("products")
        if not on_products:
            continue
        for slug in SCREENS:
            permissions.setdefault(slug, list(on_products))
        role.permissions = permissions
        role.save(update_fields=["permissions"])


def take(apps, schema_editor):
    Role = apps.get_model("console", "Role")
    for role in Role.objects.filter(name__in=("Manager", "Validator")):
        permissions = {k: v for k, v in (role.permissions or {}).items() if k not in SCREENS}
        if permissions != (role.permissions or {}):
            role.permissions = permissions
            role.save(update_fields=["permissions"])


class Migration(migrations.Migration):
    dependencies = [
        ("console", "0011_revisions_without_passwords"),
        ("operations", "0009_raw_materials"),
    ]

    operations = [migrations.RunPython(give, take)]
