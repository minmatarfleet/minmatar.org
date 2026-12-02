"""Freighter Pricing 2.0 feedback: competitors' rush fees on Express quotes,
and hub gate exits that prefer alliance structures."""

import importlib
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from freight.helpers.freeform import quote, resolve_options
from freight.helpers.system_bank import (
    PREFERRED_EXTRA_GATES,
    alliance_structure_system_ids,
    nearest_gate_exit,
    sync_freight_systems,
)
from freight.models import FreightSystem
from freight.tests_freeform import (
    AMAMAKE,
    BASGERIN,
    HUOLA,
    JITA,
    M,
    OLETTIERS,
    FreeformBase,
)
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.models import EveAlliance, EveCorporation
from structures.models import EveStructure

SYSTEM_BANK = "freight.helpers.system_bank"
LY = 9_460_730_472_580_800
values_migration = importlib.import_module(
    "freight.migrations.0024_freight_pricing_v2_values"
)


class ExpressSavingsTests(FreeformBase):
    def quotes(self, collateral=0):
        args = (
            self.huola.location_id,
            self.assah.location_id,
            1_000,
            collateral,
            None,
        )
        return quote(*args), quote(
            *args, options=resolve_options(None, express=True)
        )

    def test_express_adds_the_competitors_rush_fees(self):
        self.settings.pushx_express_millions = 200
        self.settings.blackfrog_express_millions = 75
        self.settings.save()
        plain, fast = self.quotes()
        self.assertEqual(fast.pushx_estimate, plain.pushx_estimate + 200 * M)
        self.assertEqual(
            fast.blackfrog_estimate, plain.blackfrog_estimate + 75 * M
        )

    def test_no_black_frog_price_stays_none(self):
        self.settings.blackfrog_max_m3 = 1
        self.settings.save()
        _, fast = self.quotes()
        self.assertIsNone(fast.blackfrog_estimate)


def _system(security):
    class System:  # pylint: disable=too-few-public-methods
        security_status = security

    return System()


class GateExitTests(FreeformBase):
    """Hub -> A(high) -> B(low, nearest); A -> C(high) -> D(low, ours)."""

    GRAPH = {1: [2], 2: [1, 3, 4], 3: [2], 4: [2, 5], 5: [4]}
    SECURITY = {1: 0.9, 2: 0.7, 3: 0.4, 4: 0.6, 5: 0.3}

    def search(self, preferred=None, graph=None):
        graph = graph or self.GRAPH
        with patch(
            f"{SYSTEM_BANK}._neighbours", side_effect=lambda s: graph[s]
        ), patch(
            f"{SYSTEM_BANK}._load_system",
            side_effect=lambda s: _system(self.SECURITY[s]),
        ):
            return nearest_gate_exit(1, preferred)

    def test_nearest_lowsec_without_alliance_structures(self):
        self.assertEqual(self.search(), (3, 2))

    def test_alliance_structure_wins_within_a_few_more_gates(self):
        self.assertEqual(self.search({5}), (5, 3))

    def test_too_far_alliance_structure_loses(self):
        # Stretch the way to 5 with highsec systems past the extra allowance.
        graph = dict(self.GRAPH)
        chain = list(range(10, 10 + PREFERRED_EXTRA_GATES + 1))
        graph[2] = [1, 3, chain[0]]
        for index, system in enumerate(chain):
            nxt = chain[index + 1] if index + 1 < len(chain) else 5
            graph[system] = [nxt]
            self.SECURITY[system] = 0.8
        graph[5] = []
        try:
            self.assertEqual(self.search({5}, graph), (3, 2))
        finally:
            for system in chain:
                self.SECURITY.pop(system)

    def test_never_routes_through_lowsec(self):
        graph = {1: [3], 3: [1, 5], 5: [3]}
        self.assertEqual(self.search({5}, graph), (3, 1))

    def test_alliance_structure_systems(self):
        alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID, name="Minmatar Fleet"
        )
        ours = EveCorporation.objects.create(
            corporation_id=98000123, name="Ours", alliance=alliance
        )
        theirs = EveCorporation.objects.create(
            corporation_id=98000124, name="Theirs"
        )
        for structure_id, system_id, corporation, type_id, state in (
            (1, OLETTIERS, ours, 35833, "shield_vulnerable"),  # Fortizar
            (2, AMAMAKE, theirs, 35833, "shield_vulnerable"),
            # Freighters can't dock at an Astrahus.
            (3, BASGERIN, ours, 35832, "shield_vulnerable"),
            # Not online yet.
            (4, HUOLA, ours, 35834, "anchoring"),
        ):
            EveStructure.objects.create(
                id=structure_id,
                system_id=system_id,
                system_name="",
                type_id=type_id,
                type_name="",
                name=f"Structure {structure_id}",
                corporation=corporation,
                state=state,
            )
        self.assertEqual(alliance_structure_system_ids(), {OLETTIERS})


def _bank_system(system_id, x_ly, security=0.3):
    return SimpleNamespace(
        solar_system_id=system_id,
        security=security,
        x=x_ly * LY,
        y=0.0,
        z=0.0,
        gate_exit_system_id=None,
    )


class MigrationJumpCountTests(SimpleTestCase):
    """0024 tiers routes by jumps: systems 9 LY apart in a line, 10 LY range."""

    def jumps(self, count):
        systems = {n: _bank_system(n, 9 * n) for n in range(count + 1)}
        return values_migration.fewest_jumps(
            systems[0], systems[count], systems, 10
        )

    def test_counts_three_and_four_jumps(self):
        self.assertEqual(self.jumps(3), 3)
        self.assertEqual(self.jumps(4), 4)
        self.assertIsNone(values_migration.ROUTE_TIERS.get(self.jumps(4)))

    def test_highsec_end_counts_to_its_gate_exit(self):
        systems = {n: _bank_system(n, 9 * n) for n in range(3)}
        hub = _bank_system(99, 30, security=0.9)
        hub.gate_exit_system_id = 2
        systems[99] = hub
        self.assertEqual(
            values_migration.fewest_jumps(systems[0], hub, systems, 10), 2
        )

    def test_out_of_range_is_none(self):
        systems = {0: _bank_system(0, 0), 1: _bank_system(1, 25)}
        self.assertIsNone(
            values_migration.fewest_jumps(systems[0], systems[1], systems, 10)
        )


class HubResyncTests(FreeformBase):
    def setUp(self):
        super().setUp()
        self.only_bank(JITA, AMAMAKE)
        FreightSystem.objects.filter(solar_system_id=JITA).update(
            source=FreightSystem.Source.HUB,
            gate_exit_system_id=30002647,  # Ignoitton
            gate_jumps=3,
            stations_synced_at="2026-12-01T00:00:00Z",
        )
        FreightSystem.objects.filter(solar_system_id=AMAMAKE).update(
            stations_synced_at="2026-12-01T00:00:00Z"
        )
        patcher = patch(f"{SYSTEM_BANK}.live_esi_allowed", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def sync(self, preferred, found):
        with patch(
            f"{SYSTEM_BANK}.alliance_structure_system_ids",
            return_value=preferred,
        ), patch(
            f"{SYSTEM_BANK}.nearest_gate_exit", return_value=found
        ) as search:
            counts = sync_freight_systems()
        return counts, search

    def test_hub_moves_to_an_alliance_structure_exit(self):
        counts, search = self.sync({OLETTIERS}, (OLETTIERS, 4))
        search.assert_called_once_with(JITA, {OLETTIERS})
        self.assertEqual(counts["hubs"], 1)
        jita = FreightSystem.objects.get(solar_system_id=JITA)
        self.assertEqual(
            (jita.gate_exit_system_id, jita.gate_jumps), (OLETTIERS, 4)
        )
        # Settled: its exit has an alliance structure, so no new search.
        _, search = self.sync({OLETTIERS}, (OLETTIERS, 4))
        search.assert_not_called()

    def test_no_alliance_structures_keeps_the_exit(self):
        _, search = self.sync(set(), None)
        search.assert_not_called()
