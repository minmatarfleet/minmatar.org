"""What an order needs (minerals, PI, LP) and the LP pilots offer (#3817)."""

import json
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveGroup,
    EveIndustryActivity,
    EveIndustryActivityDuration,
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveMarketPrice,
    EveType,
)

from app.test import TestCase
from app.testing import make_community_member
from buyback.models import (
    BuybackAcceptedItem,
    BuybackHangarSnapshot,
)
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from industry.models import (
    IndustryLpStoreOffer,
    IndustryOrderItem,
    IndustryOrderLpOffer,
)
from industry.test_utils import create_industry_order
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)

AMARR_MILITIA = 1000179
TRITANIUM, NANITES, SALVAGE = 34, 2463, 25605


def _type(type_id, name, group):
    group_id, group_name, category_id = group
    category, _ = EveCategory.objects.get_or_create(
        id=category_id, defaults={"name": group_name, "published": True}
    )
    eve_group, _ = EveGroup.objects.get_or_create(
        id=group_id,
        defaults={
            "name": group_name,
            "published": True,
            "eve_category": category,
        },
    )
    return EveType.objects.update_or_create(
        id=type_id,
        defaults={"name": name, "published": True, "eve_group": eve_group},
    )[0]


class OrderNeedsCase(TestCase):
    """A navy battleship: 1,000 Tritanium, 3 Nanites and 2 salvage each."""

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        EveIndustryActivity.objects.get_or_create(
            id=1,
            defaults={"name": "Manufacturing", "description": ""},
        )
        self.navy = _type(
            930001, "Apocalypse Navy Issue", (27, "Battleship", 6)
        )
        blueprint = _type(930002, "Navy Blueprint", (105, "Blueprint", 9))
        self.materials = (
            (_type(TRITANIUM, "Tritanium", (18, "Mineral", 4)), 1000),
            (_type(NANITES, "Nanites", (1034, "Refined Commodities", 43)), 3),
            (_type(SALVAGE, "Armor Plates", (754, "Salvaged", 4)), 2),
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=blueprint,
            activity_id=1,
            product_eve_type=self.navy,
            quantity=1,
        )
        EveIndustryActivityDuration.objects.create(
            eve_type=blueprint, activity_id=1, time=18000
        )
        for material, quantity in self.materials:
            EveIndustryActivityMaterial.objects.create(
                eve_type=blueprint,
                activity_id=1,
                material_eve_type=material,
                quantity=quantity,
            )
            EveMarketPrice.objects.create(
                eve_type=material, adjusted_price=5, average_price=5
            )
        IndustryLpStoreOffer.objects.create(
            corporation_id=AMARR_MILITIA,
            offer_id=930100,
            type_id=blueprint.id,
            lp_cost=100_000,
            isk_cost=1_000_000,
            quantity=1,
        )
        self.pilot = EveCharacter.objects.create(
            character_id=930200, character_name="Rurik", user=self.user
        )
        set_primary_character(self.user, self.pilot)
        self.order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.pilot,
        )
        IndustryOrderItem.objects.create(
            order=self.order, eve_type=self.navy, quantity=40
        )

    def path(self, tail):
        return f"/api/industry/orders/{self.order.pk}/{tail}"


class OrderSupplyTestCase(OrderNeedsCase):
    def supply(self):
        response = self.client.get(self.path("supply"))
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_splits_minerals_from_pi_and_leaves_the_rest_out(self):
        body = self.supply()
        self.assertEqual(
            [row["eve_type_name"] for row in body["minerals"]], ["Tritanium"]
        )
        self.assertEqual(
            [row["eve_type_name"] for row in body["pi"]], ["Nanites"]
        )
        self.assertEqual(body["missing"], [])
        # The structure's rigs save a little, so at most the blueprint's.
        self.assertLessEqual(body["minerals"][0]["needed"], 40_000)
        self.assertGreater(body["minerals"][0]["needed"], 30_000)

    def test_two_ships_add_up(self):
        IndustryOrderItem.objects.create(
            order=self.order,
            eve_type=_type(930010, "Typhoon", (27, "Battleship", 6)),
            quantity=5,
        )
        with patch(
            "industry.helpers.order_supply._plan_materials",
            side_effect=lambda type_id, quantity: {NANITES: 3 * quantity},
        ):
            self.assertEqual(self.supply()["pi"][0]["needed"], 3 * 45)

    def test_in_buyback_counts_ore_as_its_minerals(self):
        ore = _type(62516, "Compressed Veldspar", (18_000, "Veldspar", 25))
        BuybackAcceptedItem.objects.update_or_create(
            eve_type=ore, defaults={"category": "ore"}
        )
        BuybackHangarSnapshot.objects.create(
            taken_at=timezone.now(),
            quantities={
                str(ore.id): 1_000,
                str(TRITANIUM): 50,
                str(NANITES): 7,
            },
        )
        body = self.supply()
        # 10 portions of 400 Tritanium at 84%, and the 50 already refined.
        self.assertEqual(body["minerals"][0]["in_buyback"], 3_360 + 50)
        self.assertEqual(body["pi"][0]["in_buyback"], 7)

    def test_the_page_never_calls_esi_for_an_ore(self):
        ore = _type(62516, "Compressed Veldspar", (18_000, "Veldspar", 25))
        BuybackAcceptedItem.objects.update_or_create(
            eve_type=ore, defaults={"category": "ore"}
        )
        BuybackHangarSnapshot.objects.create(
            taken_at=timezone.now(), quantities={str(ore.id): 1_000}
        )
        with patch.object(EveType.objects, "get_or_create_esi") as esi:
            self.supply()
        esi.assert_not_called()

    def test_a_ship_with_no_recipe_is_named_not_hidden(self):
        odd = _type(930009, "Odd Hull", (27, "Battleship", 6))
        IndustryOrderItem.objects.create(
            order=self.order, eve_type=odd, quantity=1
        )
        body = self.supply()
        self.assertEqual(body["missing"], ["Odd Hull"])
        self.assertEqual(len(body["minerals"]), 1)

    def test_the_plan_is_worked_out_once(self):
        with patch(
            "industry.helpers.order_supply._plan_materials",
            return_value={TRITANIUM: 9},
        ) as plan:
            self.supply()
            self.supply()
        self.assertEqual(plan.call_count, 1)

    def test_unknown_order(self):
        for tail in ("supply", "lp-needs"):
            response = self.client.get(f"/api/industry/orders/0/{tail}")
            self.assertEqual(response.status_code, 404)


class OrderLpOfferTestCase(OrderNeedsCase):
    def setUp(self):
        super().setUp()
        make_community_member(self.user)
        program, _ = OnboardingProgram.objects.get_or_create(
            program_type=OnboardingProgramType.ORDERS,
            defaults={"version": uuid.uuid4()},
        )
        UserOnboardingAcknowledgment.objects.create(
            user=self.user,
            program=program,
            acknowledged_version=program.version,
        )

    def needs(self):
        response = self.client.get(self.path("lp-needs"))
        self.assertEqual(response.status_code, 200)
        return response.json()

    def offer(self, quantity, **fields):
        return self.client.post(
            self.path("lp-offers"),
            data=json.dumps(
                {
                    "character_id": self.pilot.character_id,
                    "corporation_id": AMARR_MILITIA,
                    "quantity": quantity,
                    **fields,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_the_lp_the_blueprints_cost(self):
        (need,) = self.needs()
        self.assertEqual(need["needed"], 4_000_000)
        self.assertEqual(need["corporation_name"], "24th Imperial Crusade")
        self.assertEqual(need["ships"][0]["quantity"], 40)
        self.assertEqual((need["offered"], need["offers"]), (0, []))

    def test_an_order_without_navy_ships_needs_none(self):
        self.order.items.all().delete()
        self.assertEqual(self.needs(), [])
        self.assertEqual(self.offer(100).status_code, 400)

    def test_the_page_never_starts_an_lp_store_sync(self):
        IndustryLpStoreOffer.objects.all().delete()
        with (
            patch(
                "industry.helpers.loyalty_store.live_esi_allowed",
                return_value=True,
            ),
            patch(
                "industry.helpers.loyalty_store.sync_loyalty_store_offers"
            ) as sync,
        ):
            self.assertEqual(self.needs(), [])
        sync.assert_not_called()

    def test_offers_do_not_add_a_query_each(self):
        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.needs()
            return len(captured)

        self.offer(1000)
        one = queries()
        for pk in range(930301, 930304):
            IndustryOrderLpOffer.objects.create(
                order=self.order,
                character=EveCharacter.objects.create(
                    character_id=pk, character_name=f"Pilot {pk}"
                ),
                corporation_id=AMARR_MILITIA,
                quantity=5,
            )
        self.assertEqual(queries(), one)

    def test_offering_again_changes_the_amount(self):
        self.assertEqual(self.offer(1_200_000).status_code, 200)
        self.assertEqual(self.offer(600_000).status_code, 200)
        (need,) = self.needs()
        self.assertEqual(need["offered"], 600_000)
        self.assertEqual(
            [row["character_name"] for row in need["offers"]], ["Rurik"]
        )

    def test_amounts_outside_what_the_order_needs(self):
        for quantity in (0, -1, 4_000_001):
            self.assertEqual(self.offer(quantity).status_code, 400, quantity)
        self.assertEqual(self.offer(4_000_000).status_code, 200)

    def test_lp_the_order_does_not_need(self):
        response = self.offer(100, corporation_id=1000182)
        self.assertEqual(response.status_code, 400)

    def test_only_your_own_characters(self):
        EveCharacter.objects.create(
            character_id=930300, character_name="Someone else"
        )
        self.assertEqual(self.offer(100, character_id=930300).status_code, 403)

    def test_a_fulfilled_order_takes_no_offers(self):
        self.order.fulfilled_at = timezone.now()
        self.order.save()
        self.assertEqual(self.offer(100).status_code, 400)
        self.assertFalse(IndustryOrderLpOffer.objects.exists())

    def test_an_offer_needs_the_orders_briefing(self):
        UserOnboardingAcknowledgment.objects.all().delete()
        self.assertEqual(self.offer(100).status_code, 403)

    def remove(self, offer):
        return self.client.delete(
            self.path(f"lp-offers/{offer.pk}"),
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_taking_an_offer_back(self):
        self.offer(100)
        offer = IndustryOrderLpOffer.objects.get()
        self.assertEqual(self.remove(offer).status_code, 204)
        self.assertEqual(self.needs()[0]["offers"], [])
        self.assertEqual(self.remove(offer).status_code, 404)

    def test_someone_elses_offer_stays(self):
        other = EveCharacter.objects.create(
            character_id=930300, character_name="Someone else"
        )
        offer = IndustryOrderLpOffer.objects.create(
            order=self.order,
            character=other,
            corporation_id=AMARR_MILITIA,
            quantity=5,
        )
        self.assertEqual(self.remove(offer).status_code, 403)
        self.assertTrue(IndustryOrderLpOffer.objects.exists())
