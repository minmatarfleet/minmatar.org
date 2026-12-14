"""The doctrine weapon and ammo the desktop FC ammo helper reads."""

from django.test import SimpleTestCase

from capabilities.engine import sde as sde_mod
from capabilities.engine.weapon import extract_primary_weapon
from capabilities.tests.helpers import fixture_eft, fixture_sde

SDE = fixture_sde()


def weapon(name):
    return extract_primary_weapon(SDE, fixture_eft(name))


def charge(found, name):
    return next(c for c in found["charges"] if c["name"] == name)


class RealFitsTest(SimpleTestCase):
    """Real static data (the fixture subset) and real doctrine fits."""

    def test_lasers_swap_crystals_at_once_and_scorch_reaches_further(self):
        found = weapon("napoc")

        self.assertEqual("Mega Pulse Laser II", found["name"])
        self.assertEqual(8, found["count"])
        self.assertEqual(0.0, found["reload_s"])
        # 7.875 s base; skills and the hull only make it faster.
        self.assertTrue(4 < found["cycle_s"] < 7.875, found["cycle_s"])
        # Crystals only: no cap booster charges, no tracking scripts.
        self.assertEqual(
            [
                "Conflagration L",
                "Scorch L",
                "Imperial Navy Multifrequency L",
                "Imperial Navy Standard L",
            ],
            [c["name"] for c in found["charges"]],
        )
        scorch = charge(found, "Scorch L")
        conflagration = charge(found, "Conflagration L")
        self.assertGreater(
            scorch["optimal_km"], 2 * conflagration["optimal_km"]
        )
        self.assertEqual(scorch["falloff_km"], conflagration["falloff_km"])
        # 36 EM and 8 thermal: the larger share first.
        self.assertEqual(["em", "thermal"], scorch["damage_types"])
        self.assertEqual(
            {"type_id", "name", "optimal_km", "falloff_km", "damage_types"},
            set(scorch),
        )
        self.assertEqual(
            {"type_id", "name", "count", "cycle_s", "reload_s", "charges"},
            set(found),
        )

    def test_missiles_report_flight_range_and_no_falloff(self):
        found = weapon("mjfg_bifrost")

        self.assertEqual("Rocket Launcher II", found["name"])
        self.assertEqual(5, found["count"])
        self.assertEqual(10.0, found["reload_s"])
        rocket = charge(found, "Nova Rage Rocket")
        # 1875 m/s for 2 s unskilled is 3.75 km; skills stretch both.
        self.assertGreater(rocket["optimal_km"], 3.75)
        self.assertEqual(0.0, rocket["falloff_km"])
        self.assertEqual(["explosive"], rocket["damage_types"])

    def test_hybrids_ignore_the_cap_booster_and_command_burst(self):
        found = weapon("links_brutix_navy")

        self.assertEqual("250mm Railgun II", found["name"])
        self.assertEqual(6, found["count"])
        self.assertEqual(5.0, found["reload_s"])
        self.assertEqual(
            {
                "Javelin M",
                "Spike M",
                "Federation Navy Antimatter Charge M",
                "Federation Navy Thorium Charge M",
            },
            {c["name"] for c in found["charges"]},
        )
        self.assertGreater(
            charge(found, "Spike M")["optimal_km"],
            charge(found, "Javelin M")["optimal_km"],
        )

    def test_projectiles_take_ten_seconds_to_reload(self):
        found = weapon("tackle_punisher")

        self.assertEqual(
            "125mm Light Carbine Repeating Cannon I", found["name"]
        )
        self.assertEqual(10.0, found["reload_s"])
        self.assertEqual(
            ["explosive", "kinetic"],
            charge(found, "Fusion S")["damage_types"],
        )

    def test_an_offline_gun_is_skipped_and_the_ammo_still_sets_range(self):
        all_online = weapon("napoc")
        # The first gun listed is offline: the numbers come from an online
        # one, where the crystal's range bonus applies.
        eft = fixture_eft("napoc").replace(
            "Mega Pulse Laser II\n", "Mega Pulse Laser II /OFFLINE\n", 1
        )
        self.assertIn("/OFFLINE", eft)
        found = extract_primary_weapon(SDE, eft)

        self.assertEqual("Mega Pulse Laser II", found["name"])
        self.assertEqual(66.2, charge(found, "Scorch L")["optimal_km"])
        # One of the eight is offline: seven guns on the rack.
        self.assertEqual(7, found["count"])
        self.assertEqual({**all_online, "count": 7}, found)

    def test_a_fit_with_every_gun_offline_has_no_weapon(self):
        eft = fixture_eft("napoc").replace(
            "Mega Pulse Laser II\n", "Mega Pulse Laser II /OFFLINE\n"
        )
        self.assertEqual(8, eft.count("/OFFLINE"))
        self.assertIsNone(extract_primary_weapon(SDE, eft))

    def test_a_fit_with_no_damaging_ammo_has_no_weapon(self):
        # Command bursts and a sensor booster take charges; none does damage.
        self.assertIsNone(weapon("damnation"))
        self.assertIsNone(weapon("guardian"))
        self.assertIsNone(extract_primary_weapon(SDE, ""))
        self.assertIsNone(extract_primary_weapon(SDE, "[Not A Ship, x]\n"))


# A made-up snapshot: the fixture subset has no large artillery. No skills,
# so the numbers below are the base values.
SHIP, GUN, QUAKE, TREMOR, PASTE, SMALL_GUN = 1, 2, 3, 4, 5, 6
GUN_ATTRS = {
    51: 20000.0,
    54: 24000.0,
    64: 10.0,
    128: 3.0,
    158: 43800.0,
    604: 83.0,
    605: 372.0,
    1795: 10000.0,
}
ARTILLERY_SDE = sde_mod.SdeData(
    {
        "build": 1,
        "types": {
            sde_mod.CHARACTER_TYPE_ID: ["Character", 1],
            SHIP: ["Maelstrom", 27],
            GUN: ["1400mm Howitzer Artillery II", 55],
            QUAKE: ["Quake L", 372],
            TREMOR: ["Tremor L", 372],
            PASTE: ["Nanite Repair Paste", 916],
            SMALL_GUN: ["1200mm Artillery Cannon II", 55],
        },
        "groups": {
            1: ["Character", 1],
            27: ["Battleship", sde_mod.CAT_SHIP],
            55: ["Projectile Weapon", sde_mod.CAT_MODULE],
            372: ["Advanced Artillery Ammo", sde_mod.CAT_CHARGE],
            916: ["Nanite Repair Paste", sde_mod.CAT_CHARGE],
        },
        "type_attrs": {
            GUN: GUN_ATTRS,
            SMALL_GUN: GUN_ATTRS,
            QUAKE: {116: 36.0, 117: 20.0, 120: 0.25, 128: 3.0},
            TREMOR: {116: 20.0, 117: 12.0, 120: 1.8, 128: 3.0},
        },
        "type_effects": {QUAKE: [596], TREMOR: [596]},
        "effects": {
            596: [
                "ammoInfluenceRange",
                0,
                [
                    {
                        "domain": "otherID",
                        "func": "ItemModifier",
                        "modifiedAttributeID": 54,
                        "modifyingAttributeID": 120,
                        "operation": 0,
                    }
                ],
            ]
        },
        "attributes": {},
        "certificates": {},
        "masteries": {},
        "traits": {},
    }
)
MAELSTROM_EFT = """[Maelstrom, Artillery]
1400mm Howitzer Artillery II, Quake L
1400mm Howitzer Artillery II, Quake L
1400mm Howitzer Artillery II, Quake L
1400mm Howitzer Artillery II, Quake L
1400mm Howitzer Artillery II, Quake L
1400mm Howitzer Artillery II, Quake L

Tremor L x2000
Quake L x2000
Nanite Repair Paste x100
"""


class ArtilleryTest(SimpleTestCase):
    def test_artillery_with_loaded_and_cargo_ammo(self):
        found = extract_primary_weapon(ARTILLERY_SDE, MAELSTROM_EFT)

        self.assertEqual(
            {
                "type_id": GUN,
                "name": "1400mm Howitzer Artillery II",
                "count": 6,
                "cycle_s": 20.0,
                "reload_s": 10.0,
                "charges": [
                    {
                        "type_id": QUAKE,
                        "name": "Quake L",
                        "optimal_km": 6.0,
                        "falloff_km": 43.8,
                        "damage_types": ["explosive", "kinetic"],
                    },
                    {
                        "type_id": TREMOR,
                        "name": "Tremor L",
                        "optimal_km": 43.2,
                        "falloff_km": 43.8,
                        "damage_types": ["explosive", "kinetic"],
                    },
                ],
            },
            found,
        )

    def test_the_most_fitted_weapon_wins(self):
        # Two smaller guns listed first that load the same ammo.
        eft = MAELSTROM_EFT.replace(
            "1400mm Howitzer Artillery II,", "1200mm Artillery Cannon II,", 2
        )
        found = extract_primary_weapon(ARTILLERY_SDE, eft)
        self.assertEqual(GUN, found["type_id"])

    def test_offline_guns_do_not_count_towards_the_most_fitted(self):
        # Four big guns to two small ones, but three of the big are offline.
        eft = MAELSTROM_EFT.replace(
            "1400mm Howitzer Artillery II,", "1200mm Artillery Cannon II,", 2
        )
        eft = eft.replace(
            "1400mm Howitzer Artillery II, Quake L\n",
            "1400mm Howitzer Artillery II, Quake L /OFFLINE\n",
            3,
        )
        found = extract_primary_weapon(ARTILLERY_SDE, eft)
        self.assertEqual(SMALL_GUN, found["type_id"])
