"""The planner costs with reported locations and their scanned fittings."""

from django.test import Client

from app.test import TestCase
from eveonline.models import EveLocation
from industry.helpers import reported_facilities as planner
from industry.helpers.facility_profiles import (
    AZBEL_TYPE_ID,
    BASGERIN_SYSTEM_ID,
    HUOLA_SYSTEM_ID,
    RAITARU_TYPE_ID,
    SOTIYO_TYPE_ID,
    TATARA_TYPE_ID,
    JobClass,
    get_facility_profile,
    get_facility_refine_rate,
    get_facility_reprocessing,
)
from industry.models import IndustrySystemCostBonus, IndustrySystemCostIndex
from industry.tests.facility_fixtures import (
    L_MONITOR_I,
    L_REACTOR_II,
    XL_SHIP,
    report_structure,
    rigs,
)

ASSAH_SYSTEM_ID = 30003069
BASE = "/api/industry/planner"


class HuolaScanTestCase(TestCase):
    """The #industry report: Huola's Tatara has Reprocessing Monitor I."""

    def setUp(self):
        report_structure(
            HUOLA_SYSTEM_ID,
            "Huola",
            "Bombeldo's Factory",
            SOTIYO_TYPE_ID,
            rigs(XL_SHIP),
        )
        report_structure(
            HUOLA_SYSTEM_ID,
            "Huola",
            "Hydra Reactor and Refinery",
            TATARA_TYPE_ID,
            rigs(L_REACTOR_II, L_MONITOR_I),
        )

    def test_refine_yield_uses_the_scanned_t1_monitor(self):
        # (50+1)×1.06×1.055 × 1.15×1.10×1.10 × 1.04 ≈ 82.5%
        rate = get_facility_refine_rate("huola", implant=0.04)
        self.assertAlmostEqual(rate, 0.825, places=3)
        profile = get_facility_reprocessing("huola")
        self.assertEqual(profile.rig_tier, "T1")
        self.assertEqual(profile.rig_name, L_MONITOR_I[0])
        self.assertEqual(
            profile.structure_name, "Huola - Hydra Reactor and Refinery"
        )

    def test_jobs_run_in_the_reported_structures(self):
        profile = get_facility_profile("huola")
        ship = profile[JobClass.SHIP_MANUFACTURING]
        self.assertEqual(ship.structure_name, "Huola - Bombeldo's Factory")
        self.assertAlmostEqual(ship.rig_me, 0.038)
        # No component rig is fitted, so components get the hull only.
        component = profile[JobClass.COMPONENT_MANUFACTURING]
        self.assertEqual(component.rig_me, 0.0)
        self.assertEqual(component.role_me, 0.01)
        reaction = profile[JobClass.REACTION]
        self.assertEqual(reaction.structure_kind, "tatara")
        self.assertAlmostEqual(reaction.rig_me, 0.024)
        self.assertEqual(reaction.role_te, 0.25)

    def test_fw_bonus_comes_from_the_system_row(self):
        profile = get_facility_profile("huola")
        self.assertEqual(
            profile[JobClass.SHIP_MANUFACTURING].system_cost_bonus, -0.5
        )
        IndustrySystemCostBonus.objects.filter(
            solar_system_id=HUOLA_SYSTEM_ID
        ).update(system_cost_bonus=0.0)
        profile = get_facility_profile("huola")
        self.assertEqual(
            profile[JobClass.SHIP_MANUFACTURING].system_cost_bonus, 0.0
        )

    def test_facility_card_names_the_rig_and_scan(self):
        IndustrySystemCostIndex.objects.create(
            solar_system_id=HUOLA_SYSTEM_ID, manufacturing=0.1, reaction=0.1
        )
        response = Client().get(f"{BASE}/facilities/huola")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            [s["name"] for s in body["structures"]],
            [
                "Huola - Bombeldo's Factory",
                "Huola - Hydra Reactor and Refinery",
            ],
        )
        self.assertTrue(
            all(s["fitting_scanned_at"] for s in body["structures"])
        )
        self.assertEqual(
            body["reprocessing"]["rig_label"], "L Reprocessing Monitor I"
        )
        self.assertEqual(body["reprocessing"]["rig_tier"], "T1")
        tiers = {
            rig["name"]: rig["tier"]
            for s in body["structures"]
            for rig in s["rigs"]
        }
        self.assertEqual(tiers[L_REACTOR_II[0]], "T2")


class ReportedFacilitiesTestCase(TestCase):
    def test_any_system_with_an_industry_structure_is_offered(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Paragon Yard",
            RAITARU_TYPE_ID,
            rigs(("Standup M-Set Equipment Manufacturing Efficiency I", 1)),
        )
        keys = {facility.key for facility in planner.list_facilities()}
        self.assertIn("assah", keys)
        equipment = get_facility_profile("assah")[
            JobClass.EQUIPMENT_MANUFACTURING
        ]
        self.assertEqual(equipment.structure_kind, "raitaru")
        self.assertEqual(equipment.role_te, 0.15)
        self.assertAlmostEqual(equipment.rig_me, 0.038)
        response = Client().get(f"{BASE}/facilities")
        self.assertIn("assah", {row["key"] for row in response.json()})

    def test_an_unscanned_structure_has_no_rig_bonuses(self):
        report_structure(
            ASSAH_SYSTEM_ID, "Assah", "Unscanned Azbel", AZBEL_TYPE_ID
        )
        facility = planner.get_facility("assah")
        ship = facility.bonuses[JobClass.SHIP_MANUFACTURING]
        self.assertEqual(ship.rig_me, 0.0)
        self.assertEqual(ship.role_te, 0.20)
        self.assertIsNone(ship.fitting_scanned_at)
        self.assertIsNone(facility.structures[0].fitting_scanned_at)

    def test_saved_keys_resolve_without_a_reported_structure(self):
        self.assertTrue(planner.facility_exists("basgerin"))
        facility = planner.get_facility("basgerin")
        self.assertEqual(facility.system_id, BASGERIN_SYSTEM_ID)
        self.assertEqual(facility.structures, ())
        ship = facility.bonuses[JobClass.SHIP_MANUFACTURING]
        self.assertEqual(ship.structure_name, "")
        self.assertEqual(ship.rig_me, 0.0)
        self.assertEqual(facility.reprocessing.rig_modifier, 0.0)
        self.assertNotIn(
            "basgerin", {f.key for f in planner.list_facilities()}
        )
        self.assertFalse(planner.facility_exists("nowhere"))

    def test_taxes_come_from_the_location(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Tax Sotiyo",
            SOTIYO_TYPE_ID,
            rigs(XL_SHIP),
            industry_facility_tax=0.02,
        )
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Tax Tatara",
            TATARA_TYPE_ID,
            rigs(L_MONITOR_I),
            reprocessing_tax=0.05,
        )
        facility = planner.get_facility("assah")
        self.assertEqual(
            facility.bonuses[JobClass.SHIP_MANUFACTURING].facility_tax, 0.02
        )
        self.assertEqual(facility.reprocessing.facility_tax, 0.05)
        # The Tatara keeps the default job tax.
        self.assertEqual(
            facility.bonuses[JobClass.REACTION].facility_tax, 0.0075
        )

    def test_each_job_runs_in_the_best_structure(self):
        report_structure(
            ASSAH_SYSTEM_ID, "Assah", "Bare Sotiyo", SOTIYO_TYPE_ID
        )
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Rigged Raitaru",
            RAITARU_TYPE_ID,
            rigs(
                (
                    "Standup M-Set Basic Medium Ship Manufacturing "
                    "Material Efficiency II",
                    2,
                )
            ),
        )
        ship = get_facility_profile("assah")[JobClass.SHIP_MANUFACTURING]
        self.assertEqual(ship.structure_name, "Assah - Rigged Raitaru")
        self.assertEqual(ship.rig_tier, "T2")
        self.assertAlmostEqual(ship.rig_me, 0.024 * 1.9)
        # A Material Efficiency rig gives no time bonus.
        self.assertEqual(ship.rig_te, 0.0)

    def test_scanned_services_decide_what_runs(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Builder Sotiyo",
            SOTIYO_TYPE_ID,
            [
                {"name": "Standup Manufacturing Plant I", "slot": "service"},
                *rigs(XL_SHIP),
            ],
        )
        facility = planner.get_facility("assah")
        self.assertEqual(
            facility.bonuses[JobClass.SHIP_MANUFACTURING].structure_name,
            "Assah - Builder Sotiyo",
        )
        self.assertEqual(facility.bonuses[JobClass.SCIENCE].structure_name, "")

    def test_private_structures_are_not_offered(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Secret Sotiyo",
            SOTIYO_TYPE_ID,
            rigs(XL_SHIP),
            audience=EveLocation.AUDIENCE_ALLIANCE,
        )
        self.assertFalse(planner.facility_exists("assah"))

    def test_location_costs_follow_the_location(self):
        location = report_structure(
            HUOLA_SYSTEM_ID,
            "Huola",
            "Taxed",
            SOTIYO_TYPE_ID,
            rigs(XL_SHIP),
            industry_facility_tax=0.015,
        )
        costs = planner.location_costs(location, -0.5)
        self.assertEqual(costs["facility_tax"], 0.015)
        self.assertEqual(costs["index_discount"], -0.5)
        self.assertEqual(
            planner.facility_keys_for_systems([HUOLA_SYSTEM_ID]),
            {HUOLA_SYSTEM_ID: "huola"},
        )

    def test_listing_does_not_query_per_system(self):
        for system_id, name in ((ASSAH_SYSTEM_ID, "Assah"), (1, "Other")):
            report_structure(
                system_id, name, "Sotiyo", SOTIYO_TYPE_ID, rigs(XL_SHIP)
            )
        with self.assertNumQueries(3):
            facilities = planner.list_facilities()
        self.assertEqual([f.key for f in facilities], ["assah", "other"])

    def test_multi_word_system_keys(self):
        report_structure(
            2, "Old Man Star", "Sotiyo", SOTIYO_TYPE_ID, rigs(XL_SHIP)
        )
        self.assertEqual(planner.get_facility("old-man-star").system_id, 2)
