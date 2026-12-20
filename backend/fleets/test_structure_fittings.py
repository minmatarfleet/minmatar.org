"""Structure fits: service slots and bays in the in-game fitting payload."""

from django.test import TestCase

from eveuniverse.models import (
    EveCategory,
    EveDogmaEffect,
    EveGroup,
    EveType,
    EveTypeDogmaEffect,
)

from fittings.eft import eft_item_names, fitted_modules, item_quantities
from fittings.forms import EveFittingAdminForm
from fittings.models import EveFitting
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


class StructureTypesTestCase(TestCase):
    """The types the structure fit uses."""

    def setUp(self):
        super().setUp()
        make_type(FORTIZAR, "Fortizar", 65)
        make_type(LAUNCHER, "Standup Anticapital Missile Launcher I", 66, 12)
        make_type(RIG, "Standup M-Set Ammunition Rig I", 66, 2663)
        make_type(MARKET_HUB, "Standup Market Hub I", 66, 6306)
        make_type(CLONING_CENTER, "Standup Cloning Center I", 66, 6306)
        make_type(EINHERJI, "Standup Einherji I", 87)
        make_type(FUEL, "Nitrogen Fuel Block", 4)


class StructureFittingTestCase(StructureTypesTestCase):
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


def flags(eft):
    return [
        (i["type_id"], i["flag"], i["quantity"])
        for i in eft_to_esi_fitting(eft)[1]
    ]


class StructureFittingEdgeCaseTestCase(StructureTypesTestCase):
    def test_crlf_and_trailing_spaces_change_nothing(self):
        messy = "\r\n".join(f"{line}   " for line in EFT.split("\n"))

        self.assertEqual(eft_to_esi_fitting(EFT), eft_to_esi_fitting(messy))

    def test_an_empty_rack_fits_nothing_and_moves_nothing(self):
        eft = EFT.replace("Standup Market Hub I", "[Empty Service slot]")
        eft = eft.replace("Standup Cloning Center I", "[empty service slot]")

        self.assertEqual(
            [
                (LAUNCHER, "HiSlot0", 1),
                (RIG, "RigSlot0", 1),
                (EINHERJI, "FighterBay", 6),
                (FUEL, "Cargo", 500),
            ],
            flags(eft),
        )
        self.assertNotIn("Empty", str(eft_to_dna(eft)))

    def test_a_fit_without_a_service_rack(self):
        eft = (
            "[Fortizar, Bare]\n\n\n\n"
            "Standup Anticapital Missile Launcher I\n\n"
            "Nitrogen Fuel Block x5\n"
        )

        self.assertEqual(
            [(LAUNCHER, "HiSlot0", 1), (FUEL, "Cargo", 5)], flags(eft)
        )

    def test_header_only(self):
        self.assertEqual(
            (FORTIZAR, []), eft_to_esi_fitting("[Fortizar, Empty hull]")
        )

    def test_offline_service_module_keeps_its_slot(self):
        eft = "[Fortizar, X]\nStandup Market Hub I /OFFLINE\n"

        self.assertEqual([(MARKET_HUB, "ServiceSlot0", 1)], flags(eft))

    def test_empty_service_slot_is_not_an_item(self):
        self.assertNotIn("Empty", " ".join(eft_item_names(EFT)))
        self.assertNotIn("Empty", " ".join(fitted_modules(EFT)))
        self.assertNotIn("Empty", " ".join(item_quantities(EFT)))

    def test_ship_drones_and_cargo_are_unchanged(self):
        make_type(587, "Rifter", 6)
        make_type(2488, "Warrior II", 18)
        make_type(12625, "Barrage S", 8)
        eft = "[Rifter, X]\n\n\n\n\nWarrior II x5\nBarrage S x100\n"

        self.assertEqual(
            [(2488, "DroneBay", 5), (12625, "Cargo", 100)], flags(eft)
        )

    def test_admin_form_accepts_a_structure_paste_unchanged(self):
        eft = EFT.replace(
            "[Fortizar, Home staging]", "[Fortizar, [FL33T] Home]"
        )
        form = EveFittingAdminForm(
            data={
                "eft_format": eft,
                # Typed in the admin, as for a ship.
                "name": "[FL33T] Home",
                "ship_id": FORTIZAR,
                "description": "staging",
                "fleet_role": "",
                "capability": "",
            },
        )

        self.assertTrue(form.is_valid(), form.errors)
        fitting = form.save()
        fitting = EveFitting.objects.get(pk=fitting.pk)
        self.assertEqual(FORTIZAR, fitting.ship_id)
        self.assertEqual("[FL33T] Home", fitting.name)
        self.assertIn("[Empty Service slot]", fitting.eft_format)
