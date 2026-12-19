"""Structure fits: service slots and bays in the in-game fitting payload."""

from django.test import TestCase

from eveuniverse.models import (
    EveCategory,
    EveDogmaEffect,
    EveGroup,
    EveType,
    EveTypeDogmaEffect,
)

from fleets.helpers.eft_items import (
    eft_to_dna,
    eft_to_esi_fitting,
    module_slots_for,
)

FORTIZAR = 35833
LAUNCHER = 35921
RIG = 37158
MARKET_HUB = 35892
CLONING_CENTER = 35894
EINHERJI = 47140
FUEL = 4051

EFT = (
    "[Fortizar, Home staging]\n\n"
    "\n"
    "Standup Anticapital Missile Launcher I\n\n"
    "Standup M-Set Ammunition Rig I\n\n"
    "Standup Market Hub I\n"
    "Standup Cloning Center I\n"
    "[Empty Service slot]\n\n\n"
    "Standup Einherji I x6\n"
    "Nitrogen Fuel Block x500\n"
)


def make_type(type_id, name, category_id, effect=None):
    category, _ = EveCategory.objects.get_or_create(
        id=category_id,
        defaults={"name": f"cat{category_id}", "published": True},
    )
    group, _ = EveGroup.objects.get_or_create(
        id=type_id,
        defaults={
            "name": f"group{type_id}",
            "published": True,
            "eve_category": category,
        },
    )
    eve_type = EveType.objects.create(
        id=type_id, name=name, published=True, eve_group=group
    )
    if effect:
        dogma, _ = EveDogmaEffect.objects.get_or_create(
            id=effect, defaults={"name": f"effect{effect}"}
        )
        EveTypeDogmaEffect.objects.create(
            eve_type=eve_type, eve_dogma_effect=dogma, is_default=False
        )


class StructureFittingTestCase(TestCase):
    def setUp(self):
        super().setUp()
        make_type(FORTIZAR, "Fortizar", 65)
        make_type(LAUNCHER, "Standup Anticapital Missile Launcher I", 66, 12)
        make_type(RIG, "Standup M-Set Ammunition Rig I", 66, 2663)
        make_type(MARKET_HUB, "Standup Market Hub I", 66, 6306)
        make_type(CLONING_CENTER, "Standup Cloning Center I", 66, 6306)
        make_type(EINHERJI, "Standup Einherji I", 87)
        make_type(FUEL, "Nitrogen Fuel Block", 4)

    def test_service_modules_have_the_service_slot(self):
        self.assertEqual(
            {"Standup Market Hub I": "service"},
            module_slots_for({"Standup Market Hub I"}),
        )

    def test_esi_fitting_uses_service_slots_and_the_fighter_bay(self):
        ship_id, items = eft_to_esi_fitting(EFT)

        self.assertEqual(FORTIZAR, ship_id)
        self.assertEqual(
            [
                (LAUNCHER, "HiSlot0", 1),
                (RIG, "RigSlot0", 1),
                (MARKET_HUB, "ServiceSlot0", 1),
                (CLONING_CENTER, "ServiceSlot1", 1),
                (EINHERJI, "FighterBay", 6),
                (FUEL, "Cargo", 500),
            ],
            [(i["type_id"], i["flag"], i["quantity"]) for i in items],
        )

    def test_dna_lists_service_modules_as_fitted(self):
        dna = eft_to_dna(EFT)

        self.assertIn(f":{MARKET_HUB};1:", dna)
        self.assertNotIn(f"{MARKET_HUB}_;", dna)
