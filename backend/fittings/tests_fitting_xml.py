"""Downloading the fits as one XML file for pyfa and EVE (#3984)."""

from xml.etree import ElementTree

from django.test import TestCase
from eveuniverse.models import (
    EveDogmaAttribute,
    EveType,
    EveTypeDogmaAttribute,
)

from fittings.models import EveFitting, EveFittingRefit
from fleets.test_structure_fittings import make_type

URL = "/api/fittings/xml"
RIFTER, LOKI, FORTIZAR = 587, 29990, 35833
GUN, AMMO = "200mm AutoCannon II", "Fusion S"

# What follows the header; a fit takes its name from the header.
EFT = (
    "Damage Control II\r\n"
    "[Empty Low slot]\r\n"
    "\r\n"
    "Warp Scrambler II /offline\r\n"
    "\r\n"
    f"{GUN}, {AMMO}\r\n"
    f"{GUN}, {AMMO}\r\n"
    "\r\n"
    "Small Projectile Burst Aerator I\r\n"
    "\r\n"
    "Hobgoblin II x5\r\n"
    "Templar I x6\r\n"
    f"{AMMO} x1000\r\n"
    "Warp Scrambler II x1\r\n"
)


def make_fit(name, ship_id=RIFTER, eft=EFT, description=""):
    return EveFitting.objects.create(
        name=name,
        ship_id=ship_id,
        eft_format=f"[Rifter, {name}]\r\n{eft}",
        description=description,
    )


class FittingXmlTestCase(TestCase):
    def setUp(self):
        super().setUp()
        make_type(RIFTER, "Rifter", 6)
        make_type(LOKI, "Loki", 6)
        make_type(FORTIZAR, "Fortizar", 65)
        make_type(2048, "Damage Control II", 7, 11)
        make_type(448, "Warp Scrambler II", 7, 13)
        make_type(2889, GUN, 7, 12)
        make_type(31668, "Small Projectile Burst Aerator I", 7, 2663)
        make_type(2456, "Hobgoblin II", 18)
        make_type(23055, "Templar I", 87)
        make_type(192, AMMO, 8)
        EveType.objects.filter(name=GUN).update(capacity=0.3)
        EveType.objects.filter(name=AMMO).update(volume=0.0025)

    def download(self, *ids):
        response = self.client.get(URL, {"ids": ids} if ids else {})
        self.assertEqual(200, response.status_code, response.content)
        self.assertIn("application/xml", response["Content-Type"])
        return ElementTree.fromstring(response.content)

    def names(self, *ids):
        return [fit.get("name") for fit in self.download(*ids)]

    def hardware(self, fit):
        return [
            (row.get("slot"), row.get("type"), row.get("qty"))
            for row in fit.iter("hardware")
        ]

    def test_a_fit_lists_its_slots_bays_and_cargo(self):
        make_fit("[NVY] AC Rifter", description="Orbit at 500\r\nOverheat")

        root = self.download()

        self.assertEqual(("fittings", "1"), (root.tag, root.get("count")))
        fit = root[0]
        self.assertEqual("[NVY] AC Rifter", fit.get("name"))
        self.assertEqual("Rifter", fit.find("shipType").get("value"))
        self.assertEqual(
            "Orbit at 500<br>Overheat", fit.find("description").get("value")
        )
        # Two guns of 120 rounds each, on top of the 1000 carried.
        self.assertEqual(
            [
                ("low slot 0", "Damage Control II", None),
                ("med slot 0", "Warp Scrambler II", None),
                ("hi slot 0", GUN, None),
                ("hi slot 1", GUN, None),
                ("rig slot 0", "Small Projectile Burst Aerator I", None),
                ("drone bay", "Hobgoblin II", "5"),
                ("fighter bay", "Templar I", "6"),
                ("cargo", AMMO, "1240"),
                ("cargo", "Warp Scrambler II", "1"),
            ],
            self.hardware(fit),
        )

    def test_each_refit_is_its_own_entry(self):
        fit = make_fit("AC Rifter", description="Brawl")
        EveFittingRefit.objects.create(
            base_fitting=fit,
            name="No tank",
            eft_format=f"[Rifter, No tank]\n{GUN}",
        )

        root = self.download()

        self.assertEqual("2", root.get("count"))
        self.assertEqual(
            ["AC Rifter", "No tank"], [f.get("name") for f in root]
        )
        refit = root[1]
        self.assertEqual("Rifter", refit.find("shipType").get("value"))
        self.assertEqual(
            "Refit of AC Rifter", refit.find("description").get("value")
        )
        self.assertEqual([("hi slot 0", GUN, None)], self.hardware(refit))

    def test_ids_pick_the_fits(self):
        first, _, third = (make_fit(name) for name in ("A", "B", "C"))

        self.assertEqual(["A", "C"], self.names(third.id, first.id))
        self.assertEqual(["A", "B", "C"], self.names())

    def test_structures_retired_fits_and_unknown_hulls_are_left_out(self):
        structure = make_fit("Home", ship_id=FORTIZAR)
        make_fit("Mystery", ship_id=999999)
        make_fit("Old").delete()
        make_fit("Rifter")

        self.assertEqual(["Rifter"], self.names())
        response = self.client.get(URL, {"ids": [structure.id]})
        self.assertEqual(404, response.status_code)

    def test_an_unknown_item_is_named_and_the_rest_kept(self):
        make_fit(
            "Typo",
            eft=f"No Such Gun, No Such Ammo\n{GUN}\nNo Such Gun",
            description="Fine",
        )
        make_fit("Whole")

        root = self.download()

        self.assertEqual(2, len(root))
        self.assertEqual([("hi slot 0", GUN, None)], self.hardware(root[0]))
        self.assertEqual(
            "Left out, unknown item: No Such Gun<br>Fine",
            root[0].find("description").get("value"),
        )

    def test_odd_characters_do_not_break_the_file(self):
        make_fit(
            'A <b>&"fit"</b>\x07',
            description='Quote " & <tag>\x00\x1f' + "x" * 900,
        )

        fit = self.download()[0]

        self.assertEqual('A <b>&"fit"</b>', fit.get("name"))
        description = fit.find("description").get("value")
        self.assertTrue(description.startswith('Quote " & <tag>x'))
        self.assertLessEqual(len(description), 400)

    def test_subsystems_go_in_their_own_slots(self):
        attribute = EveDogmaAttribute.objects.create(
            id=1366, name="subSystemSlot"
        )
        for type_id, name, slot in (
            (45600, "Loki Propulsion", 128),
            (45601, "Loki Core", 125),
        ):
            make_type(type_id, name, 32, 3772)
            EveTypeDogmaAttribute.objects.create(
                eve_type_id=type_id,
                eve_dogma_attribute=attribute,
                value=slot,
            )
        make_fit("Loki", ship_id=LOKI, eft="Loki Propulsion\nLoki Core")

        self.assertEqual(
            [
                ("subsystem slot 3", "Loki Propulsion", None),
                ("subsystem slot 0", "Loki Core", None),
            ],
            self.hardware(self.download()[0]),
        )

    def test_more_fits_need_no_more_queries(self):
        def queries():
            with self.assertNumQueries(6):
                self.download()

        make_fit("One")
        queries()
        for number in range(5):
            make_fit(f"Fit {number}")
        queries()

    def test_no_fits_is_a_404(self):
        self.assertEqual(404, self.client.get(URL).status_code)
