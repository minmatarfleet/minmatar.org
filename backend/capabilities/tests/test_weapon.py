"""The doctrine weapon and ammo the desktop FC Weapon Timer reads."""

from unittest.mock import patch

from django.test import SimpleTestCase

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


MAELSTROM_EFT = fixture_eft("maelstrom")


class ArtilleryTest(SimpleTestCase):
    """Large artillery and rapid launchers from the real static data, every
    skill at V as fixture_sde() has none trained."""

    def test_artillery_with_loaded_and_cargo_ammo(self):
        found = extract_primary_weapon(SDE, MAELSTROM_EFT)

        self.assertEqual(
            {
                "type_id": 2961,
                "name": "1400mm Howitzer Artillery II",
                "count": 6,
                "cycle_s": 28.92,
                "reload_s": 10.0,
                "charges": [
                    {
                        "type_id": 12761,
                        "name": "Quake L",
                        "optimal_km": 15.0,
                        "falloff_km": 43.8,
                        "damage_types": ["explosive", "kinetic"],
                    },
                    {
                        "type_id": 12765,
                        "name": "Tremor L",
                        "optimal_km": 108.0,
                        "falloff_km": 43.8,
                        "damage_types": ["explosive", "kinetic"],
                    },
                ],
            },
            found,
        )

    def test_rapid_launchers_take_thirty_five_seconds_to_reload(self):
        found = weapon("rlml_caracal")

        self.assertEqual(
            (1877, "Rapid Light Missile Launcher II", 5, 35.0),
            (
                found["type_id"],
                found["name"],
                found["count"],
                found["reload_s"],
            ),
        )
        self.assertEqual(
            [
                "Caldari Navy Scourge Light Missile",
                "Scourge Fury Light Missile",
            ],
            [c["name"] for c in found["charges"]],
        )
        for missile in found["charges"]:
            self.assertEqual(0.0, missile["falloff_km"])
            self.assertEqual(["kinetic"], missile["damage_types"])

    def test_the_most_fitted_weapon_wins(self):
        # Two smaller guns listed first that load the same ammo.
        eft = MAELSTROM_EFT.replace(
            "1400mm Howitzer Artillery II,", "1200mm Artillery Cannon II,", 2
        )
        found = extract_primary_weapon(SDE, eft)
        self.assertEqual(2961, found["type_id"])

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
        self.assertEqual(3, eft.count("/OFFLINE"))
        found = extract_primary_weapon(SDE, eft)
        self.assertEqual(2865, found["type_id"])
        self.assertEqual(2, found["count"])

    def test_cache_evicts_least_recently_used_entry(self):
        # A fresh snapshot, so the shared SDE's cache is left alone.
        fresh_sde = fixture_sde()
        a, b, c, d = (
            fixture_eft(name)
            for name in (
                "napoc",
                "maelstrom",
                "mjfg_bifrost",
                "tackle_punisher",
            )
        )
        with patch("capabilities.engine.weapon._CACHE_SIZE", 3):
            for eft in (a, b, c):
                extract_primary_weapon(fresh_sde, eft)
            # Read again: a is now the most recently used, b the least.
            extract_primary_weapon(fresh_sde, a)
            extract_primary_weapon(fresh_sde, d)

        self.assertEqual([c, a, d], list(fresh_sde.__dict__["_weapon_cache"]))
