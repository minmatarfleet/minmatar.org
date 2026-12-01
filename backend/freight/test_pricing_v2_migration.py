"""Seed migration for freight pricing v2 (0020)."""

import importlib

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, tag

BEFORE = [("freight", "0019_freight_pricing_v2")]
AFTER = [("freight", "0020_seed_freight_pricing_v2")]

seed_v2 = importlib.import_module(
    "freight.migrations.0020_seed_freight_pricing_v2"
)


@tag("migration")
class FreightPricingV2MigrationTestCase(TransactionTestCase):
    def _executor(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        return executor

    def tearDown(self):
        executor = self._executor()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_seed_is_idempotent_keeps_routes_and_reverses(self):
        executor = self._executor()
        executor.migrate(BEFORE)
        old = executor.loader.project_state(BEFORE).apps
        location = old.get_model("eveonline", "EveLocation")
        route = old.get_model("freight", "EveFreightRoute")
        jita = location.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4",
            short_name="Jita",
            solar_system_id=30000142,
            solar_system_name="Jita",
            freight_active=True,
        )
        amamake = location.objects.create(
            location_id=1022167642188,
            location_name="Amamake Keepstar",
            short_name="Amamake",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            is_structure=True,
            freight_active=True,
        )
        old.get_model("eveonline", "EveCorporation").objects.create(
            corporation_id=98000001, name="Rattini Tribe", ticker="A-RAT"
        )
        existing = route.objects.create(
            origin_location=jita,
            destination_location=amamake,
            isk_per_m3=450,
            collateral_modifier=0.015,
        )

        executor = self._executor()
        executor.migrate(AFTER)
        apps = executor.loader.project_state(AFTER).apps
        settings = apps.get_model("freight", "FreightPricingSettings")
        systems = apps.get_model("freight", "FreightSystem")
        blocked = apps.get_model("freight", "FreightBlockedStationType")
        routes = apps.get_model("freight", "EveFreightRoute")

        def counts():
            return (
                settings.objects.count(),
                systems.objects.count(),
                blocked.objects.count(),
                routes.objects.count(),
            )

        self.assertEqual(settings.objects.count(), 1)
        self.assertEqual(blocked.objects.count(), 7)
        jita_system = systems.objects.get(solar_system_id=30000142)
        self.assertEqual(jita_system.source, "hub")
        self.assertEqual(jita_system.gate_jumps, 3)
        # Production's routes keep their prices: chiefs tune them on the site.
        self.assertEqual(routes.objects.count(), 1)
        kept = routes.objects.get(pk=existing.pk)
        self.assertEqual(
            (kept.isk_per_m3, kept.collateral_modifier), (450, 0.015)
        )
        self.assertTrue(kept.is_core)
        service = apps.get_model("freight", "FreightServiceCorporation")
        self.assertEqual(
            list(service.objects.values_list("ticker", flat=True)), ["A-RAT"]
        )

        before = counts()
        seed_v2.seed(apps, None)
        self.assertEqual(counts(), before)

        executor = self._executor()
        executor.migrate(BEFORE)
        old = executor.loader.project_state(BEFORE).apps
        self.assertEqual(
            old.get_model("freight", "FreightSystem").objects.count(), 0
        )
        self.assertEqual(
            old.get_model("freight", "FreightPricingSettings").objects.count(),
            0,
        )
