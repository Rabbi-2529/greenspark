"""
The three roles Green Spark asked for, ready to give to an account.

An administrator can change any of them, or delete them, and make more:
these are a starting point, not a fixed list.
"""

from django.db import migrations

PRESETS = (
    {
        "name": "Office admin",
        "description": "Runs the office: full access, like the super admin -- office "
                       "work, the website, staff accounts and roles.",
        "full_access": True,
        "validator_panel": False,
        "permissions": {},
    },
    {
        "name": "Field officer",
        "description": "Registers households and records surveys in the field. Can add "
                       "clients and surveys and read the ones already there, but cannot "
                       "change or delete them.",
        "full_access": False,
        "validator_panel": False,
        "permissions": {
            "clients": ["view", "create"],
            "surveys": ["view", "create"],
        },
    },
    {
        "name": "Validator",
        "description": "For carbon-credit validators and verifiers such as Gold Standard "
                       "and Verra: reads the programme's clients, surveys, signed forms, "
                       "sales, stock and regions, and can export them. Changes nothing.",
        "full_access": False,
        "validator_panel": True,
        "permissions": {
            slug: ["view"] for slug in (
                "clients", "surveys", "sales", "products",
                "regions", "divisions", "region-districts", "upazilas",
            )
        },
    },
)


def add(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Role = apps.get_model("console", "Role")
    for preset in PRESETS:
        if Role.objects.filter(name=preset["name"]).exists():
            continue
        group, _ = Group.objects.get_or_create(name=preset["name"])
        Role.objects.create(group=group, **preset)


def remove(apps, schema_editor):
    Role = apps.get_model("console", "Role")
    Role.objects.filter(name__in=[preset["name"] for preset in PRESETS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("console", "0005_console_roles"),
    ]

    operations = [migrations.RunPython(add, remove)]
