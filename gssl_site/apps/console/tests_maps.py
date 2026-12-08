"""
The maps: a map under the latitude and longitude on the client, survey and
sale forms, a map view of each of the three, and the three together on the
dashboard. Leaflet draws them in the browser; these check what the server
hands it.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from apps.operations.models import Client as Household
from apps.operations.models import Sale, Survey

from . import roles
from .maps import usable
from .registry import registry
from .tests import make_user
from .tests_office import holder_of

TILES = "https://tile.openstreetmap.org"


def points_in(body: str, block: str) -> list:
    found = re.search(rf'<script id="{block}" type="application/json">(.*?)</script>', body, re.S)
    return json.loads(found.group(1))


class MapViewTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user("map-admin", rank=roles.ADMINISTRATOR))
        self.pinned = Household.objects.create(
            name="Pinned household", home_location_latitude=Decimal("23.847913"),
            home_location_longitude=Decimal("89.977266"),
        )
        # Places no pin can go: off the map, and 0, 0 as the old data has.
        Household.objects.create(
            name="Far away", home_location_latitude=Decimal("23.8"),
            home_location_longitude=Decimal("181.5"),
        )
        Household.objects.create(
            name="Nowhere", home_location_latitude=Decimal("0"), home_location_longitude=Decimal("0"),
        )
        Household.objects.create(name="Not located")

    def test_each_client_with_a_place_is_a_pin(self):
        response = self.client.get(reverse("console:map", args=["clients"]))
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn("Client map view", body)
        self.assertIn("1 of 4 clients have a location", body)
        self.assertIn("leaflet.js", body)
        [layer] = points_in(body, "cns-map-points")
        self.assertEqual(layer["kind"], "clients")
        [point] = layer["points"]
        self.assertEqual(point[:3], [23.847913, 89.977266, "Pinned household"])
        self.assertEqual(point[5], registry.get("clients").view_url(self.pinned.pk))

    def test_surveys_and_sales_have_one_too(self):
        Survey.objects.create(name="Mapped survey", latitude=Decimal("23.8"), longitude=Decimal("90.1"))
        # The old data has one survey longitude of 8999476: 89.99476, point lost.
        Survey.objects.create(name="Lost point", latitude=Decimal("23.8"), longitude=Decimal("8999476"))
        Sale.objects.create(
            client=self.pinned, location_latitude=Decimal("23.81"), location_longitude=Decimal("89.95"),
        )
        for slug, title in (("surveys", "Mapped survey"), ("sales", "Pinned household")):
            body = self.client.get(reverse("console:map", args=[slug])).content.decode()
            [layer] = points_in(body, "cns-map-points")
            self.assertEqual([point[2] for point in layer["points"]], [title])

    def test_a_list_without_places_has_no_map(self):
        self.assertEqual(self.client.get(reverse("console:map", args=["products"])).status_code, 404)

    def test_the_map_is_in_the_menu_under_its_list(self):
        body = self.client.get(registry.get("clients").url()).content.decode()
        self.assertIn(reverse("console:map", args=["clients"]), body)
        self.assertIn("Sales map view", body)

    def test_someone_who_may_not_read_sales_gets_no_sales_map(self):
        self.client.force_login(holder_of("Field officer", "map-officer"))
        self.assertEqual(self.client.get(reverse("console:map", args=["sales"])).status_code, 403)
        self.assertEqual(self.client.get(reverse("console:map", args=["clients"])).status_code, 200)

    def test_the_dashboard_shows_the_three_together(self):
        body = self.client.get(reverse("console:dashboard")).content.decode()
        layers = points_in(body, "cns-dash-map")
        self.assertEqual([layer["kind"] for layer in layers], ["clients", "surveys", "sales"])
        self.assertIn("leaflet.js", body)


class FormMapTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user("form-map-admin", rank=roles.ADMINISTRATOR))

    def test_the_latitude_and_longitude_are_marked_for_a_map(self):
        for slug in ("clients", "surveys", "sales"):
            body = self.client.get(registry.get(slug).create_url()).content.decode()
            self.assertIn('data-cns-map="lat"', body, slug)
            self.assertIn('data-cns-map="lng"', body, slug)
            self.assertIn(f'data-cns-map-kind="{slug}"', body, slug)
            self.assertIn("console/js/maps.js", body, slug)

    def test_a_form_without_them_loads_no_map(self):
        body = self.client.get(registry.get("products").create_url()).content.decode()
        self.assertNotIn("leaflet", body)

    def test_only_the_console_may_fetch_the_map_tiles(self):
        self.assertIn(TILES, settings.CONTENT_SECURITY_POLICY_CONSOLE)
        self.assertNotIn(TILES, settings.CONTENT_SECURITY_POLICY)


class UsableTests(TestCase):
    def test_what_goes_on_the_map(self):
        self.assertTrue(usable(Decimal("23.8"), Decimal("90.4")))
        self.assertFalse(usable(None, Decimal("90.4")))
        self.assertFalse(usable(Decimal("0"), Decimal("0")))
        self.assertFalse(usable(Decimal("23.8"), Decimal("8999476")))
        self.assertFalse(usable(Decimal("91"), Decimal("90")))
