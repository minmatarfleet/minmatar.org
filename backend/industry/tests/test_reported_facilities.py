"""The planner costs with reported locations and their scanned fittings."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext, override_settings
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
from buyback.helpers.purchase_fill import fill_purchase
from eveonline.models import EveCharacter, EveLocation
from industry.endpoints.planner.post_plan import _step_savings_cache_key
from industry.helpers import reported_facilities as planner
from industry.helpers.build_planner import Recipe, classify_job
from industry.helpers.facility_api import facility_summary
from industry.helpers.orders_profit_summary import build_orders_profit_summary
from industry.helpers.facility_profiles import (
    AMAMAKE_SYSTEM_ID,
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
from industry.models import (
    IndustryOrderItem,
    IndustrySystemCostBonus,
    IndustrySystemCostIndex,
)
from industry.test_utils import create_industry_order
from industry.tests.facility_fixtures import (
    L_BASIC_CAP,
    L_CAP_SHIP,
    L_MONITOR_I,
    L_MONITOR_II,
    L_REACTOR_II,
    L_THUKKER_ADV,
    XL_SHIP,
    XL_THUKKER,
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
        ship = planner.get_facility("assah").job_bonuses(
            JobClass.SHIP_MANUFACTURING, "Basic medium ships"
        )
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


M_AMMO = ("Standup M-Set Ammunition Manufacturing Material Efficiency I", 3)


def _recipe(type_id: int) -> Recipe:
    return Recipe(
        blueprint_type_id=type_id + 1,
        activity_id=1,
        product_type_id=type_id,
        product_name=str(type_id),
        product_quantity=1,
        base_time=100,
        materials=[],
    )


def _type_in(type_id: int, group_id: int, category_id: int) -> EveType:
    category, _ = EveCategory.objects.get_or_create(
        id=category_id, defaults={"name": str(category_id), "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=group_id,
        defaults={
            "name": str(group_id),
            "published": True,
            "eve_category": category,
        },
    )
    return EveType.objects.create(
        id=type_id, name=str(type_id), published=True, eve_group=group
    )


class RigCategoryTestCase(TestCase):
    """A narrow rig (capital, ammunition, drones) only speeds up its own
    products, not every job of its class."""

    def test_capital_component_rig_gives_no_me_to_advanced_components(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Capital Parts Azbel",
            AZBEL_TYPE_ID,
            rigs(L_BASIC_CAP),
        )
        facility = planner.get_facility("assah")
        # An advanced (T2) component has no narrow category.
        advanced = facility.job_bonuses(JobClass.COMPONENT_MANUFACTURING)
        self.assertEqual(advanced.rig_me, 0.0)
        self.assertEqual(advanced.rig_name, "")
        self.assertEqual(advanced.role_me, 0.01)
        capital = facility.job_bonuses(
            JobClass.COMPONENT_MANUFACTURING, "Capital components"
        )
        self.assertGreater(capital.rig_me, 0.0)
        self.assertEqual(capital.rig_name, L_BASIC_CAP[0])

    def test_capital_ship_and_ammunition_rigs_only_for_their_products(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Capital Yard",
            AZBEL_TYPE_ID,
            rigs(L_CAP_SHIP, M_AMMO),
        )
        facility = planner.get_facility("assah")
        self.assertEqual(
            facility.job_bonuses(JobClass.SHIP_MANUFACTURING).rig_me, 0.0
        )
        self.assertGreater(
            facility.job_bonuses(
                JobClass.SHIP_MANUFACTURING, "Capital ships"
            ).rig_me,
            0.0,
        )
        self.assertEqual(
            facility.job_bonuses(JobClass.EQUIPMENT_MANUFACTURING).rig_me, 0.0
        )
        self.assertGreater(
            facility.job_bonuses(
                JobClass.EQUIPMENT_MANUFACTURING, "Ammunition"
            ).rig_me,
            0.0,
        )
        self.assertEqual(
            facility.job_bonuses(
                JobClass.EQUIPMENT_MANUFACTURING, "Drones and fighters"
            ).rig_me,
            0.0,
        )

    def test_a_sized_ship_rig_counts_only_for_its_hulls(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Ship Yard",
            AZBEL_TYPE_ID,
            rigs(
                (
                    "Standup M-Set Basic Large Ship Manufacturing "
                    "Material Efficiency II",
                    0,
                ),
                (
                    "Standup M-Set Basic Small Ship Manufacturing "
                    "Material Efficiency I",
                    0,
                ),
            ),
        )
        facility = planner.get_facility("assah")

        def material(category):
            return facility.job_bonuses(
                JobClass.SHIP_MANUFACTURING, category
            ).rig_me

        small, large = material("Basic small ships"), material(
            "Basic large ships"
        )
        self.assertGreater(small, 0.0)
        self.assertGreater(large, small)
        self.assertEqual(material("Advanced small ships"), 0.0)
        self.assertEqual(material("Basic medium ships"), 0.0)
        self.assertEqual(material("Capital ships"), 0.0)
        # A ship in no rig's list gets none of the sized ones.
        self.assertEqual(material(None), 0.0)

    def test_either_medium_rig_counts_for_a_hull_in_both_lists(self):
        cases = (
            ("Basic", 0, ASSAH_SYSTEM_ID, "Assah"),
            ("Advanced", 0, HUOLA_SYSTEM_ID, "Huola"),
        )
        for size, type_id, system_id, system_name in cases:
            report_structure(
                system_id,
                system_name,
                f"{size} Medium Yard",
                AZBEL_TYPE_ID,
                rigs(
                    (
                        f"Standup M-Set {size} Medium Ship Manufacturing "
                        "Material Efficiency I",
                        type_id,
                    )
                ),
            )
            facility = planner.get_facility(system_name.lower())
            material = {
                category: facility.job_bonuses(
                    JobClass.SHIP_MANUFACTURING, category
                ).rig_me
                for category in (
                    "Medium ships",
                    "Basic small ships",
                    "Basic large ships",
                )
            }
            with self.subTest(size=size):
                self.assertGreater(material["Medium ships"], 0.0)
                self.assertEqual(material["Basic small ships"], 0.0)
                self.assertEqual(material["Basic large ships"], 0.0)

    def test_step_savings_are_recounted_when_a_sized_rig_yards_tax_changes(
        self,
    ):
        medium = (
            "Standup M-Set Basic Medium Ship Manufacturing Material "
            "Efficiency I"
        )
        yard = report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Medium Yard",
            AZBEL_TYPE_ID,
            rigs((medium, 0)),
            industry_facility_tax=0.01,
        )
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Bare Yard",
            AZBEL_TYPE_ID,
            industry_facility_tax=0.005,
        )
        payload = MagicMock(invention_skills=None)

        before = _step_savings_cache_key(payload, "assah", 10, 20)
        yard.industry_facility_tax = 0.02
        yard.save()

        self.assertNotEqual(
            _step_savings_cache_key(payload, "assah", 10, 20), before
        )

    def test_the_xl_ship_rig_counts_for_every_hull(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Big Yard",
            SOTIYO_TYPE_ID,
            rigs(XL_SHIP),
        )
        facility = planner.get_facility("assah")
        for category in (None, "Basic small ships", "Capital ships"):
            with self.subTest(category=category):
                self.assertGreater(
                    facility.job_bonuses(
                        JobClass.SHIP_MANUFACTURING, category
                    ).rig_me,
                    0.0,
                )

    def test_ships_get_the_rig_category_of_their_hull(self):
        cases = {
            (2001, 25, 6): "Basic small ships",  # frigate
            (2002, 324, 6): "Advanced small ships",  # assault frigate
            (2003, 26, 6): "Basic medium ships",  # cruiser
            (2004, 358, 6): "Advanced medium ships",  # heavy assault
            (2005, 958, 32): "Advanced medium ships",  # subsystem
            (2011, 963, 6): "Advanced medium ships",  # strategic cruiser
            (2006, 513, 6): "Basic large ships",  # freighter
            (2007, 900, 6): "Advanced large ships",  # marauder
            (2008, 547, 6): "Capital ships",  # carrier
            (2009, 4902, 6): "Medium ships",  # in both medium lists
            (2010, 30, 6): None,  # titan: only the XL rig
        }
        for (type_id, group_id, category_id), expected in cases.items():
            _type_in(type_id, group_id, category_id)
            with self.subTest(group_id=group_id):
                self.assertEqual(
                    classify_job(_recipe(type_id), root_type_id=1),
                    (JobClass.SHIP_MANUFACTURING, expected),
                )

    def test_thukker_gives_capital_parts_their_bonus_only(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Thukker Sotiyo",
            SOTIYO_TYPE_ID,
            rigs(XL_THUKKER),
        )
        facility = planner.get_facility("assah")
        component = facility.job_bonuses(JobClass.COMPONENT_MANUFACTURING)
        self.assertAlmostEqual(component.rig_me, 0.02 * 1.9)
        capital = facility.job_bonuses(
            JobClass.COMPONENT_MANUFACTURING, "Capital components"
        )
        self.assertAlmostEqual(capital.rig_me, 0.037 * 1.9)

    def test_products_get_their_narrow_category(self):
        cases = {
            # T2 construction component: the class's broad rigs only.
            (1001, 334, 17): (JobClass.COMPONENT_MANUFACTURING, None),
            (1002, 873, 17): (
                JobClass.COMPONENT_MANUFACTURING,
                "Capital components",
            ),
            (1003, 485, 6): (JobClass.SHIP_MANUFACTURING, "Capital ships"),
            (1004, 27, 6): (
                JobClass.SHIP_MANUFACTURING,
                "Basic large ships",
            ),
            (1005, 83, 8): (JobClass.EQUIPMENT_MANUFACTURING, "Ammunition"),
            (1006, 100, 18): (
                JobClass.EQUIPMENT_MANUFACTURING,
                "Drones and fighters",
            ),
            (1007, 53, 7): (JobClass.EQUIPMENT_MANUFACTURING, None),
        }
        for (type_id, group_id, category_id), expected in cases.items():
            _type_in(type_id, group_id, category_id)
            with self.subTest(group_id=group_id):
                self.assertEqual(
                    classify_job(_recipe(type_id), root_type_id=1), expected
                )


class InternalCostingTestCase(TestCase):
    """Costing that names no structure uses every reported location; the
    planner list and card only name public ones."""

    def setUp(self):
        super().setUp()
        report_structure(
            HUOLA_SYSTEM_ID,
            "Huola",
            "Alliance Refinery",
            TATARA_TYPE_ID,
            rigs(L_MONITOR_II),
            audience=EveLocation.AUDIENCE_ALLIANCE,
        )

    def test_an_alliance_refinery_sets_the_buyback_refine_rate(self):
        public_rate = get_facility_refine_rate("huola")
        with planner.internal_costing():
            internal_rate = get_facility_refine_rate("huola")
        self.assertGreater(internal_rate, public_rate)
        fill = fill_purchase("", facility_key="huola")
        self.assertAlmostEqual(fill.refine_rate, internal_rate)

    @patch("industry.helpers.facility_api.fetch_system_science_indices")
    @patch("industry.helpers.facility_api.fetch_system_cost_indices")
    def test_an_anonymous_planner_card_does_not_name_it(
        self, cost_indices, science_indices
    ):
        cost_indices.return_value = (0.05, 0.05)
        science_indices.return_value = (0.05, 0.05)
        response = Client().get(f"{BASE}/facilities/huola")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["structures"], [])
        self.assertEqual(body["reprocessing"]["structure_name"], "")
        self.assertNotIn("Alliance Refinery", response.content.decode())


class AssumedTaxTestCase(TestCase):
    def test_an_unset_tax_is_costed_with_the_default_and_labelled(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Untaxed Sotiyo",
            SOTIYO_TYPE_ID,
            rigs(XL_SHIP),
        )
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Taxed Tatara",
            TATARA_TYPE_ID,
            rigs(L_MONITOR_I),
            reprocessing_tax=0.04,
        )
        with patch(
            "industry.helpers.facility_api.fetch_system_cost_indices",
            return_value=(0.05, 0.05),
        ), patch(
            "industry.helpers.facility_api.fetch_system_science_indices",
            return_value=(0.05, 0.05),
        ):
            body = Client().get(f"{BASE}/facilities/assah").json()
        self.assertEqual(body["facility_tax"], 0.0075)
        self.assertTrue(body["facility_tax_assumed"])
        self.assertEqual(body["reprocessing"]["facility_tax"], 0.04)
        self.assertFalse(body["reprocessing"]["facility_tax_assumed"])


def _probe_hull(type_id: int) -> EveType:
    """A buildable battleship: one blueprint of 1,000 Tritanium."""
    ship, _ = EveCategory.objects.get_or_create(
        id=6, defaults={"name": "Ship", "published": True}
    )
    battleship, _ = EveGroup.objects.get_or_create(
        id=27,
        defaults={
            "name": "Battleship",
            "published": True,
            "eve_category": ship,
        },
    )
    material, _ = EveCategory.objects.get_or_create(
        id=4, defaults={"name": "Material", "published": True}
    )
    mineral, _ = EveGroup.objects.get_or_create(
        id=18,
        defaults={
            "name": "Mineral",
            "published": True,
            "eve_category": material,
        },
    )
    EveIndustryActivity.objects.get_or_create(
        id=1, defaults={"name": "Manufacturing", "description": "m"}
    )
    trit, created = EveType.objects.get_or_create(
        id=34,
        defaults={
            "name": "Tritanium",
            "published": True,
            "eve_group": mineral,
        },
    )
    if created:
        EveMarketPrice.objects.create(
            eve_type=trit, adjusted_price=5.0, average_price=6.0
        )
    hull = EveType.objects.create(
        id=type_id,
        name=f"Probe Hull {type_id}",
        published=True,
        eve_group=battleship,
    )
    blueprint = EveType.objects.create(
        id=type_id + 1,
        name=f"Probe Hull {type_id} Blueprint",
        published=True,
        eve_group=mineral,
    )
    EveIndustryActivityProduct.objects.create(
        eve_type=blueprint, activity_id=1, product_eve_type=hull, quantity=1
    )
    EveIndustryActivityDuration.objects.create(
        eve_type=blueprint, activity_id=1, time=18000
    )
    EveIndustryActivityMaterial.objects.create(
        eve_type=blueprint,
        activity_id=1,
        material_eve_type=trit,
        quantity=1000,
    )
    return hull


def _facility_queries(captured) -> dict:
    """How often facilities were read: the planner's location reads select
    only the fit fields (`.only`), unlike other location lookups (pricing
    baselines, the order's location)."""
    sql = [q["sql"].lower() for q in captured.captured_queries]
    return {
        "locations": sum(
            '"eveonline_evelocation"."fitting"' in q
            and '"eveonline_evelocation"."short_name"' not in q
            for q in sql
        ),
        "cost_bonuses": sum(
            "industry_industrysystemcostbonus" in q for q in sql
        ),
    }


@override_settings(PLANNER_FACILITY_CACHE_SECONDS=60)
@patch(
    "industry.helpers.build_planner.resolve_cost_indices",
    return_value=(0.05, 0.04, AMAMAKE_SYSTEM_ID),
)
class FacilityCacheTestCase(TestCase):
    """A facility is built once per key, however many times costing reads
    it."""

    def setUp(self):
        super().setUp()
        planner.clear_facility_cache()
        self.addCleanup(planner.clear_facility_cache)
        report_structure(
            AMAMAKE_SYSTEM_ID,
            "Amamake",
            "Police Weapons Facility",
            SOTIYO_TYPE_ID,
            rigs(XL_SHIP, XL_THUKKER),
        )
        self.tatara = report_structure(
            AMAMAKE_SYSTEM_ID,
            "Amamake",
            "Reactions & Reprocessing",
            TATARA_TYPE_ID,
            rigs(L_REACTOR_II, L_MONITOR_II),
        )
        self.hulls = [
            _probe_hull(type_id) for type_id in (900300, 900310, 900320)
        ]

    def _plan(self):
        return Client().post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hulls[0].id,
                "quantity": 2,
                "facility_key": "amamake",
                "compressed": True,
            },
            content_type="application/json",
        )

    def test_post_plan_builds_the_facility_once(self, indices):
        with CaptureQueriesContext(connection) as first:
            response = self._plan()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            _facility_queries(first), {"locations": 1, "cost_bonuses": 1}
        )
        with CaptureQueriesContext(connection) as second:
            self.assertEqual(self._plan().status_code, 200)
        self.assertEqual(
            _facility_queries(second), {"locations": 0, "cost_bonuses": 0}
        )

    def test_order_profit_summary_builds_the_facility_once(self, indices):
        character = EveCharacter.objects.create(
            character_id=2122000001, character_name="Buyer", user=self.user
        )
        needed = (timezone.now() + timedelta(days=7)).date()
        order = create_industry_order(
            needed_by=needed, character=character, location=self.tatara
        )
        for hull in self.hulls:
            IndustryOrderItem.objects.create(
                order=order, eve_type=hull, quantity=2
            )
        with CaptureQueriesContext(connection) as captured:
            summary = build_orders_profit_summary(facility_key="amamake")
        self.assertEqual(len(summary.rows), 3)
        self.assertTrue(all(row.cost_per > 0 for row in summary.rows))
        self.assertEqual(
            _facility_queries(captured), {"locations": 1, "cost_bonuses": 1}
        )

    def test_saving_a_location_clears_the_cache(self, indices):
        before = get_facility_reprocessing("amamake")
        self.assertEqual(before.rig_tier, "T2")
        self.tatara.fitting = rigs(L_REACTOR_II, L_MONITOR_I)
        self.tatara.save()
        self.assertEqual(get_facility_reprocessing("amamake").rig_tier, "T1")
        IndustrySystemCostBonus.objects.update_or_create(
            solar_system_id=AMAMAKE_SYSTEM_ID,
            defaults={"system_cost_bonus": -0.25},
        )
        self.assertEqual(
            planner.get_facility("amamake").system_cost_bonus, -0.25
        )


def _rig_texts(key):
    return {
        rig["name"]: rig["effects"]
        for structure in facility_summary(key)["structures"]
        for rig in structure["rigs"]
    }


class RigTextTestCase(TestCase):
    """Each rig's text in the facility list is what that rig gives."""

    def test_each_rig_shows_its_own_bonus(self):
        material = (
            "Standup M-Set Equipment Manufacturing Material Efficiency I"
        )
        faster = "Standup M-Set Equipment Manufacturing Time Efficiency II"
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Yard",
            RAITARU_TYPE_ID,
            rigs((material, 0), (faster, 0)),
        )
        texts = _rig_texts("assah")
        self.assertEqual(
            texts[material], ["Module, ammo and drone manufacturing ME +3.8%"]
        )
        self.assertEqual(
            texts[faster], ["Module, ammo and drone manufacturing TE +45.6%"]
        )

    def test_a_thukker_rig_shows_both_of_its_bonuses(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Thukker Sotiyo",
            SOTIYO_TYPE_ID,
            rigs(XL_THUKKER),
        )
        self.assertEqual(
            _rig_texts("assah")[XL_THUKKER[0]],
            [
                "Capital components ME +7%",
                "Capital components TE +38%",
                "Component manufacturing ME +3.8%",
                "Component manufacturing TE +38%",
            ],
        )

    def test_only_the_reprocessing_rig_in_use_shows_the_yield(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Refinery",
            TATARA_TYPE_ID,
            rigs((L_MONITOR_I[0], 0), (L_MONITOR_II[0], 0)),
        )
        texts = _rig_texts("assah")
        self.assertEqual(
            texts[L_MONITOR_I[0]], ["Not used for the planner's refine yield"]
        )
        self.assertIn("Facility base yield", texts[L_MONITOR_II[0]][0])

    def test_a_thukker_rig_is_in_use_if_either_of_its_jobs_runs_there(self):
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Thukker Sotiyo",
            SOTIYO_TYPE_ID,
            rigs(XL_THUKKER),
        )
        report_structure(
            ASSAH_SYSTEM_ID,
            "Assah",
            "Thukker Azbel",
            AZBEL_TYPE_ID,
            rigs(L_THUKKER_ADV),
        )
        texts = _rig_texts("assah")[L_THUKKER_ADV[0]]
        self.assertTrue(texts[0].startswith("Advanced capital components"))
        # Advanced components themselves run in the Sotiyo.
        self.assertFalse(
            [t for t in texts if t.startswith("Component manufacturing")]
        )
