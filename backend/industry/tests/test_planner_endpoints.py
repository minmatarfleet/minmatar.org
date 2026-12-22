"""Tests for industry planner API endpoints."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, SimpleTestCase, TestCase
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

from eveonline.models import EveCharacter, EveCharacterSkill, EveLocation
from freight.models import EveFreightRoute
from industry.endpoints.planner.post_plan import _step_savings_cache_key
from industry.endpoints.planner.schemas import PlanRequestSchema
from industry.helpers.facility_api import normalize_me_te
from industry.helpers.facility_profiles import (
    AMAMAKE_SYSTEM_ID,
    AUNER_SYSTEM_ID,
    BASGERIN_SYSTEM_ID,
    GUKARLA_SYSTEM_ID,
    HUOLA_SYSTEM_ID,
    RESBROKO_SYSTEM_ID,
)
from industry.helpers.reprocessing_skills import (
    SKILL_COHERENT_ORE_PROCESSING,
    SKILL_REPROCESSING,
    SKILL_REPROCESSING_EFFICIENCY,
    SKILL_SIMPLE_ORE_PROCESSING,
    SKILL_UBIQUITOUS_MOON_ORE_PROCESSING,
)
from industry.models import IndustryLoyaltyPoint, IndustryLpStoreOffer
from industry.tests.facility_fixtures import ReportedFreeportsMixin
from market.models import EveMarketItemLocationPrice
from app.testing import make_token

BASE = "/api/industry/planner"


class PlannerFacilitiesEndpointTestCase(ReportedFreeportsMixin, TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="planner", password="x")
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.user)}"}

    def test_facilities_public_without_auth(self):
        response = self.client.get(f"{BASE}/facilities")
        self.assertEqual(response.status_code, 200)
        keys = {row["key"] for row in response.json()}
        self.assertEqual(
            keys,
            {"amamake", "auner", "basgerin", "gukarla", "huola", "resbroko"},
        )

    def test_facilities_list_contains_amamake_and_basgerin(self):
        response = self.client.get(f"{BASE}/facilities", **self.auth)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        keys = {row["key"] for row in data}
        self.assertEqual(
            keys,
            {"amamake", "auner", "basgerin", "gukarla", "huola", "resbroko"},
        )
        amamake = next(r for r in data if r["key"] == "amamake")
        self.assertEqual(amamake["system_id"], AMAMAKE_SYSTEM_ID)
        self.assertEqual(amamake["system_cost_bonus"], -0.5)
        self.assertIn(
            "Reprocessing Monitor II", amamake["reprocessing"]["rig_name"]
        )
        self.assertEqual(amamake["reprocessing"]["rig_type_id"], 46640)
        self.assertEqual(amamake["reprocessing"]["structure_type_id"], 35836)
        self.assertTrue(amamake["reprocessing"]["effects"])
        expected_refine = (53.0 * 1.06 * 1.055 / 100.0) * 1.15 * 1.10 * 1.10
        self.assertAlmostEqual(
            amamake["reprocessing"]["refine_rate"], expected_refine, places=6
        )
        self.assertAlmostEqual(amamake["reprocessing"]["facility_tax"], 0.025)
        kinds = {s["kind"] for s in amamake["structures"]}
        self.assertEqual(kinds, {"sotiyo", "tatara"})
        sotiyo = next(
            s for s in amamake["structures"] if s["kind"] == "sotiyo"
        )
        self.assertEqual(sotiyo["type_id"], 35827)
        self.assertTrue(sotiyo["effects"])
        rig_ids = {r["type_id"] for r in sotiyo["rigs"]}
        self.assertIn(37180, rig_ids)  # XL Ship Manufacturing Efficiency I
        self.assertIn(45548, rig_ids)  # XL Thukker Component Efficiency
        self.assertIn(37183, rig_ids)  # XL Laboratory Optimization I
        tatara = next(
            s for s in amamake["structures"] if s["kind"] == "tatara"
        )
        self.assertEqual(tatara["type_id"], 35836)
        tatara_rig_ids = {r["type_id"] for r in tatara["rigs"]}
        self.assertIn(46497, tatara_rig_ids)  # L Reactor Efficiency II
        self.assertIn(46640, tatara_rig_ids)  # L Reprocessing Monitor II
        basgerin = next(r for r in data if r["key"] == "basgerin")
        self.assertEqual(basgerin["system_id"], BASGERIN_SYSTEM_ID)
        self.assertEqual(basgerin["system_cost_bonus"], 0.0)
        self.assertAlmostEqual(
            basgerin["reprocessing"]["refine_rate"], expected_refine, places=6
        )
        self.assertAlmostEqual(basgerin["reprocessing"]["facility_tax"], 0.025)
        auner = next(r for r in data if r["key"] == "auner")
        self.assertEqual(auner["system_id"], AUNER_SYSTEM_ID)
        self.assertEqual(auner["system_cost_bonus"], 0.0)
        self.assertEqual(auner["facility_tax"], 0.01)
        self.assertAlmostEqual(
            auner["reprocessing"]["refine_rate"], expected_refine, places=6
        )
        self.assertAlmostEqual(auner["reprocessing"]["facility_tax"], 0.03)
        self.assertIn("Guru Forge", auner["structures"][0]["name"])
        huola = next(r for r in data if r["key"] == "huola")
        self.assertEqual(huola["system_id"], HUOLA_SYSTEM_ID)
        self.assertEqual(huola["system_name"], "Huola")
        self.assertEqual(
            huola["system_cost_bonus"], amamake["system_cost_bonus"]
        )
        self.assertEqual(huola["facility_tax"], amamake["facility_tax"])
        self.assertEqual(
            huola["reprocessing"]["refine_rate"],
            amamake["reprocessing"]["refine_rate"],
        )
        self.assertEqual(
            huola["reprocessing"]["facility_tax"],
            amamake["reprocessing"]["facility_tax"],
        )
        self.assertEqual(
            [s["kind"] for s in huola["structures"]],
            [s["kind"] for s in amamake["structures"]],
        )
        for huola_structure, amamake_structure in zip(
            huola["structures"], amamake["structures"]
        ):
            self.assertEqual(
                huola_structure["type_id"], amamake_structure["type_id"]
            )
            self.assertEqual(
                [rig["type_id"] for rig in huola_structure["rigs"]],
                [rig["type_id"] for rig in amamake_structure["rigs"]],
            )
        self.assertIn("Industry Park", huola["structures"][0]["name"])

    def test_hydra_freeports_gukarla_and_resbroko(self):
        response = self.client.get(f"{BASE}/facilities", **self.auth)
        self.assertEqual(response.status_code, 200)
        data = {row["key"]: row for row in response.json()}

        expected_systems = {
            "gukarla": GUKARLA_SYSTEM_ID,
            "resbroko": RESBROKO_SYSTEM_ID,
        }
        for key, system_id in expected_systems.items():
            park = data[key]
            self.assertEqual(park["system_id"], system_id)
            # Both Hydra freeports are FW-upgraded (-50% facility pricing),
            # with Amamake/Basgerin corp taxes.
            self.assertEqual(park["system_cost_bonus"], -0.5)
            self.assertAlmostEqual(park["facility_tax"], 0.0075)

            # Azbel manufacturing + two Athanor refineries (reactions + reprocessing).
            kinds = [s["kind"] for s in park["structures"]]
            self.assertEqual(kinds, ["azbel", "athanor", "athanor"])
            azbel = park["structures"][0]
            self.assertEqual(azbel["type_id"], 35826)
            azbel_rig_ids = {r["type_id"] for r in azbel["rigs"]}
            self.assertEqual(azbel_rig_ids, {37173, 43718, 45641})

            reactions = park["structures"][1]
            self.assertEqual(reactions["type_id"], 35835)
            self.assertEqual(
                {r["type_id"] for r in reactions["rigs"]},
                {46494, 46486, 46490},
            )

            # Athanor grading-processor reprocessing (weaker than the Tatara).
            self.assertEqual(park["reprocessing"]["structure_type_id"], 35835)
            self.assertEqual(park["reprocessing"]["rig_type_id"], 46633)
            expected_refine = (51.0 * 1.06 * 1.02 / 100.0) * 1.15 * 1.10 * 1.10
            self.assertAlmostEqual(
                park["reprocessing"]["refine_rate"], expected_refine, places=6
            )
            self.assertAlmostEqual(park["reprocessing"]["facility_tax"], 0.025)

    @patch("industry.helpers.facility_api.fetch_system_science_indices")
    @patch("industry.helpers.facility_api.fetch_system_cost_indices")
    def test_facility_detail_includes_live_indexes(
        self, fetch_indices, fetch_science
    ):
        fetch_indices.return_value = (0.1238, 0.1155)
        fetch_science.return_value = (0.1068, 0.0955)
        response = self.client.get(f"{BASE}/facilities/amamake", **self.auth)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["indices_from_esi"])
        self.assertAlmostEqual(data["cost_indices"]["manufacturing"], 0.1238)
        self.assertAlmostEqual(data["cost_indices"]["reaction"], 0.1155)
        self.assertAlmostEqual(data["cost_indices"]["invention"], 0.1068)
        self.assertAlmostEqual(data["cost_indices"]["copying"], 0.0955)
        self.assertEqual(
            {jc["job_class"] for jc in data["job_classes"]},
            {
                "ship_manufacturing",
                "component_manufacturing",
                "reaction",
                "equipment_manufacturing",
                "science",
            },
        )
        science = next(
            jc for jc in data["job_classes"] if jc["job_class"] == "science"
        )
        # Sotiyo -30% time, XL Laboratory Optimization I -20% x 1.9 lowsec.
        self.assertAlmostEqual(science["role_te"], 0.30)
        self.assertAlmostEqual(science["rig_te"], 0.38)
        self.assertEqual(science["rig_type_id"], 37183)
        # Hull -5% and rig -10% x 1.9 stack: 1 - 0.95 x 0.81.
        self.assertAlmostEqual(science["structure_isk_bonus"], 0.2305)
        equipment = next(
            jc
            for jc in data["job_classes"]
            if jc["job_class"] == "equipment_manufacturing"
        )
        self.assertAlmostEqual(equipment["rig_me"], 0.0)
        self.assertAlmostEqual(equipment["role_me"], 0.01)
        ship = next(
            jc
            for jc in data["job_classes"]
            if jc["job_class"] == "ship_manufacturing"
        )
        self.assertEqual(ship["structure_type_id"], 35827)
        self.assertEqual(ship["rig_type_id"], 37180)
        self.assertTrue(ship["effects"])
        fetch_indices.assert_called_once_with(AMAMAKE_SYSTEM_ID)

    def test_facility_detail_unknown_404(self):
        response = self.client.get(f"{BASE}/facilities/jita", **self.auth)
        self.assertEqual(response.status_code, 404)


class PlannerSystemEndpointTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="sysuser", password="x")
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.user)}"}

    @patch("industry.helpers.facility_api.fetch_system_cost_indices")
    def test_system_amamake_resolves_facility(self, fetch_indices):
        fetch_indices.return_value = (0.1, 0.2)
        response = self.client.get(
            f"{BASE}/systems/{AMAMAKE_SYSTEM_ID}", **self.auth
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["facility_key"], "amamake")
        self.assertIsNotNone(data["facility"])
        self.assertEqual(data["facility"]["key"], "amamake")
        fetch_indices.assert_called_once_with(AMAMAKE_SYSTEM_ID)

    @patch("industry.helpers.facility_api.fetch_system_cost_indices")
    def test_system_unknown_has_null_facility(self, fetch_indices):
        fetch_indices.return_value = (0.05, 0.06)
        response = self.client.get(f"{BASE}/systems/30000142", **self.auth)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIsNone(data["facility_key"])
        self.assertIsNone(data["facility"])
        self.assertAlmostEqual(data["cost_indices"]["manufacturing"], 0.05)


class PlanProbeMixin:
    """A hull built from 1,000 Tritanium."""

    def setUp(self):
        super().setUp()
        self.client = Client()
        self.user = User.objects.create_user(username="planuser", password="x")
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.user)}"}

        cat, _ = EveCategory.objects.get_or_create(
            id=6, defaults={"name": "Ship", "published": True}
        )
        group, _ = EveGroup.objects.get_or_create(
            id=27,
            defaults={
                "name": "Battleship",
                "published": True,
                "eve_category": cat,
            },
        )
        mineral_cat, _ = EveCategory.objects.get_or_create(
            id=4, defaults={"name": "Material", "published": True}
        )
        mineral_group, _ = EveGroup.objects.get_or_create(
            id=18,
            defaults={
                "name": "Mineral",
                "published": True,
                "eve_category": mineral_cat,
            },
        )
        EveIndustryActivity.objects.get_or_create(
            id=1, defaults={"name": "Manufacturing", "description": "m"}
        )
        self.trit = EveType.objects.create(
            id=34, name="Tritanium", published=True, eve_group=mineral_group
        )
        self.hull = EveType.objects.create(
            id=900200, name="Plan Probe Hull", published=True, eve_group=group
        )
        bp = EveType.objects.create(
            id=900201,
            name="Plan Probe Hull Blueprint",
            published=True,
            eve_group=mineral_group,
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=bp,
            activity_id=1,
            product_eve_type=self.hull,
            quantity=1,
        )
        EveIndustryActivityDuration.objects.create(
            eve_type=bp, activity_id=1, time=18000
        )
        EveIndustryActivityMaterial.objects.create(
            eve_type=bp,
            activity_id=1,
            material_eve_type=self.trit,
            quantity=1000,
        )
        EveMarketPrice.objects.create(
            eve_type=self.trit, adjusted_price=5.0, average_price=6.0
        )


class PlannerPlanEndpointTestCase(PlanProbeMixin, TestCase):
    def test_plan_public_without_auth_uses_max_skills(self):
        with patch(
            "industry.helpers.build_planner.resolve_cost_indices"
        ) as resolve_indices:
            resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
            response = self.client.post(
                f"{BASE}/plans",
                data={
                    "product_type_id": self.hull.id,
                    "quantity": 1,
                    "blueprint_me": 0,
                    "blueprint_te": 0,
                    "facility_key": "amamake",
                    "compressed": True,
                },
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200, response.content)
        ore = response.json()["compressed_ore"]
        self.assertEqual(ore["refine_rate_source"], "facility_default")
        self.assertIsNone(ore["character_skills"])

    def test_plan_character_id_requires_auth(self):
        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "character_id": 2122999001,
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_returns_jobs_and_leaf_prices(self, resolve_indices):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 2,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data["product"]["quantity"], 2)
        self.assertEqual(data["facility"], "amamake")
        self.assertTrue(data["indices_from_esi"])
        self.assertGreaterEqual(len(data["jobs"]), 1)
        leaf = next(m for m in data["leaf_materials"] if m["type_id"] == 34)
        self.assertEqual(leaf["average_price"], 6.0)
        self.assertGreater(leaf["estimated_buy_isk"], 0)
        self.assertGreater(data["estimated_materials_buy_isk"], 0)
        breakdown = data["cost_breakdown"]
        self.assertIsNotNone(breakdown)
        self.assertIn("materials_jita_sell_isk", breakdown)
        self.assertIn("grand_total_isk", breakdown)
        self.assertIn("per_unit_isk", breakdown)
        self.assertEqual(breakdown["output_quantity"], 2)
        self.assertAlmostEqual(
            breakdown["per_unit_isk"],
            breakdown["grand_total_isk"] / 2,
        )
        self.assertGreaterEqual(
            breakdown["grand_total_isk"], breakdown["total_job_costs_isk"]
        )
        line_keys = {row["key"] for row in breakdown["line_items"]}
        self.assertIn("materials_jita_sell", line_keys)
        self.assertIn("facility_tax", line_keys)
        self.assertIn("scc_tax", line_keys)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_max_runs_per_job_rounds_each_copy(
        self, resolve_indices
    ):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        body = {
            "product_type_id": self.hull.id,
            "quantity": 25,
            "blueprint_me": 0,
            "blueprint_te": 0,
            "facility_key": "amamake",
            "compressed": False,
        }
        one = self.client.post(
            f"{BASE}/plans",
            data=body,
            content_type="application/json",
            **self.auth,
        )
        split = self.client.post(
            f"{BASE}/plans",
            data={**body, "max_runs_per_job": 10},
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(one.status_code, 200, one.content)
        self.assertEqual(split.status_code, 200, split.content)
        one_job = next(
            job
            for job in one.json()["jobs"]
            if job["product_type_id"] == self.hull.id
        )
        split_job = next(
            job
            for job in split.json()["jobs"]
            if job["product_type_id"] == self.hull.id
        )
        self.assertEqual(one_job["job_count"], 1)
        self.assertEqual(one_job["runs_per_job"], 25)
        self.assertEqual(one_job["remainder_runs"], 0)
        self.assertEqual(one_job["runs"], 25)
        self.assertEqual(split_job["runs"], 25)
        self.assertEqual(split_job["job_count"], 3)
        self.assertEqual(split_job["runs_per_job"], 10)
        self.assertEqual(split_job["remainder_runs"], 5)
        one_trit = next(
            line["quantity"]
            for line in one_job["materials"]
            if line["type_id"] == 34
        )
        split_trit = next(
            line["quantity"]
            for line in split_job["materials"]
            if line["type_id"] == 34
        )
        self.assertGreaterEqual(split_trit, one_trit)

        rejected = self.client.post(
            f"{BASE}/plans",
            data={**body, "max_runs_per_job": 0},
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(rejected.status_code, 400)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_omitted_me_te_defaults_to_10_20(self, resolve_indices):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "facility_key": "amamake",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertAlmostEqual(data["blueprint_me"], 0.10)
        self.assertAlmostEqual(data["blueprint_te"], 0.20)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_navy_hull_omitted_me_te_defaults_to_0(
        self, resolve_indices
    ):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        navy = EveType.objects.create(
            id=900210,
            name="Plan Probe Navy Issue",
            published=True,
            eve_group=self.hull.eve_group,
        )
        bp = EveType.objects.create(
            id=900211,
            name="Plan Probe Navy Issue Blueprint",
            published=True,
            eve_group=self.trit.eve_group,
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=bp,
            activity_id=1,
            product_eve_type=navy,
            quantity=1,
        )
        EveIndustryActivityDuration.objects.create(
            eve_type=bp, activity_id=1, time=18000
        )
        EveIndustryActivityMaterial.objects.create(
            eve_type=bp,
            activity_id=1,
            material_eve_type=self.trit,
            quantity=1000,
        )
        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": navy.id,
                "quantity": 1,
                "facility_key": "amamake",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertAlmostEqual(data["blueprint_me"], 0.0)
        self.assertAlmostEqual(data["blueprint_te"], 0.0)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    @patch("industry.helpers.loyalty_store.sync_loyalty_store_offers")
    def test_post_plan_navy_isk_per_lp_adds_bpc_cost(
        self, sync_offers, resolve_indices
    ):
        """Seeded pure LP+ISK offer; plan must not call ESI sync when cached."""
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        navy = EveType.objects.create(
            id=900230,
            name="Plan Stabber Fleet Issue",
            published=True,
            eve_group=self.hull.eve_group,
        )
        bp = EveType.objects.create(
            id=900231,
            name="Plan Stabber Fleet Issue Blueprint",
            published=True,
            eve_group=self.trit.eve_group,
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=bp,
            activity_id=1,
            product_eve_type=navy,
            quantity=1,
        )
        EveIndustryActivityDuration.objects.create(
            eve_type=bp, activity_id=1, time=18000
        )
        EveIndustryActivityMaterial.objects.create(
            eve_type=bp,
            activity_id=1,
            material_eve_type=self.trit,
            quantity=1000,
        )
        IndustryLpStoreOffer.objects.create(
            offer_id=16343,
            corporation_id=1000182,
            type_id=bp.id,
            lp_cost=100_000,
            isk_cost=20_000_000,
            quantity=1,
        )
        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": navy.id,
                "quantity": 2,
                "facility_key": "amamake",
                "isk_per_lp": 800,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        sync_offers.assert_not_called()
        data = response.json()
        self.assertIsNotNone(data["navy_bpc"])
        self.assertEqual(data["navy_bpc"]["packs"], 2)
        self.assertEqual(data["navy_bpc"]["total_isk"], 200_000_000)
        self.assertEqual(data["cost_breakdown"]["navy_bpc_isk"], 200_000_000)
        line_keys = {
            row["key"] for row in data["cost_breakdown"]["line_items"]
        }
        self.assertIn("navy_bpc_lp", line_keys)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_navy_without_isk_per_lp_uses_loyalty_point_default(
        self, resolve_indices
    ):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        navy = EveType.objects.create(
            id=900240,
            name="Plan Scythe Fleet Issue",
            published=True,
            eve_group=self.hull.eve_group,
        )
        bp = EveType.objects.create(
            id=900241,
            name="Plan Scythe Fleet Issue Blueprint",
            published=True,
            eve_group=self.trit.eve_group,
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=bp,
            activity_id=1,
            product_eve_type=navy,
            quantity=1,
        )
        EveIndustryActivityDuration.objects.create(
            eve_type=bp, activity_id=1, time=18000
        )
        EveIndustryActivityMaterial.objects.create(
            eve_type=bp,
            activity_id=1,
            material_eve_type=self.trit,
            quantity=1000,
        )
        IndustryLpStoreOffer.objects.create(
            offer_id=16344,
            corporation_id=1000182,
            type_id=bp.id,
            lp_cost=100_000,
            isk_cost=20_000_000,
            quantity=1,
        )
        IndustryLoyaltyPoint.objects.update_or_create(
            corporation_id=1000182,
            defaults={
                "name": "Tribal Liberation Force",
                "default_isk_per_lp": 800,
                "is_active": True,
            },
        )
        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": navy.id,
                "quantity": 1,
                "facility_key": "amamake",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertIsNotNone(data.get("navy_bpc"))
        self.assertEqual(data["navy_bpc"]["isk_per_lp"], 800.0)
        self.assertEqual(data["navy_bpc"]["total_isk"], 100_000_000)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_explicit_me_te_overrides_navy_default(
        self, resolve_indices
    ):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        navy = EveType.objects.create(
            id=900220,
            name="Plan Probe Fleet Issue",
            published=True,
            eve_group=self.hull.eve_group,
        )
        bp = EveType.objects.create(
            id=900221,
            name="Plan Probe Fleet Issue Blueprint",
            published=True,
            eve_group=self.trit.eve_group,
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=bp,
            activity_id=1,
            product_eve_type=navy,
            quantity=1,
        )
        EveIndustryActivityDuration.objects.create(
            eve_type=bp, activity_id=1, time=18000
        )
        EveIndustryActivityMaterial.objects.create(
            eve_type=bp,
            activity_id=1,
            material_eve_type=self.trit,
            quantity=1000,
        )
        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": navy.id,
                "quantity": 1,
                "blueprint_me": 5,
                "blueprint_te": 10,
                "facility_key": "amamake",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertAlmostEqual(data["blueprint_me"], 0.05)
        self.assertAlmostEqual(data["blueprint_te"], 0.10)

    def test_post_plan_unknown_product_400(self):
        response = self.client.post(
            f"{BASE}/plans",
            data={"product_type_id": 999999001, "quantity": 1},
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 400)

    def test_post_plan_unknown_facility_400(self):
        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "facility_key": "jita",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 400)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_compressed_with_character_skills(self, resolve_indices):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        char = EveCharacter.objects.create(
            character_id=2122999001,
            character_name="Plan Char",
            user=self.user,
        )
        for sid, level, name in (
            (SKILL_REPROCESSING, 5, "Reprocessing"),
            (SKILL_REPROCESSING_EFFICIENCY, 5, "Reprocessing Efficiency"),
            (SKILL_SIMPLE_ORE_PROCESSING, 4, "Simple Ore Processing"),
            (SKILL_COHERENT_ORE_PROCESSING, 5, "Coherent Ore Processing"),
            (
                SKILL_UBIQUITOUS_MOON_ORE_PROCESSING,
                5,
                "Ubiquitous Moon Ore Processing",
            ),
        ):
            EveCharacterSkill.objects.create(
                character=char,
                skill_id=sid,
                skill_name=name,
                skill_points=level * 1000,
                skill_level=level,
            )

        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
                "compressed": True,
                "character_id": char.character_id,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertIn("materials_tsv", data)
        # EVE Multibuy: "Name Quantity" (no header row)
        self.assertNotIn("name\tquantity", data["materials_tsv"])
        self.assertRegex(data["materials_tsv"], r".+ \d+")
        ore = data["compressed_ore"]
        self.assertIsNotNone(ore)
        self.assertEqual(ore["refine_rate_source"], "character")
        self.assertEqual(ore["character_skills"]["ore_processing_level"], 4)
        self.assertEqual(
            ore["character_skills"]["simple_ore_processing_level"], 4
        )
        self.assertEqual(
            ore["character_skills"]["ubiquitous_moon_ore_processing_level"], 5
        )
        yields = {row["ore_name"]: row for row in ore["ore_yields"]}
        self.assertEqual(yields["Veldspar"]["skill_level"], 4)
        self.assertEqual(yields["Plagioclase"]["skill_level"], 4)
        self.assertEqual(yields["Zeolites"]["skill_level"], 5)
        self.assertEqual(
            yields["Veldspar"]["skill_name"], "Simple Ore Processing"
        )
        self.assertEqual(
            yields["Zeolites"]["skill_name"], "Ubiquitous Moon Ore Processing"
        )
        self.assertEqual(
            ore["compression_covered"],
            [
                "Heavy Water",
                "Liquid Ozone",
                "Mexallon",
                "Pyerite",
                "Strontium Clathrates",
                "Tritanium",
            ],
        )
        self.assertNotIn("name\tquantity", ore["materials_tsv"])
        self.assertRegex(ore["materials_tsv"], r".+ \d+")

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_refine_override(self, resolve_indices):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
                "compressed": True,
                "refine_rate": 0.80,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        ore = response.json()["compressed_ore"]
        self.assertEqual(ore["refine_rate_source"], "override")
        self.assertAlmostEqual(ore["refine_rate"], 0.80)
        self.assertEqual(
            ore["compression_covered"],
            [
                "Heavy Water",
                "Liquid Ozone",
                "Mexallon",
                "Pyerite",
                "Strontium Clathrates",
                "Tritanium",
            ],
        )

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_exclude_type_ids(self, resolve_indices):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        # Build a mini tree: hull needs an intermediate with its own recipe.
        cat, _ = EveCategory.objects.get_or_create(
            id=17, defaults={"name": "Commodity", "published": True}
        )
        group, _ = EveGroup.objects.get_or_create(
            id=334,
            defaults={
                "name": "Construction Components",
                "published": True,
                "eve_category": cat,
            },
        )
        adv = EveType.objects.create(
            id=900210, name="Plan Adv", published=True, eve_group=group
        )
        bp_adv = EveType.objects.create(
            id=900211,
            name="Plan Adv Blueprint",
            published=True,
            eve_group=group,
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=bp_adv,
            activity_id=1,
            product_eve_type=adv,
            quantity=1,
        )
        EveIndustryActivityDuration.objects.create(
            eve_type=bp_adv, activity_id=1, time=1000
        )
        EveIndustryActivityMaterial.objects.create(
            eve_type=bp_adv,
            activity_id=1,
            material_eve_type=self.trit,
            quantity=50,
        )
        # Hull recipe already uses trit; add adv requirement via new material line
        EveIndustryActivityMaterial.objects.create(
            eve_type=EveType.objects.get(id=900201),
            activity_id=1,
            material_eve_type=adv,
            quantity=1,
        )

        full = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(full.status_code, 200, full.content)
        full_jobs = {j["product_type_id"] for j in full.json()["jobs"]}
        self.assertIn(adv.id, full_jobs)

        trimmed = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
                "exclude_type_ids": [adv.id],
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(trimmed.status_code, 200, trimmed.content)
        data = trimmed.json()
        trimmed_jobs = {j["product_type_id"] for j in data["jobs"]}
        self.assertNotIn(adv.id, trimmed_jobs)
        leaf_ids = {m["type_id"] for m in data["leaf_materials"]}
        self.assertIn(adv.id, leaf_ids)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_step_savings_cover_bought_steps(self, resolve_indices):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        cache.clear()
        cat, _ = EveCategory.objects.get_or_create(
            id=17, defaults={"name": "Commodity", "published": True}
        )
        group, _ = EveGroup.objects.get_or_create(
            id=334,
            defaults={
                "name": "Construction Components",
                "published": True,
                "eve_category": cat,
            },
        )
        adv = EveType.objects.create(
            id=900220, name="Saving Adv", published=True, eve_group=group
        )
        bp_adv = EveType.objects.create(
            id=900221,
            name="Saving Adv Blueprint",
            published=True,
            eve_group=group,
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=bp_adv, activity_id=1, product_eve_type=adv, quantity=1
        )
        EveIndustryActivityDuration.objects.create(
            eve_type=bp_adv, activity_id=1, time=1000
        )
        EveIndustryActivityMaterial.objects.create(
            eve_type=bp_adv,
            activity_id=1,
            material_eve_type=self.trit,
            quantity=50,
        )
        EveIndustryActivityMaterial.objects.create(
            eve_type=EveType.objects.get(id=900201),
            activity_id=1,
            material_eve_type=adv,
            quantity=3,
        )
        EveMarketPrice.objects.create(
            eve_type=adv, adjusted_price=900.0, average_price=1_000.0
        )

        def savings(exclude):
            response = self.client.post(
                f"{BASE}/plans",
                data={
                    "product_type_id": self.hull.id,
                    "quantity": 1,
                    "blueprint_me": 0,
                    "blueprint_te": 0,
                    "facility_key": "amamake",
                    "exclude_type_ids": exclude,
                },
                content_type="application/json",
                **self.auth,
            )
            self.assertEqual(response.status_code, 200, response.content)
            return {
                row["type_id"]: row for row in response.json()["step_savings"]
            }

        built = savings([])
        with patch(
            "industry.helpers.plan_step_savings.plan_step_savings"
        ) as recompute:
            bought = savings([adv.id])
        # Toggling a step reuses the cached full-tree savings.
        recompute.assert_not_called()
        # The bought step is still valued, the same as when it is built.
        self.assertEqual(set(built), {adv.id})
        self.assertEqual(bought, built)
        row = built[adv.id]
        self.assertEqual(row["quantity"], 3)
        self.assertEqual(row["buy_isk"], 3_000)
        self.assertGreaterEqual(row["build_isk"], 3 * 50 * 6)
        self.assertEqual(row["saving_isk"], row["buy_isk"] - row["build_isk"])

        cache.clear()
        self.assertEqual(savings([adv.id]), built)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_stock_paste_reduces_leaf_materials(
        self, resolve_indices
    ):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        baseline = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
                "compressed": False,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(baseline.status_code, 200, baseline.content)
        base_leaf = next(
            m
            for m in baseline.json()["leaf_materials"]
            if m["type_id"] == self.trit.id
        )
        needed = base_leaf["quantity"]
        owned = max(1, needed // 4)

        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
                "compressed": False,
                "stock_paste": f"Tritanium\t{owned}\nNotARealMineral\t99",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        leaf = next(
            m for m in data["leaf_materials"] if m["type_id"] == self.trit.id
        )
        self.assertEqual(leaf["quantity"], needed - owned)
        self.assertIn(f"Tritanium {needed - owned}", data["materials_tsv"])
        applied = {row["name"]: row for row in data["stock_applied"]}
        self.assertEqual(applied["Tritanium"]["needed"], needed)
        self.assertEqual(applied["Tritanium"]["owned"], owned)
        self.assertEqual(applied["Tritanium"]["used"], owned)
        self.assertEqual(applied["Tritanium"]["remaining"], needed - owned)
        self.assertEqual(data["stock_unresolved"], ["NotARealMineral"])

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_stock_paste_reduces_compressed_demand(
        self, resolve_indices
    ):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        baseline = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
                "compressed": True,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(baseline.status_code, 200, baseline.content)
        base_tsv = baseline.json()["materials_tsv"]

        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
                "compressed": True,
                "stock_paste": "Tritanium\t999999999",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertNotEqual(data["materials_tsv"], base_tsv)
        self.assertTrue(data["stock_applied"])
        trit_applied = next(
            row for row in data["stock_applied"] if row["name"] == "Tritanium"
        )
        self.assertEqual(trit_applied["remaining"], 0)
        # Fully covered Tritanium should not appear as a leaf buy.
        leaf_ids = {m["type_id"] for m in data["leaf_materials"]}
        self.assertNotIn(self.trit.id, leaf_ids)

    @patch("industry.helpers.build_planner.resolve_cost_indices")
    @patch("industry.helpers.compressed_ore.base_belt_ore_yields")
    def test_post_plan_mineral_stock_resizes_compressed_ore(
        self, base_belt_ore_yields, resolve_indices
    ):
        """On-hand minerals reduce leaf demand before compression → less ore."""
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        refine = 0.84
        base_belt_ore_yields.return_value = {
            "Veldspar": {"Tritanium": 4.0 * refine},
            "Zeolites": {"Pyerite": 80.0 * refine, "Mexallon": 4.0 * refine},
            "Plagioclase": {
                "Tritanium": 1.75 * refine,
                "Mexallon": 0.7 * refine,
            },
        }

        baseline = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
                "compressed": True,
                "refine_rate": refine,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(baseline.status_code, 200, baseline.content)
        base_ore = baseline.json()["compressed_ore"]
        base_veld = base_ore["belt_ore_compressed"].get(
            "Compressed Veldspar", 0
        )
        self.assertGreater(base_veld, 0)

        base_leaf = next(
            m
            for m in baseline.json()["leaf_materials"]
            if m["type_id"] == self.trit.id
        )
        owned = max(1, base_leaf["quantity"] // 2)

        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 1,
                "blueprint_me": 0,
                "blueprint_te": 0,
                "facility_key": "amamake",
                "compressed": True,
                "refine_rate": refine,
                "stock_paste": f"Tritanium\t{owned}",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        ore = data["compressed_ore"]
        stocked_veld = ore["belt_ore_compressed"].get("Compressed Veldspar", 0)
        self.assertLess(stocked_veld, base_veld)
        self.assertNotEqual(ore["materials_tsv"], base_ore["materials_tsv"])
        trit_applied = next(
            row for row in data["stock_applied"] if row["name"] == "Tritanium"
        )
        self.assertEqual(trit_applied["used"], owned)
        self.assertEqual(
            trit_applied["remaining"], base_leaf["quantity"] - owned
        )

    @patch("industry.helpers.compressed_ore._ensure_type_materials_loaded")
    @patch("industry.helpers.build_planner.resolve_cost_indices")
    def test_post_plan_grade_ore_stock_shrinks_buy(
        self, resolve_indices, unused_esi
    ):
        resolve_indices.return_value = (0.05, 0.04, AMAMAKE_SYSTEM_ID)
        ore_cat, _ = EveCategory.objects.get_or_create(
            id=25, defaults={"name": "Asteroid", "published": True}
        )
        ore_group, _ = EveGroup.objects.get_or_create(
            id=462,
            defaults={
                "name": "Veldspar",
                "published": True,
                "eve_category": ore_cat,
            },
        )
        EveType.objects.create(
            id=62522,
            name="Compressed Veldspar II-Grade",
            published=True,
            eve_group=ore_group,
        )
        payload = {
            "product_type_id": self.hull.id,
            "quantity": 1,
            "blueprint_me": 0,
            "blueprint_te": 0,
            "facility_key": "amamake",
            "compressed": True,
            "refine_rate": 1.0,
        }
        baseline = self.client.post(
            f"{BASE}/plans",
            data=payload,
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(baseline.status_code, 200, baseline.content)
        base_veld = baseline.json()["compressed_ore"][
            "belt_ore_compressed"
        ].get("Compressed Veldspar", 0)
        self.assertGreater(base_veld, 0)

        response = self.client.post(
            f"{BASE}/plans",
            data={
                **payload,
                "stock_paste": "Compressed Veldspar II-Grade\t100",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        stocked_veld = data["compressed_ore"]["belt_ore_compressed"].get(
            "Compressed Veldspar", 0
        )
        self.assertLess(stocked_veld, base_veld)
        applied = {row["name"] for row in data["stock_applied"]}
        self.assertIn("Compressed Veldspar II-Grade", applied)
        self.assertEqual(data["stock_unresolved"], [])


@patch(
    "industry.helpers.build_planner.resolve_cost_indices",
    return_value=(0.05, 0.04, AMAMAKE_SYSTEM_ID),
)
class PlannerFreightAndProfitTestCase(PlanProbeMixin, TestCase):
    """The freight switch and amount, and the Jita profit line (#3531)."""

    def setUp(self):
        super().setUp()
        cache.clear()
        EveType.objects.filter(id=self.trit.id).update(
            volume=0.01, packaged_volume=0.01
        )
        self.jita = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4 - Caldari Navy Assembly Plant",
            short_name="Jita",
            solar_system_id=30000142,
            solar_system_name="Jita",
            price_baseline=True,
            freight_active=True,
        )
        amamake = EveLocation.objects.create(
            location_id=1022167642188,
            location_name="Amamake freeport",
            short_name="Amamake",
            solar_system_id=AMAMAKE_SYSTEM_ID,
            solar_system_name="Amamake",
            freight_active=True,
        )
        EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=amamake,
            isk_per_m3=600,
            collateral_modifier=0.015,
            active=True,
        )

    def _price(self, sell, buy, split):
        EveMarketItemLocationPrice.objects.create(
            location=self.jita,
            item=self.hull,
            sell_price=sell,
            buy_price=buy,
            split_price=split,
        )

    def _plan(self, status=200, **fields):
        response = self.client.post(
            f"{BASE}/plans",
            data={
                "product_type_id": self.hull.id,
                "quantity": 2,
                "facility_key": "amamake",
                **fields,
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def test_step_savings_are_costed_again_after_a_tax_change(
        self, resolve_indices
    ):
        payload = PlanRequestSchema(product_type_id=self.hull.id)
        EveLocation.objects.create(
            location_id=1_050_000_003_531,
            location_name="Amamake - Tax test",
            short_name="Tax test",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            is_structure=True,
            type_id=35827,  # Sotiyo
            industry_facility_tax=0.01,
        )
        before = _step_savings_cache_key(payload, "amamake", 10, 20)
        self.assertEqual(
            before, _step_savings_cache_key(payload, "amamake", 10, 20)
        )
        location = EveLocation.objects.get(location_id=1_050_000_003_531)
        location.industry_facility_tax = 0.05
        location.save()
        self.assertNotEqual(
            before, _step_savings_cache_key(payload, "amamake", 10, 20)
        )

    def test_freight_defaults_to_the_alliance_route(self, resolve_indices):
        cost = self._plan()["cost_breakdown"]
        self.assertEqual(cost["freight_mode"], "alliance_route")
        self.assertGreater(cost["freight_isk"], 0)

    def test_freight_off_comes_off_the_total(self, resolve_indices):
        with_freight = self._plan()["cost_breakdown"]
        without = self._plan(include_freight=False)["cost_breakdown"]
        self.assertEqual(without["freight_mode"], "off")
        self.assertEqual(without["freight_isk"], 0)
        self.assertEqual(
            without["grand_total_isk"],
            with_freight["grand_total_isk"] - with_freight["freight_isk"],
        )
        self.assertNotIn("freight", [r["key"] for r in without["line_items"]])

    def test_own_freight_amount_replaces_the_route_rate(self, resolve_indices):
        route = self._plan()["cost_breakdown"]
        own = self._plan(freight_isk=1_234_567)["cost_breakdown"]
        self.assertEqual(own["freight_mode"], "fixed")
        self.assertEqual(own["freight_isk"], 1_234_567)
        self.assertEqual(own["freight_volume_m3"], route["freight_volume_m3"])
        self.assertEqual(
            own["grand_total_isk"],
            route["grand_total_isk"] - route["freight_isk"] + 1_234_567,
        )
        lines = {r["key"]: r["amount_isk"] for r in own["line_items"]}
        self.assertEqual(lines["freight"], 1_234_567)

    def test_own_freight_amount_works_without_a_route(self, resolve_indices):
        EveFreightRoute.objects.all().delete()
        cost = self._plan(freight_isk=5_000)["cost_breakdown"]
        self.assertEqual(cost["freight_isk"], 5_000)

    def test_zero_freight_amount_is_free_not_the_route_rate(
        self, resolve_indices
    ):
        cost = self._plan(freight_isk=0)["cost_breakdown"]
        self.assertEqual(cost["freight_isk"], 0)

    def test_freight_off_wins_over_an_amount(self, resolve_indices):
        cost = self._plan(include_freight=False, freight_isk=9)
        self.assertEqual(cost["cost_breakdown"]["freight_isk"], 0)

    def test_bad_freight_and_adjustment_are_refused(self, resolve_indices):
        self._plan(status=422, freight_isk=-1)
        self._plan(status=422, price_adjust_percent=-101)

    def test_profit_against_sell_split_and_buy(self, resolve_indices):
        self._price(sell=20_000, buy=10_000, split=15_000)
        plan = self._plan()
        total = plan["cost_breakdown"]["grand_total_isk"]
        self.assertEqual(
            [
                (row["side"], row["revenue_isk"], row["profit_isk"])
                for row in plan["profit"]
            ],
            [
                ("sell", 40_000, 40_000 - total),
                ("split", 30_000, 30_000 - total),
                ("buy", 20_000, 20_000 - total),
            ],
        )
        sell = plan["profit"][0]
        self.assertAlmostEqual(
            sell["margin_percent"], (40_000 - total) / 400, places=2
        )

    def test_percent_moves_the_price_not_the_cost(self, resolve_indices):
        self._price(sell=20_000, buy=10_000, split=15_000)
        plain = self._plan()
        less = self._plan(price_adjust_percent=-10)
        self.assertEqual(less["profit"][0]["jita_price_isk"], 20_000)
        self.assertAlmostEqual(less["profit"][0]["unit_price_isk"], 18_000)
        self.assertEqual(less["profit"][0]["revenue_isk"], 36_000)
        self.assertEqual(
            less["cost_breakdown"]["grand_total_isk"],
            plain["cost_breakdown"]["grand_total_isk"],
        )

    def test_minus_hundred_percent_has_no_margin(self, resolve_indices):
        self._price(sell=20_000, buy=10_000, split=15_000)
        sell = self._plan(price_adjust_percent=-100)["profit"][0]
        self.assertEqual(sell["revenue_isk"], 0)
        self.assertLess(sell["profit_isk"], 0)
        self.assertIsNone(sell["margin_percent"])

    def test_product_jita_does_not_price_has_no_profit(self, resolve_indices):
        rows = self._plan()["profit"]
        self.assertEqual([r["side"] for r in rows], ["sell", "split", "buy"])
        self.assertEqual({r["profit_isk"] for r in rows}, {None})

    def test_no_buy_orders_leaves_only_sell(self, resolve_indices):
        self._price(sell=20_000, buy=None, split=None)
        sell, split, buy = self._plan()["profit"]
        self.assertIsNotNone(sell["profit_isk"])
        self.assertIsNone(split["profit_isk"])
        self.assertIsNone(buy["profit_isk"])

    def test_own_freight_amount_is_for_the_whole_list(self, resolve_indices):
        self._price(sell=20_000, buy=10_000, split=15_000)
        for quantity in (1, 50):
            with self.subTest(quantity=quantity):
                plan = self._plan(quantity=quantity, freight_isk=7_000)
                cost = plan["cost_breakdown"]
                self.assertEqual(cost["freight_isk"], 7_000)
                sell = plan["profit"][0]
                self.assertEqual(sell["revenue_isk"], 20_000 * quantity)
                self.assertEqual(
                    sell["profit_isk"],
                    20_000 * quantity - cost["grand_total_isk"],
                )

    def test_adjustment_does_not_invent_a_missing_price(self, resolve_indices):
        rows = self._plan(price_adjust_percent=10)["profit"]
        for field in (
            "jita_price_isk",
            "unit_price_isk",
            "revenue_isk",
            "profit_isk",
            "margin_percent",
        ):
            with self.subTest(field=field):
                self.assertEqual([r[field] for r in rows], [None] * 3)

    def test_price_outside_jita_is_not_used_for_profit(self, resolve_indices):
        EveMarketItemLocationPrice.objects.create(
            location=EveLocation.objects.get(short_name="Amamake"),
            item=self.hull,
            sell_price=99_000,
            buy_price=98_000,
            split_price=98_500,
        )
        rows = self._plan()["profit"]
        self.assertEqual({r["revenue_isk"] for r in rows}, {None})

    def test_adjustment_upper_limit(self, resolve_indices):
        self._price(sell=20_000, buy=10_000, split=15_000)
        sell = self._plan(price_adjust_percent=1000)["profit"][0]
        self.assertEqual(sell["revenue_isk"], 440_000)
        self._plan(status=422, price_adjust_percent=1000.1)


class PlannerCorsTestCase(TestCase):
    def setUp(self):
        self.client = Client()

    def test_options_preflight_allowed_origin(self):
        response = self.client.options(
            f"{BASE}/plans",
            HTTP_ORIGIN="http://localhost:4321",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,content-type",
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(
            response["Access-Control-Allow-Origin"], "http://localhost:4321"
        )
        self.assertIn("POST", response["Access-Control-Allow-Methods"])
        self.assertIn(
            "Authorization", response["Access-Control-Allow-Headers"]
        )

    def test_options_preflight_unknown_origin_not_short_circuited(self):
        response = self.client.options(
            f"{BASE}/plans",
            HTTP_ORIGIN="https://evil.example",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        )
        # Unknown origins fall through to Ninja routing → 405 Method Not Allowed.
        self.assertEqual(response.status_code, 405)
        self.assertNotIn("Access-Control-Allow-Origin", response)


class NormalizeMeTeTestCase(SimpleTestCase):
    def test_whole_percents(self):
        for value, expected in [(0, 0), (1, 0.01), (2, 0.02), (10, 0.1)]:
            self.assertAlmostEqual(normalize_me_te(value), expected)
        self.assertAlmostEqual(normalize_me_te(20), 0.2)

    def test_fractions_still_accepted(self):
        for value in (0.0, 0.02, 0.1, 0.2):
            self.assertAlmostEqual(normalize_me_te(value), value)

    def test_negative_is_rejected(self):
        with self.assertRaises(ValueError):
            normalize_me_te(-1)
