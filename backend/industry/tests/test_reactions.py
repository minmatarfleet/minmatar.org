"""Reactions tracker: hourly snapshot, slot plan and GET /api/industry/reactions."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import Client, TestCase
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveConstellation,
    EveGroup,
    EveIndustryActivity,
    EveIndustryActivityDuration,
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveMarketPrice,
    EveRegion,
    EveSolarSystem,
    EveType,
)

from eveonline.models import EveLocation
from industry.helpers.facility_profiles import (
    ATHANOR_TYPE_ID,
    AUNER_SYSTEM_ID,
    BASGERIN_SYSTEM_ID,
    GUKARLA_SYSTEM_ID,
    TATARA_TYPE_ID,
)
from industry.helpers.reaction_plan import plan_slots, ranked_rows
from industry.helpers.reaction_profit import rebuild_reaction_snapshots
from industry.models import IndustryReactionSnapshot, IndustrySystemCostIndex
from industry.tests.facility_fixtures import (
    L_REACTOR_II,
    M_COMPOSITE,
    report_structure,
    rigs,
)
from market.models import EveMarketItemHistory, EveMarketItemLocationPrice

JITA_REGION_ID = 10000002
COMPOSITE = 429
BOOSTER = 712

GOOD = 16670  # product in profit
GOOD_BP = 46166
BAD = 16671  # product that loses money
BAD_BP = 46167
TEST_RX = 16672  # CCP's 6-minute test reaction: left out
TEST_RX_BP = 46168
INPUT_A = 16633
INPUT_B = 16634

ENQUEUE = "industry.helpers.reaction_profit.enqueue_history_for_types"


def _system(system_id, name, security):
    region, _ = EveRegion.objects.get_or_create(
        id=10000030, defaults={"name": "Heimatar"}
    )
    constellation, _ = EveConstellation.objects.get_or_create(
        id=20000334,
        defaults={
            "name": "Anher",
            "eve_region": region,
            "position_x": 0.0,
            "position_y": 0.0,
            "position_z": 0.0,
        },
    )
    EveSolarSystem.objects.create(
        id=system_id,
        name=name,
        eve_constellation=constellation,
        security_status=security,
        position_x=0.0,
        position_y=0.0,
        position_z=0.0,
        enabled_sections=0,
    )


def _formula(bp, product, seconds, inputs, out_qty=1):
    for model, fields in (
        (EveIndustryActivityDuration, {"time": seconds}),
        (
            EveIndustryActivityProduct,
            {"product_eve_type_id": product, "quantity": out_qty},
        ),
    ):
        model.objects.create(eve_type_id=bp, activity_id=11, **fields)
    for material, qty in inputs:
        EveIndustryActivityMaterial.objects.create(
            eve_type_id=bp,
            activity_id=11,
            material_eve_type_id=material,
            quantity=qty,
        )


class ReactionFixtures(TestCase):
    def setUp(self):
        self.jita = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4 - Caldari Navy Assembly Plant",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="Jita",
            region_id=JITA_REGION_ID,
            price_baseline=True,
            prices_active=True,
        )
        material = EveCategory.objects.create(
            id=4, name="Material", published=True
        )
        groups = {
            gid: EveGroup.objects.create(
                id=gid, name=name, eve_category=material, published=True
            )
            for gid, name in (
                (COMPOSITE, "Composite"),
                (BOOSTER, "Biochemical Material"),
                (427, "Moon Materials"),
                (1888, "Composite Reaction Formulas"),
            )
        }
        for tid, name, gid, published in (
            (GOOD, "Crystallite Alloy", COMPOSITE, True),
            (BAD, "Pure Synth Exile Booster", BOOSTER, True),
            (TEST_RX, "Test Composite", COMPOSITE, True),
            (INPUT_A, "Cobalt", 427, True),
            (INPUT_B, "Cadmium", 427, True),
            (GOOD_BP, "Crystallite Alloy Reaction Formula", 1888, True),
            (BAD_BP, "Exile Reaction Formula", 1888, True),
            (TEST_RX_BP, "Test Reaction Formula", 1888, True),
        ):
            EveType.objects.create(
                id=tid, name=name, eve_group=groups[gid], published=published
            )
        EveIndustryActivity.objects.get_or_create(
            id=11, defaults={"name": "reaction", "description": "reaction"}
        )
        _formula(GOOD_BP, GOOD, 10800, [(INPUT_A, 10), (INPUT_B, 5)])
        _formula(BAD_BP, BAD, 10800, [(INPUT_A, 10), (INPUT_B, 5)])
        _formula(TEST_RX_BP, TEST_RX, 360, [(INPUT_A, 1)])

        prices = {GOOD: (5000, 4000), BAD: (1000, 900)}
        prices.update({INPUT_A: (100, 90), INPUT_B: (200, 180)})
        for tid, (sell, buy) in prices.items():
            EveMarketItemLocationPrice.objects.create(
                location=self.jita,
                item_id=tid,
                sell_price=Decimal(sell),
                buy_price=Decimal(buy),
                split_price=Decimal((sell + buy) / 2),
            )
        for tid, adjusted in ((INPUT_A, 90.0), (INPUT_B, 180.0)):
            EveMarketPrice.objects.create(
                eve_type_id=tid,
                adjusted_price=adjusted,
                average_price=adjusted,
            )
        today = timezone.now().date()
        volumes = {GOOD: 1000, BAD: 2}
        for tid, (sell, _) in prices.items():
            for back in range(1, 121):
                EveMarketItemHistory.objects.create(
                    region_id=JITA_REGION_ID,
                    item_id=tid,
                    date=today - timedelta(days=back),
                    average=Decimal(sell),
                    highest=Decimal(sell),
                    lowest=Decimal(sell),
                    order_count=10,
                    volume=volumes.get(tid, 5000),
                )

        for system_id, name, security in (
            (BASGERIN_SYSTEM_ID, "Basgerin", 0.38),
            (GUKARLA_SYSTEM_ID, "Gukarla", 0.12),
            (AUNER_SYSTEM_ID, "Auner", 0.41),
        ):
            _system(system_id, name, security)
            IndustrySystemCostIndex.objects.create(
                solar_system_id=system_id, reaction=0.05
            )
        self.tatara = report_structure(
            BASGERIN_SYSTEM_ID,
            "Basgerin",
            "The Armory",
            TATARA_TYPE_ID,
            rigs(L_REACTOR_II),
        )
        self.athanor = report_structure(
            GUKARLA_SYSTEM_ID,
            "Gukarla",
            "Hydra Reactions",
            ATHANOR_TYPE_ID,
            rigs(M_COMPOSITE),
        )
        # Unscanned hull with an L-Set reactor rig: a Tatara.
        self.unknown = report_structure(
            AUNER_SYSTEM_ID, "Auner", "Helm's Deep", None, rigs(L_REACTOR_II)
        )
        # No reactor rig: not a refinery.
        report_structure(BASGERIN_SYSTEM_ID, "Basgerin", "Market", 35832)
        # Not public: left out.
        report_structure(
            GUKARLA_SYSTEM_ID,
            "Gukarla",
            "Secret",
            TATARA_TYPE_ID,
            rigs(L_REACTOR_II),
            audience=EveLocation.AUDIENCE_ALLIANCE,
        )

    def _rebuild(self):
        with patch(ENQUEUE) as enqueue:
            count = rebuild_reaction_snapshots()
        enqueue.assert_called_once()
        self.assertIn(GOOD, enqueue.call_args.args[0])
        return count

    def _rebuild_no_enqueue(self):
        with patch(ENQUEUE):
            return rebuild_reaction_snapshots()


class ReactionSnapshotTestCase(ReactionFixtures):
    def _row(self, location_id, type_id):
        snapshot = IndustryReactionSnapshot.objects.get(
            location_id=location_id
        )
        return next(r for r in snapshot.rows if r["type_id"] == type_id)

    def test_snapshot_per_public_refinery(self):
        self.assertEqual(self._rebuild(), 3)
        snapshots = {
            s.location_id: s for s in IndustryReactionSnapshot.objects.all()
        }
        self.assertEqual(
            set(snapshots),
            {
                self.tatara.location_id,
                self.athanor.location_id,
                self.unknown.location_id,
            },
        )
        self.assertEqual(
            snapshots[self.tatara.location_id].structure, "tatara"
        )
        self.assertEqual(
            snapshots[self.athanor.location_id].structure, "athanor"
        )
        self.assertEqual(
            snapshots[self.unknown.location_id].structure, "tatara"
        )
        names = {r["name"] for r in snapshots[self.tatara.location_id].rows}
        self.assertEqual(
            names, {"Crystallite Alloy", "Pure Synth Exile Booster"}
        )

    def test_tatara_figures(self):
        self._rebuild()
        row = self._row(self.tatara.location_id, GOOD)
        # 3h × Reactions V 0.8 × Tatara 0.75 × L-Set Reactor II 0.76
        self.assertEqual(row["time_per_run_seconds"], 4925)
        self.assertEqual(row["job_runs"], 17)
        # ceil(10×17×0.976)=166 Cobalt, ceil(5×17×0.976)=83 Cadmium
        self.assertEqual(row["input_cost_per_run"], round(33200 / 17))
        # EIV 1800: 90 index + 13 facility tax + 72 SCC
        self.assertEqual(row["job_fee_per_run"], 175)
        runs_day = 86400 / (10800 * 0.8 * 0.75 * 0.76)
        expected = (5000 * 0.96 - 33200 / 17 - 175) * runs_day
        self.assertAlmostEqual(row["net_per_slot_day"], expected, delta=1)
        expected_instant = (4000 * 0.96 - 33200 / 17 - 175) * runs_day
        self.assertAlmostEqual(
            row["net_per_slot_day_instant"], expected_instant, delta=1
        )
        self.assertEqual(row["group"], "composite")
        self.assertAlmostEqual(row["market_runs_per_day"], 1000.0, delta=0.01)
        swing = row["swing"]
        self.assertEqual(swing["profit_days"], 90)
        self.assertAlmostEqual(swing["median"], expected, delta=2)

    def test_athanor_rig_only_covers_its_groups(self):
        self._rebuild()
        good = self._row(self.athanor.location_id, GOOD)
        bad = self._row(self.athanor.location_id, BAD)
        # No time bonus on an Athanor with an ME rig.
        self.assertEqual(good["time_per_run_seconds"], 8640)
        # The composite ME rig (2%) covers composites, not boosters.
        self.assertEqual(good["input_cost_per_run"], 1960)
        self.assertEqual(bad["input_cost_per_run"], 10 * 100 + 5 * 200)

    def test_plan_and_sections(self):
        self._rebuild()
        snapshot = IndustryReactionSnapshot.objects.get(
            location_id=self.tatara.location_id
        )
        plan = plan_slots(snapshot.rows)
        self.assertEqual([s.type_id for s in plan.slots], [GOOD])
        good = self._row(self.tatara.location_id, GOOD)
        jita_slots = 1000 / good["runs_per_day_per_slot"]
        self.assertAlmostEqual(plan.slots[0].slots, round(jita_slots * 0.1, 1))
        rows = {
            r["type_id"]: r for r in ranked_rows(snapshot.rows, "sell", plan)
        }
        self.assertEqual(rows[GOOD]["section"], "steady")
        self.assertEqual(rows[GOOD]["depth"], "deep")
        self.assertEqual(rows[BAD]["section"], "losing")

    def test_rebuild_without_refineries_keeps_nothing(self):
        self._rebuild()
        self.assertTrue(IndustryReactionSnapshot.objects.exists())
        EveLocation.objects.exclude(price_baseline=True).delete()
        self.assertEqual(self._rebuild_no_enqueue(), 0)
        self.assertFalse(IndustryReactionSnapshot.objects.exists())


class ReactionsApiTestCase(ReactionFixtures):
    def setUp(self):
        super().setUp()
        self.client = Client()

    def test_empty(self):
        response = self.client.get("/api/industry/reactions")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["refineries"], [])
        self.assertIsNone(body["plan"])

    def test_defaults_to_best_refinery(self):
        self._rebuild()
        body = self.client.get("/api/industry/reactions").json()
        self.assertEqual(body["mode"], "sell")
        self.assertEqual(len(body["refineries"]), 3)
        typical = [r["typical_isk_per_day"] for r in body["refineries"]]
        self.assertEqual(typical, sorted(typical, reverse=True))
        self.assertEqual(
            body["refinery_id"], body["refineries"][0]["location_id"]
        )
        self.assertEqual(body["plan"]["slots_total"], 11)
        good = next(r for r in body["rows"] if r["type_id"] == GOOD)
        self.assertEqual(good["section"], "steady")
        self.assertIsNotNone(good["plan_slots"])

    def test_selected_refinery_and_instant_mode(self):
        self._rebuild()
        body = self.client.get(
            "/api/industry/reactions",
            {"refinery": self.athanor.location_id, "mode": "instant"},
        ).json()
        self.assertEqual(body["refinery_id"], self.athanor.location_id)
        self.assertEqual(body["mode"], "instant")
        good = next(r for r in body["rows"] if r["type_id"] == GOOD)
        self.assertEqual(good["today"], good["net_per_slot_day_instant"])

    def test_unknown_refinery_falls_back_to_best(self):
        self._rebuild()
        body = self.client.get(
            "/api/industry/reactions", {"refinery": 1}
        ).json()
        self.assertEqual(
            body["refinery_id"], body["refineries"][0]["location_id"]
        )

    def test_bad_mode(self):
        response = self.client.get("/api/industry/reactions", {"mode": "x"})
        self.assertEqual(response.status_code, 422)
