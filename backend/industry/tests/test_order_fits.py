"""The "Fitting included" box on an order line (#3557): the hull stays the item."""

import json
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter, EveLocation
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase as AppTestCase
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncPilotFeaturesCommand,
)
from groups.models import PilotFeature
from industry.helpers import order_pricing
from industry.helpers.order_fits import (
    check_fitting,
    line_fitting,
    order_line_label,
)
from industry.helpers.order_pricing import LinePricing
from industry.models import (
    IndustryOrder,
    IndustryOrderItem,
    IndustryProduct,
    Strategy,
)
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

HULL_ID = 998001
GUN_ID = 998002
AMMO_ID = 998003
DRONE_ID = 998004
NAMED_ID = 998005
OTHER_HULL_ID = 998006

FIT_EFT = """[Fit Test Hull, Brawler Prime]
Fit Test Named Plate
Fit Test Gun, Fit Test Ammo
Fit Test Gun, Fit Test Ammo

Fit Test Drone x3

Fit Test Ammo x100
"""

# m3 per unit: gun 5, named plate 10, ammo 0.01, drone 5 (packaged).
FIT_M3 = 2 * 5 + 10 + 102 * 0.01 + 3 * 5


def _acknowledge_orders_onboarding(user):
    program, _ = OnboardingProgram.objects.get_or_create(
        program_type=OnboardingProgramType.ORDERS,
        defaults={"version": uuid.uuid4()},
    )
    UserOnboardingAcknowledgment.objects.update_or_create(
        user=user,
        program=program,
        defaults={"acknowledged_version": program.version},
    )


def _make_types():
    def group(gid, cat_id, name):
        cat, _ = EveCategory.objects.get_or_create(
            id=cat_id, defaults={"name": f"Cat {cat_id}", "published": True}
        )
        grp, _ = EveGroup.objects.get_or_create(
            id=gid,
            defaults={"name": name, "published": True, "eve_category": cat},
        )
        return grp

    ships = group(998101, 6, "Fit Test Ships")
    modules = group(998102, 7, "Fit Test Modules")
    charges = group(998103, 8, "Fit Test Charges")
    drones = group(998104, 18, "Fit Test Drones")
    for type_id, name, grp, packaged, volume in (
        (HULL_ID, "Fit Test Hull", ships, 2500, 216000),
        (OTHER_HULL_ID, "Other Test Hull", ships, 2500, 216000),
        (GUN_ID, "Fit Test Gun", modules, None, 5),
        (AMMO_ID, "Fit Test Ammo", charges, None, 0.01),
        (DRONE_ID, "Fit Test Drone", drones, 5, 25),
        (NAMED_ID, "Fit Test Named Plate", modules, None, 10),
    ):
        EveType.objects.get_or_create(
            id=type_id,
            defaults={
                "name": name,
                "published": True,
                "eve_group": grp,
                "packaged_volume": packaged,
                "volume": volume,
            },
        )


class CheckFittingTests(AppTestCase):
    def setUp(self):
        super().setUp()
        _make_types()

    def test_the_whole_fitting_counts_and_loaded_charges_are_cargo(self):
        fitting = check_fitting(FIT_EFT, HULL_ID)
        self.assertTrue(fitting.ok, fitting.error)
        self.assertEqual(fitting.fit_name, "Brawler Prime")
        rows = {(r.group, r.type_id): r.quantity for r in fitting.contents}
        self.assertEqual(
            rows,
            {
                ("module", GUN_ID): 2,
                ("module", NAMED_ID): 1,
                ("drone", DRONE_ID): 3,
                # 100 in the cargo hold plus one loaded in each gun.
                ("cargo", AMMO_ID): 102,
            },
        )

    def test_volume_is_the_fitting_without_the_hull(self):
        fitting = check_fitting(FIT_EFT, HULL_ID)
        self.assertAlmostEqual(fitting.volume_m3, FIT_M3, places=2)

    def test_unknown_items_are_named(self):
        fitting = check_fitting(
            FIT_EFT + "Missing Widget x2\nOther Missing Thing\n", HULL_ID
        )
        self.assertFalse(fitting.ok)
        self.assertIn("Missing Widget", fitting.error)
        self.assertIn("Other Missing Thing", fitting.error)

    def test_the_fit_must_be_for_the_lines_hull(self):
        fitting = check_fitting(FIT_EFT, OTHER_HULL_ID)
        self.assertFalse(fitting.ok)
        self.assertIn("Fit Test Hull", fitting.error)


class FittingOrderBase(AppTestCase):
    """An orders-onboarded user with a character and a staging location."""

    def setUp(self):
        super().setUp()
        _make_types()
        cache.clear()
        self.client = Client()
        self.character = EveCharacter.objects.create(
            character_id=998901, character_name="Fit Char", user=self.user
        )
        set_primary_character(self.user, self.character)
        self.location = EveLocation.objects.create(
            location_id=1998001,
            location_name="Fit Station",
            solar_system_id=300002,
            solar_system_name="Fit System",
            short_name="FIT",
            staging_active=True,
        )
        _acknowledge_orders_onboarding(self.user)
        self.make_superuser()

    def _body(self, **line):
        item = {
            "eve_type_id": HULL_ID,
            "quantity": 5,
            "fit_eft": FIT_EFT,
        }
        item.update(line)
        return {
            "needed_by": (timezone.now() + timedelta(days=14))
            .date()
            .isoformat(),
            "character_id": self.character.character_id,
            "location_id": self.location.location_id,
            "contract_to": self.character.character_name,
            "items": [item],
        }

    def _post(self, body):
        return self.client.post(
            "/api/industry/orders",
            data=json.dumps(body),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )


class FittingOrderApiTests(FittingOrderBase):
    """Create and read orders with "Fitting included" ticked."""

    def test_create_keeps_the_hull_and_saves_the_fit(self):
        response = self._post(self._body())
        self.assertEqual(response.status_code, 201, response.content)
        item = IndustryOrderItem.objects.get(
            order_id=response.json()["order_id"]
        )
        self.assertEqual(item.eve_type_id, HULL_ID)
        self.assertEqual(item.quantity, 5)
        self.assertTrue(item.fitting_included)
        self.assertIn("Fit Test Ammo x100", item.fit_eft)

    def test_create_rejects_a_fit_with_unknown_items(self):
        response = self._post(self._body(fit_eft=FIT_EFT + "Nope Rig\n"))
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("Nope Rig", response.json()["detail"])
        self.assertFalse(IndustryOrder.objects.exists())

    def test_create_rejects_a_fit_for_another_hull(self):
        response = self._post(self._body(eve_type_id=OTHER_HULL_ID))
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("Fit Test Hull", response.json()["detail"])
        self.assertFalse(IndustryOrder.objects.exists())

    def test_the_line_is_priced_as_the_hull(self):
        hull = LinePricing(
            type_id=HULL_ID,
            quantity=5,
            build_cost_per_unit=1_000_000,
            jita_buy=None,
            jita_split=1_400_000,
            jita_sell=1_600_000,
            ship_in_per_unit=0,
            jita_delivered=1_600_000,
        )
        with patch.object(
            order_pricing, "line_pricing", return_value=hull
        ) as pricing:
            response = self._post(self._body(price_basis="jita_split"))
        self.assertEqual(response.status_code, 201, response.content)
        pricing.assert_called_once_with(HULL_ID, 5)
        item = IndustryOrderItem.objects.get(
            order_id=response.json()["order_id"]
        )
        self.assertEqual(item.target_unit_price, Decimal("1400000"))

    def test_detail_shows_the_fitting_and_its_volume(self):
        order_id = self._post(self._body()).json()["order_id"]
        detail = self.client.get(f"/api/industry/orders/{order_id}").json()
        line = detail["items"][0]
        self.assertEqual(line["eve_type_name"], "Fit Test Hull")
        fitting = line["fitting"]
        self.assertEqual(fitting["fit_name"], "Brawler Prime")
        self.assertTrue(
            fitting["eft"].startswith("[Fit Test Hull, Brawler Prime]")
        )
        self.assertAlmostEqual(fitting["volume_m3"], FIT_M3, places=2)
        contents = {
            (c["group"], c["eve_type_name"]): c["quantity"]
            for c in fitting["contents"]
        }
        self.assertEqual(contents[("cargo", "Fit Test Ammo")], 102)
        self.assertEqual(contents[("drone", "Fit Test Drone")], 3)
        self.assertEqual(contents[("module", "Fit Test Named Plate")], 1)

    def test_order_items_carry_the_fitting(self):
        # The breakdown and the claim dialog read this endpoint.
        order_id = self._post(self._body()).json()["order_id"]
        response = self.client.get(
            f"/api/industry/orders/{order_id}/orderitems"
        )
        self.assertEqual(response.status_code, 200, response.content)
        line = response.json()[0]
        self.assertEqual(line["eve_type_name"], "Fit Test Hull")
        self.assertEqual(line["fitting"]["fit_name"], "Brawler Prime")
        self.assertAlmostEqual(line["fitting"]["volume_m3"], FIT_M3, places=2)

    def test_list_marks_the_line(self):
        order_id = self._post(self._body()).json()["order_id"]
        listing = self.client.get("/api/industry/orders").json()
        row = next(o for o in listing if o["id"] == order_id)
        self.assertTrue(row["items"][0]["fitting_included"])
        self.assertEqual(row["items"][0]["eve_type_name"], "Fit Test Hull")

    def test_ordinary_lines_have_no_fitting(self):
        response = self._post(self._body(fit_eft=None))
        self.assertEqual(response.status_code, 201, response.content)
        order_id = response.json()["order_id"]
        line = self.client.get(f"/api/industry/orders/{order_id}").json()[
            "items"
        ][0]
        self.assertIsNone(line["fitting"])
        item = IndustryOrderItem.objects.get(order_id=order_id)
        self.assertIsNone(line_fitting(item))
        self.assertEqual(order_line_label(item), "Fit Test Hull")

    def test_line_label_says_the_fitting_is_included(self):
        order_id = self._post(self._body()).json()["order_id"]
        item = IndustryOrderItem.objects.get(order_id=order_id)
        self.assertEqual(
            order_line_label(item), "Fit Test Hull (fitting included)"
        )

    def test_a_renamed_item_leaves_the_rest_of_the_fitting(self):
        order_id = self._post(self._body()).json()["order_id"]
        EveType.objects.filter(id=NAMED_ID).update(name="Renamed Plate")
        item = IndustryOrderItem.objects.get(order_id=order_id)
        with self.assertLogs("industry.helpers.order_fits", "WARNING"):
            fitting = line_fitting(item)
        names = {row.name for row in fitting.contents}
        self.assertNotIn("Fit Test Named Plate", names)
        self.assertIn("Fit Test Gun", names)


class FittingProducedOnlyTests(FittingOrderBase):
    """Produced-only members: the hull is checked, never what is fitted."""

    def setUp(self):
        super().setUp()
        self.user.is_superuser = False
        self.user.save()
        SyncPilotFeaturesCommand().handle()
        clear_feature_cache()
        tribe = Tribe.objects.create(name="Supply", slug="supply-fit-test")
        group = TribeGroup.objects.create(
            tribe=tribe, name="Market", code="supply.market"
        )
        feature = PilotFeature.objects.get(
            code="industry.order.submit.produced"
        )
        feature.tribe_groups.set([group])
        TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        clear_feature_cache()
        product = IndustryProduct.objects.create(
            eve_type_id=HULL_ID, strategy=Strategy.IMPORTED
        )
        IndustryProduct.objects.filter(pk=product.pk).update(
            strategy=Strategy.PRODUCED
        )

    def test_named_modules_on_a_produced_hull_are_allowed(self):
        response = self._post(self._body())
        self.assertEqual(response.status_code, 201, response.content)

    def test_a_hull_that_is_not_produced_is_still_refused(self):
        body = self._body(eve_type_id=OTHER_HULL_ID, fit_eft=None)
        response = self._post(body)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(IndustryOrder.objects.exists())
