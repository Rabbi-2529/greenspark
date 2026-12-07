"""
The old panel's other two kinds of account, ready to give: Manager and
Supervisor, allowed what its menu allowed them.

* **Manager**: everything but staff accounts and roles -- the office work
  and the website. (The old panel let a manager see every screen but the
  admin and manager lists.)
* **Supervisor**: clients, surveys and sales, their maps, and the places,
  to add, change and delete; no products and no website. (The old field
  supervisor's menu.)

Accounts and roles stay with full access, as for every role: whoever can
change accounts can make themselves anything.
"""

from django.db import migrations

SUPERVISOR_SCREENS = (
    "clients", "surveys", "sales",
    "regions", "divisions", "region-districts", "upazilas", "unions", "villages",
)


def presets():
    from apps.console.forms import NOT_IN_ROLES
    from apps.console.registry import registry

    everything = {
        module.slug: list(module.actions())
        for module in registry.all() if module.slug not in NOT_IN_ROLES
    }
    return (
        {
            "name": "Manager",
            "description": "Runs the programme and the website: everything but staff "
                           "accounts and roles.",
            "permissions": everything,
        },
        {
            "name": "Supervisor",
            "description": "Looks after the field officers' work: clients, surveys, sales "
                           "and places, to add, change and delete. No products and no "
                           "website.",
            "permissions": {
                slug: everything[slug] for slug in SUPERVISOR_SCREENS if slug in everything
            },
        },
    )


def add(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Role = apps.get_model("console", "Role")
    for preset in presets():
        if Role.objects.filter(name=preset["name"]).exists():
            continue
        group, _ = Group.objects.get_or_create(name=preset["name"])
        Role.objects.create(group=group, full_access=False, validator_panel=False, **preset)


def remove(apps, schema_editor):
    Role = apps.get_model("console", "Role")
    Group = apps.get_model("auth", "Group")
    Role.objects.filter(name__in=("Manager", "Supervisor")).delete()
    Group.objects.filter(name__in=("Manager", "Supervisor"), console_role__isnull=True).delete()


def give_villages(apps, schema_editor):
    """The Validator reads every list of places; villages are a new one."""
    Role = apps.get_model("console", "Role")
    role = Role.objects.filter(name="Validator").first()
    if role is None or "unions" not in (role.permissions or {}):
        return
    permissions = dict(role.permissions)
    permissions.setdefault("villages", ["view"])
    role.permissions = permissions
    role.save(update_fields=["permissions"])


class Migration(migrations.Migration):
    dependencies = [
        ("console", "0007_validator_reads_unions"),
        ("operations", "0008_village"),
    ]

    operations = [
        migrations.RunPython(add, remove),
        migrations.RunPython(give_villages, migrations.RunPython.noop),
    ]
