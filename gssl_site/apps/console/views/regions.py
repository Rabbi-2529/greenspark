"""
Regions: every place the programme works, on one page.

The panel Green Spark had before kept divisions, districts, upazilas and
regions as four lists with four "create" entries, and the menu here copied
it. They are one thing -- where a household is -- so they are one page: each
division, the districts in it, the upazilas in those, and the regions filed
under each, with a way to change or remove any of them. A region is added
from one form that can add the division, district and upazila it sits in at
the same time.
"""

from __future__ import annotations

from django.db.models import Count
from django.views.generic import TemplateView

from apps.operations.models import District, Division, Region, Union, Upazila, Village

from ..registry import registry
from .crud import ModuleMixin


def links(module, user, obj) -> dict:
    """The edit and delete links for one place, for whoever may use them."""
    return {
        "edit": module.edit_url(obj.pk) if module.may_edit(user) else "",
        "delete": module.delete_url(obj.pk) if module.may_delete(user) else "",
    }


class RegionsView(ModuleMixin, TemplateView):
    template_name = "console/regions.html"
    action = "view"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        search = self.request.GET.get("q", "").strip()[:120]
        term = search.lower()

        modules = {
            "division": registry.get("divisions"),
            "district": registry.get("region-districts"),
            "upazila": registry.get("upazilas"),
            "union": registry.get("unions"),
            "village": registry.get("villages"),
            "region": registry.get("regions"),
        }

        divisions = list(Division.objects.order_by("name"))
        districts = list(District.objects.order_by("name"))
        upazilas = list(Upazila.objects.order_by("name"))
        unions: dict[int, list] = {}
        for union in Union.objects.order_by("name"):
            unions.setdefault(union.upazila_id, []).append(union)
        villages: dict[int, list] = {}
        for village in Village.objects.order_by("name"):
            villages.setdefault(village.union_id, []).append(village)
        regions = list(
            Region.objects.annotate(households=Count("clients")).order_by("name")
        )

        def matches(*names) -> bool:
            return not term or any(term in (name or "").lower() for name in names)

        # Each region goes under the most particular place it names.
        by_upazila: dict[int, list] = {}
        by_district: dict[int, list] = {}
        by_division: dict[int, list] = {}
        unplaced = []
        names = {
            "upazila": {u.pk: u for u in upazilas},
            "district": {d.pk: d for d in districts},
            "division": {d.pk: d for d in divisions},
        }
        for region in regions:
            upazila = names["upazila"].get(region.upazila_id)
            district = names["district"].get(region.district_id) or (
                names["district"].get(upazila.district_id) if upazila else None
            )
            division = names["division"].get(region.division_id) or (
                names["division"].get(district.division_id) if district else None
            )
            if not matches(region.name, getattr(upazila, "name", ""),
                           getattr(district, "name", ""), getattr(division, "name", "")):
                continue
            item = {"region": region, **links(modules["region"], user, region)}
            if upazila:
                by_upazila.setdefault(upazila.pk, []).append(item)
            elif district:
                by_district.setdefault(district.pk, []).append(item)
            elif division:
                by_division.setdefault(division.pk, []).append(item)
            else:
                unplaced.append(item)

        tree = []
        for division in divisions:
            division_hit = matches(division.name)
            district_items = []
            for district in (d for d in districts if d.division_id == division.pk):
                district_hit = division_hit or matches(district.name)
                upazila_items = []
                for upazila in (u for u in upazilas if u.district_id == district.pk):
                    found = by_upazila.get(upazila.pk, [])
                    upazila_hit = district_hit or matches(upazila.name)
                    union_items = []
                    for union in unions.get(upazila.pk, []):
                        union_hit = upazila_hit or matches(union.name)
                        village_items = [
                            {"village": village, **links(modules["village"], user, village)}
                            for village in villages.get(union.pk, [])
                            if union_hit or matches(village.name)
                        ]
                        if union_hit or village_items:
                            union_items.append({
                                "union": union, "villages": village_items,
                                **links(modules["union"], user, union),
                            })
                    if upazila_hit or found or union_items:
                        upazila_items.append({
                            "upazila": upazila, "regions": found, "unions": union_items,
                            **links(modules["upazila"], user, upazila),
                        })
                direct = by_district.get(district.pk, [])
                if district_hit or upazila_items or direct:
                    district_items.append({
                        "district": district, "upazilas": upazila_items, "regions": direct,
                        **links(modules["district"], user, district),
                    })
            direct = by_division.get(division.pk, [])
            if division_hit or district_items or direct:
                region_count = sum(
                    len(u["regions"]) for d in district_items for u in d["upazilas"]
                ) + sum(len(d["regions"]) for d in district_items) + len(direct)
                tree.append({
                    "division": division, "districts": district_items, "regions": direct,
                    "region_count": region_count,
                    **links(modules["division"], user, division),
                })

        add = {
            key: module.create_url() if module.may_create(user) else ""
            for key, module in modules.items()
        }
        context.update({
            "tree": tree,
            "unplaced": unplaced,
            "search": search,
            "is_filtered": bool(search),
            "totals": {
                "divisions": len(divisions), "districts": len(districts),
                "upazilas": len(upazilas),
                "unions": sum(len(items) for items in unions.values()),
                "villages": sum(len(items) for items in villages.values()),
                "regions": len(regions),
                "households": sum(r.households for r in regions),
            },
            "add": add,
        })
        return context

    def breadcrumbs(self):
        return [(self.module.label_plural, "")]
