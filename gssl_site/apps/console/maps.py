"""
The maps: every client, survey and sale with a location, as a pin.

The old panel had a map view for each of the three -- "Client Map View",
"Survey Map View", "Sales Map View" -- and a pin there opened a short
summary with a link to the record. These rebuild them on OpenStreetMap,
drawn by Leaflet (static/console/vendor/leaflet-*); the tiles are the only
thing fetched from outside, and the console's CSP allows that one host.

A module takes part by naming its latitude and longitude fields in
``extra["map"]``. The points go into the page itself as a JSON block, not
fetched afterwards: a few thousand of them are a few hundred kilobytes, and
the page then works the same saved to a phone as it does on the server.
"""

from __future__ import annotations

from decimal import Decimal

from django.db.models import Prefetch
from django.urls import reverse

from apps.operations.models import ClientImage, SaleImage, SurveyImage

from .registry import registry

# The modules with a map, in the order the old panel listed them.
MAP_MODULES = ("clients", "surveys", "sales")

PHOTOS = {"clients": ClientImage, "surveys": SurveyImage, "sales": SaleImage}


def map_modules(user) -> list:
    """The modules with a map that this account may look at."""
    out = []
    for slug in MAP_MODULES:
        module = registry.get(slug)
        if module is not None and module.extra.get("map") and module.may_view(user):
            out.append(module)
    return out


def map_url(module) -> str:
    return reverse("console:map", args=[module.slug])


def usable(lat, lng) -> bool:
    """A position a pin can go at. The old data has one longitude of 8999476."""
    if lat is None or lng is None:
        return False
    lat, lng = Decimal(lat), Decimal(lng)
    return -90 <= lat <= 90 and -180 <= lng <= 180 and (lat, lng) != (0, 0)


def summary(slug: str, obj) -> tuple[str, list[str]]:
    """The pin's title, and the few lines under it."""
    if slug == "clients":
        lines = [obj.where, obj.get_type_of_green_ics_offered_display()]
        if obj.date_of_installation:
            lines.append(f"Installed {obj.date_of_installation:%d %b %Y}")
        return obj.name, lines
    if slug == "surveys":
        lines = [obj.where]
        if obj.survey_date:
            lines.append(f"Surveyed {obj.survey_date:%d %b %Y}")
        if obj.surveyor_name:
            lines.append(f"By {obj.surveyor_name}")
        return obj.name, lines
    # A sale.
    title = obj.client.name if obj.client else f"Sale {obj.form_no or obj.pk}"
    lines = [str(obj.product) if obj.product else ""]
    when = obj.installation_date or obj.sold_on
    if when:
        lines.append(f"Installed {when:%d %b %Y}")
    if obj.green_ics_serial_no:
        lines.append(f"Stove serial {obj.green_ics_serial_no}")
    return title, lines


def points(module) -> list[list]:
    """
    One entry per record with a usable location:
    [latitude, longitude, title, [lines], photo address, record address].
    """
    fields = module.extra["map"]
    lat_name, lng_name = fields["lat"], fields["lng"]
    qs = module.model._default_manager.exclude(**{f"{lat_name}__isnull": True}).exclude(
        **{f"{lng_name}__isnull": True}
    )
    if module.slug == "sales":
        qs = qs.select_related("client", "product")
    photo_model = PHOTOS[module.slug]
    qs = qs.prefetch_related(
        Prefetch("images", queryset=photo_model.objects.order_by("sort_order", "pk"))
    )
    out = []
    for obj in qs:
        lat, lng = getattr(obj, lat_name), getattr(obj, lng_name)
        if not usable(lat, lng):
            continue
        title, lines = summary(module.slug, obj)
        first = next(iter(obj.images.all()), None)
        photo = (
            reverse("console:row_photo", args=[module.slug, obj.pk, first.pk])
            if first is not None else ""
        )
        out.append([
            float(lat), float(lng), title, [line for line in lines if line],
            photo, module.view_url(obj.pk),
        ])
    return out


def layer(module) -> dict:
    """What the map script draws for one module: its pins and their colour."""
    return {
        "name": module.label_plural,
        "kind": module.slug,
        "points": points(module),
    }
