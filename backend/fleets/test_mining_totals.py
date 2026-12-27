"""Fleet history's mining totals: the Mining tab's numbers, for many fleets."""

from django.db import connection
from django.test.utils import CaptureQueriesContext

from fleets.helpers import mining
from fleets.models import (
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetMiningSegment as Segment,
)
from fleets.test_fleet_mining import (  # pylint: disable=unused-import
    PILOT_A,
    PILOT_B,
    SCORDITE,
    VELD,
    MiningTestBase,
    setUpModule,
    tearDownModule,
)


class MiningTotalsTests(MiningTestBase):
    def stint(self, fleet, instance_id, character_id, ore):
        instance, _ = EveFleetInstance.objects.get_or_create(
            id=instance_id, defaults={"eve_fleet": fleet}
        )
        member = EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character_id,
            character_name=f"Pilot {character_id}",
            ship_type_id=32880,
            ship_name="Venture",
            solar_system_id=30002068,
            solar_system_name="Amamake",
            squad_id=1,
            wing_id=1,
        )
        Segment.objects.create(
            member=member,
            status=Segment.STATUS_CLOSED,
            started_at=fleet.start_time,
            since_date=fleet.start_time.date(),
            start_totals={},
            latest_totals={str(key): value for key, value in ore.items()},
        )

    def test_totals_match_the_mining_tab(self):
        self.stint(self.fleet, 1001, PILOT_A, {VELD: 1000, SCORDITE: 50})
        self.stint(self.fleet, 1001, PILOT_B, {VELD: 10, 900001: 3, 900002: 1})

        totals = mining.fleet_mining_totals([self.fleet.id])[self.fleet.id]

        tab = self.results()
        self.assertEqual(totals["volume_m3"], tab["volume_m3"])
        self.assertEqual(totals["isk_estimate"], tab["isk_estimate"])
        self.assertEqual(
            [ore["type_id"] for ore in totals["ores"]],
            [ore["type_id"] for ore in tab["ores"][:3]],
        )
        self.assertEqual(
            totals["ores"][0], {"type_id": VELD, "name": "Veldspar"}
        )

    def test_a_fleet_with_no_ore_is_left_out(self):
        self.stint(self.fleet, 1001, PILOT_A, {})
        self.assertEqual(mining.fleet_mining_totals([self.fleet.id]), {})

    def test_an_unknown_unpriced_ore_still_totals(self):
        self.stint(self.fleet, 1001, PILOT_A, {999999: 5})

        totals = mining.fleet_mining_totals([self.fleet.id])[self.fleet.id]

        self.assertEqual(totals["volume_m3"], 0)
        self.assertEqual(totals["isk_estimate"], 0)
        self.assertEqual(
            totals["ores"], [{"type_id": 999999, "name": "999999"}]
        )

    def test_query_count_does_not_grow_with_fleets(self):
        fleets = [self.fleet]
        self.stint(self.fleet, 1001, PILOT_A, {VELD: 10})

        def queries():
            with CaptureQueriesContext(connection) as context:
                mining.fleet_mining_totals([fleet.id for fleet in fleets])
            return len(context)

        one = queries()
        for number in (2, 3):
            fleets.append(self.group_fleet(track_mining=True))
            self.stint(fleets[-1], 1000 + number, PILOT_A, {VELD: 10})

        self.assertEqual(queries(), one)
        self.assertEqual(
            len(mining.fleet_mining_totals([f.id for f in fleets])), 3
        )
