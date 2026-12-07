"""The one-time Freighter Pricing 2.0 values (0024)."""

import importlib

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, tag

BEFORE = [("freight", "0023_freight_express_comparisons")]
AFTER = [("freight", "0024_freight_pricing_v2_values")]

seed_v2 = importlib.import_module(
    "freight.migrations.0020_seed_freight_pricing_v2"
)

JITA, AMAMAKE, HUOLA, ASSAH = 30000142, 30002537, 30003067, 30000075


@tag("migration")
class FreightPricingV2ValuesMigrationTestCase(TransactionTestCase):
    def _executor(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        return executor

    def tearDown(self):
        executor = self._executor()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_sets_freeform_values_and_tiers_routes_by_jumps(self):
        executor = self._executor()
        executor.migrate(BEFORE)
        old = executor.loader.project_state(BEFORE).apps
        # Another TransactionTestCase may have emptied the seeded bank.
        seed_v2.seed(old, None)
        location = old.get_model("eveonline", "EveLocation")
        route = old.get_model("freight", "EveFreightRoute")

        def place(location_id, system_id, name):
            return location.objects.create(
                location_id=location_id,
                location_name=name,
                short_name=name,
                solar_system_id=system_id,
                solar_system_name=name,
                is_structure=True,
                freight_active=True,
            )

        jita = place(60003760, JITA, "Jita")
        amamake = place(1022167642188, AMAMAKE, "Amamake")
        huola = place(1043447911311, HUOLA, "Huola")
        assah = place(1099, ASSAH, "Assah")
        one_jump = route.objects.create(
            origin_location=huola,
            destination_location=assah,
            isk_per_m3=900,
            collateral_modifier=0.02,
        )
        two_jumps = route.objects.create(
            origin_location=jita,
            destination_location=amamake,
            isk_per_m3=900,
            alliance_isk_per_m3=700,
        )
        # An end outside the delivery bank: no jump count, price kept.
        elsewhere = place(1100, 30000001, "Tanoo")
        outside = route.objects.create(
            origin_location=huola,
            destination_location=elsewhere,
            isk_per_m3=900,
        )
        fixed = route.objects.create(
            origin_location=amamake,
            destination_location=jita,
            route_type="fixed",
            fixed_fee_millions=300,
        )

        executor = self._executor()
        executor.migrate(AFTER)
        apps = executor.loader.project_state(AFTER).apps
        settings = apps.get_model("freight", "FreightPricingSettings")
        routes = apps.get_model("freight", "EveFreightRoute")

        row = settings.objects.get()
        self.assertEqual(
            (
                row.cyno_fee_millions,
                row.highsec_gate_fee_millions,
                row.hauler_pay_millions,
                row.standard_collateral_modifier,
                row.highsec_collateral_modifier,
            ),
            (10, 10, 100, 0.01, 0.01),
        )

        def prices(pk):
            r = routes.objects.get(pk=pk)
            return (
                r.isk_per_m3,
                r.min_fee_millions,
                r.collateral_modifier,
                r.alliance_isk_per_m3,
            )

        self.assertEqual(prices(one_jump.pk), (300, 40, 0.01, 0))
        self.assertEqual(prices(two_jumps.pk), (400, 60, 0.01, 0))
        self.assertEqual(prices(outside.pk)[0], 900)
        kept = routes.objects.get(pk=fixed.pk)
        self.assertEqual((kept.isk_per_m3, kept.fixed_fee_millions), (0, 300))
