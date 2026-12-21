"""The fleet fight timeline: rounds, edits, events, ingest, the API."""

import importlib
import json
from collections import Counter
from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

from django.apps import apps as django_apps
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, SimpleTestCase
from django.utils import timezone

from app.test import TestCase
from app.testing import make_token
from eveonline.models import EveCharacter
from eveuniverse.models import EveCategory, EveGroup, EveType
from feed.helpers.fleet_pilots import invalidate_fleet_pilot_cache
from feed.helpers.ingest import upsert_feed_killmail_from_r2z2
from feed.models import (
    FeedEventFleetLink,
    FeedKillmail,
    FeedMonitoredSystem,
    FeedR2z2Cursor,
)
from feed.tests.helpers import make_killmail_payload
from fleets.helpers.fights import backfill as fleet_backfill
from fleets.helpers.fights import timeline as fights
from fleets.helpers.fights.backfill import backfill_fleets
from fleets.helpers.fights.collect import collect_events, resolve_names
from fleets.helpers.fights.rounds import (
    build_payload,
    zkill_related_url,
)
from fleets.models import (
    EveFleet,
    EveFleetFightEdit,
    EveFleetFightTimeline,
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetInstanceMemberShipSnapshot,
)
from fleets.tests import BASE_URL, disconnect_fleet_signals

FIXTURE = Path(__file__).parent / "fixtures" / "fight_timeline_fleet_2405.json"
LANTORN, DAL, AMAMAKE, JITA = 30002540, 30002541, 30002537, 30000142
UTC = dt_timezone.utc
START = datetime(2026, 10, 18, 16, 55, tzinfo=UTC)
END = datetime(2026, 10, 18, 19, 22, tzinfo=UTC)


def fleet_2405_rows() -> list[dict]:
    """The real killmails of fleet 2405, a night of four rounds."""
    data = json.loads(FIXTURE.read_text())
    return [
        {
            "id": killmail_id,
            "t": f"{moment}+00:00",
            "outcome": "kill" if outcome == "k" else "loss",
            "system": system,
            "ship": ship,
            "victim": None,
            "victim_group": None,
            "isk": isk,
            "pending": False,
            "pod": bool(pod),
            "pilots": [],
            "hostiles": [],
        }
        for killmail_id, moment, outcome, system, ship, isk, pod in data[
            "rows"
        ]
    ]


def cut(rows, edits=(), events=()):
    return build_payload(
        rows,
        events=list(events),
        names={"our_groups": [99011978]},
        edits=list(edits),
        battles={},
        start=START,
        end=END,
        now=END,
    )


RIFTER, VELATOR, SHUTTLE, CAPSULE = 587, 606, 11129, 670


def pickings(killmail_id, clock, *, ship=CAPSULE, pod=False, outcome="kill"):
    """One mail on 2026-10-18, before fleet 2405's first round."""
    return {
        "id": killmail_id,
        "t": f"2026-10-18T{clock}+00:00",
        "outcome": outcome,
        "system": AMAMAKE,
        "ship": CAPSULE if pod else ship,
        "victim": None,
        "victim_group": None,
        "isk": 10_000,
        "pending": False,
        "pod": pod,
        "pilots": [],
        "hostiles": [],
    }


def cut_minor(rows):
    return build_payload(
        rows,
        events=[],
        names={"our_groups": [99011978], "minor_ships": [VELATOR, SHUTTLE]},
        edits=[],
        battles={},
        start=START,
        end=END,
        now=END,
    )


def shape(payload):
    return [
        (
            r["kind"],
            r["start"][11:16],
            r["end"][11:16],
            r["ships_destroyed"],
            r["ships_lost"],
        )
        for r in payload["rounds"]
    ]


class RoundCuttingTests(SimpleTestCase):
    def test_fleet_2405_is_four_rounds_and_two_skirmishes(self):
        payload = cut(fleet_2405_rows())

        self.assertEqual(
            [
                ("round", "17:17", "17:29", 24, 6),
                ("skirmish", "17:37", "17:40", 0, 3),
                ("round", "17:46", "18:01", 14, 24),
                ("skirmish", "18:18", "18:20", 0, 3),
                ("round", "18:27", "18:48", 31, 32),
                ("round", "18:54", "19:02", 3, 15),
            ],
            shape(payload),
        )
        self.assertEqual(4, payload["round_count"])
        self.assertEqual(2, payload["skirmish_count"])
        self.assertEqual(
            [1, None, 2, None, 3, 4],
            [r["number"] for r in payload["rounds"]],
        )
        self.assertEqual(
            [87, 34, 56, 8],
            [
                r["efficiency"]
                for r in payload["rounds"]
                if r["kind"] == "round"
            ],
        )
        self.assertEqual(72, payload["totals"]["ships_destroyed"])
        self.assertEqual(84, payload["totals"]["ships_lost"])

    def test_round_three_spans_both_systems(self):
        round_three = cut(fleet_2405_rows())["rounds"][4]

        self.assertEqual(
            [LANTORN, DAL], [s["id"] for s in round_three["systems"]]
        )
        options = json.loads(
            unquote(round_three["links"]["zkillboard"].split("/o/")[1][:-1])
        )
        self.assertEqual([LANTORN, DAL], options["systems"])
        self.assertEqual([99011978], options["A"])
        self.assertTrue(
            round_three["links"]["brtools"].endswith("/30002540/202610181800")
        )

    def test_merge_pulls_a_skirmish_into_the_next_round(self):
        rows = fleet_2405_rows()
        edit = {
            "id": 1,
            "kind": "merge",
            "start": "2026-10-18T18:18:18+00:00",
            "end": "2026-10-18T18:48:47+00:00",
        }

        payload = cut(rows, edits=[edit])

        merged = payload["rounds"][3]
        self.assertEqual(
            ("round", "18:18", "18:48", 31, 35), shape(payload)[3]
        )
        self.assertEqual([1], merged["merge_edit_ids"])
        self.assertEqual(5, len(payload["rounds"]))

    def test_a_late_mail_inside_a_merge_stays_merged(self):
        rows = fleet_2405_rows()
        late = dict(rows[0], id=1, t="2026-10-18T18:23:00+00:00")
        rows = sorted(rows + [late], key=lambda r: (r["t"], r["id"]))
        edit = {
            "id": 1,
            "kind": "merge",
            "start": "2026-10-18T18:18:18+00:00",
            "end": "2026-10-18T18:48:47+00:00",
        }

        payload = cut(rows, edits=[edit])

        self.assertEqual(("round", "18:18", "18:48"), shape(payload)[3][:3])

    def test_split_at_a_gap_starts_a_new_round(self):
        split = {
            "id": 2,
            "kind": "split",
            "start": "2026-10-18T18:44:47+00:00",
            "end": None,
        }

        payload = cut(fleet_2405_rows(), edits=[split])

        self.assertEqual(
            [
                ("round", "18:27", "18:42", 31, 27),
                ("round", "18:44", "18:48", 0, 5),
            ],
            shape(payload)[4:6],
        )
        self.assertEqual([2], payload["rounds"][5]["split_edit_ids"])

    def test_split_gaps_offer_the_lull_inside_a_round(self):
        round_three = cut(fleet_2405_rows())["rounds"][4]

        self.assertIn(
            "2026-10-18T18:44:47+00:00",
            [gap["at"] for gap in round_three["split_gaps"]],
        )

    def test_reship_in_a_lull_starts_a_new_round(self):
        rows = [
            dict(r, t=t)
            for r, t in zip(
                fleet_2405_rows()[:8],
                [
                    f"2026-10-18T18:{m:02d}:00+00:00"
                    for m in (0, 1, 2, 3, 6, 7, 8, 9)
                ],
            )
        ]
        reship = {"kind": "reship", "at": "2026-10-18T18:04:30+00:00"}

        payload = cut(rows, events=[reship])

        self.assertEqual(
            ["18:00", "18:06"], [r["start"][11:16] for r in payload["rounds"]]
        )

    def test_live_round_is_fighting_while_mails_are_recent(self):
        rows = fleet_2405_rows()[:20]
        last = datetime.fromisoformat(rows[-1]["t"])

        payload = build_payload(
            rows,
            events=[],
            names={},
            edits=[],
            battles={},
            start=START,
            end=None,
            now=last + timedelta(minutes=2),
        )

        self.assertTrue(payload["live"])
        self.assertTrue(payload["rounds"][-1]["fighting"])

    def test_live_first_kill_of_a_new_fight_shows_while_fighting(self):
        rows = [*fleet_2405_rows(), pickings(9001, "19:10:00", ship=RIFTER)]
        moment = datetime(2026, 10, 18, 19, 10, tzinfo=UTC)

        def live_at(now):
            return build_payload(
                rows,
                events=[],
                names={},
                edits=[],
                battles={},
                start=START,
                end=None,
                now=now,
            )

        fighting = live_at(moment + timedelta(minutes=1))["rounds"][-1]
        self.assertEqual(
            ("skirmish", "19:10", True),
            (fighting["kind"], fighting["start"][11:16], fighting["fighting"]),
        )
        # Once it goes quiet with one ship, it's dropped like any other.
        quiet = live_at(moment + timedelta(minutes=10))["rounds"][-1]
        self.assertEqual(
            ("18:54", False), (quiet["start"][11:16], quiet["fighting"])
        )

    def test_zkill_link_widens_for_a_long_round(self):
        url = zkill_related_url(
            [LANTORN],
            datetime(2026, 10, 18, 18, 10, tzinfo=UTC),
            datetime(2026, 10, 18, 21, 30, tzinfo=UTC),
            [],
        )

        self.assertIn("/related/30002540/202610181800/o/", url)
        self.assertIn("hoursAfter", unquote(url))

    def test_pods_shuttles_and_corvettes_are_not_a_skirmish(self):
        # 17:05: a Velator, a shuttle and three pods; nothing real died.
        rows = [
            pickings(1, "17:05:00", ship=VELATOR),
            pickings(2, "17:05:20", ship=SHUTTLE),
            pickings(3, "17:05:40", pod=True),
            pickings(4, "17:06:00", pod=True),
            pickings(5, "17:06:10", pod=True),
            *fleet_2405_rows(),
        ]

        payload = cut_minor(rows)

        self.assertEqual("17:17", payload["rounds"][0]["start"][11:16])
        self.assertEqual(2, payload["skirmish_count"])
        # The mails still count in the fleet's totals.
        before = cut(fleet_2405_rows())["totals"]
        self.assertEqual(
            (before["ships_destroyed"] + 2, before["pods_destroyed"] + 3),
            (
                payload["totals"]["ships_destroyed"],
                payload["totals"]["pods_destroyed"],
            ),
        )

    def test_one_real_ship_and_pods_is_not_a_skirmish(self):
        rows = [
            pickings(1, "17:05:00", ship=RIFTER),
            pickings(2, "17:05:20", pod=True),
            pickings(3, "17:05:40", pod=True),
            *fleet_2405_rows(),
        ]

        self.assertEqual("17:17", cut_minor(rows)["rounds"][0]["start"][11:16])

    def test_two_real_ships_are_a_skirmish(self):
        rows = [
            pickings(1, "17:05:00", ship=RIFTER),
            pickings(2, "17:05:20", ship=RIFTER, outcome="loss"),
            pickings(3, "17:05:40", pod=True),
            *fleet_2405_rows(),
        ]

        first = cut_minor(rows)["rounds"][0]

        self.assertEqual(
            ("skirmish", "17:05", 1, 1),
            (
                first["kind"],
                first["start"][11:16],
                first["ships_destroyed"],
                first["ships_lost"],
            ),
        )

    def test_shuttles_count_when_names_predate_minor_ships(self):
        # A timeline resolved before minor_ships existed keeps its skirmish.
        rows = [
            pickings(1, "17:05:00", ship=SHUTTLE),
            pickings(2, "17:05:20", ship=SHUTTLE),
            *fleet_2405_rows(),
        ]

        self.assertEqual("skirmish", cut(rows)["rounds"][0]["kind"])

    def test_chart_bins_cover_the_fleet(self):
        chart = cut(fleet_2405_rows())["chart"]

        self.assertEqual(1, chart["bin_minutes"])
        self.assertEqual(147, len(chart["bins"]))
        self.assertEqual(72, sum(k for k, _ in chart["bins"]))


def member(instance, character_id, joined, last_seen, ship=587):
    row = EveFleetInstanceMember.objects.create(
        eve_fleet_instance=instance,
        character_id=character_id,
        character_name=f"Pilot {character_id}",
        role="squad_member",
        role_name="Squad Member",
        ship_type_id=ship,
        ship_name="Rifter",
        solar_system_id=AMAMAKE,
        solar_system_name="Amamake",
        squad_id=1,
        wing_id=1,
    )
    EveFleetInstanceMember.objects.filter(pk=row.pk).update(
        join_time=joined, created_at=joined, updated_at=last_seen
    )
    return row


def killmail(killmail_id, moment, *, victim, attackers, system=LANTORN):
    return FeedKillmail.objects.create(
        killmail_id=killmail_id,
        hash=f"h{killmail_id}",
        killmail_time=moment,
        solar_system_id=system,
        victim_character_id=victim,
        victim_ship_type_id=587,
        attacker_summary=[
            {"character_id": a, "alliance_id": 99000001 + (a % 2)}
            for a in attackers
        ],
        raw_killmail={"victim": {"alliance_id": 99000500}},
        zkb_meta={"totalValue": 10**8},
    )


@patch("fleets.helpers.fights.collect.resolve_entity_names", lambda ids: {})
class FightTimelineTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        invalidate_fleet_pilot_cache()
        disconnect_fleet_signals()
        self.client = Client()
        self.now = timezone.now()
        self.start = self.now - timedelta(minutes=50)
        self.fleet = EveFleet.objects.create(
            start_time=self.start,
            type="non_strategic",
            status="active",
            created_by=self.user,
        )
        self.instance = EveFleetInstance.objects.create(
            id=1183712315753, eve_fleet=self.fleet
        )
        EveFleetInstance.objects.filter(pk=self.instance.pk).update(
            start_time=self.start, last_updated=self.now
        )
        self.instance.refresh_from_db()
        for pilot in (2001, 2002, 2003):
            member(self.instance, pilot, self.start, self.now)

    def at(self, minutes):
        return self.start + timedelta(minutes=minutes)

    def fight(self):
        """Two fights 20 minutes apart: a win, then a loss."""
        for index in range(5):
            killmail(
                100 + index,
                self.at(10 + index),
                victim=4000 + index,
                attackers=[2001, 2002, 5000 + index],
            )
        for index in range(4):
            killmail(
                200 + index,
                self.at(35 + index),
                victim=2001 + index % 3,
                attackers=[6000, 6001],
            )

    def get(self, token=None):
        return self.client.get(
            f"{BASE_URL}/{self.fleet.id}/fights",
            HTTP_AUTHORIZATION=f"Bearer {token or self.token}",
        )

    def test_rebuild_cuts_two_rounds_and_records_both_sides(self):
        self.fight()

        timeline = fights.rebuild(self.fleet, now=self.now)

        rounds = timeline.payload["rounds"]
        self.assertEqual(["round", "round"], [r["kind"] for r in rounds])
        self.assertEqual(
            (5, 0), (rounds[0]["ships_destroyed"], rounds[0]["ships_lost"])
        )
        self.assertEqual(
            (0, 4), (rounds[1]["ships_destroyed"], rounds[1]["ships_lost"])
        )
        self.assertEqual(2, rounds[0]["our_pilots"])
        self.assertEqual(2, rounds[1]["hostile_pilots"])
        self.assertTrue(timeline.payload["live"])
        self.assertIn(99000001, timeline.names["our_groups"])

    def test_api_serves_the_fc_and_lets_them_merge_and_reset(self):
        self.fight()
        fights.rebuild(self.fleet, now=self.now)

        response = self.get()
        self.assertEqual(200, response.status_code)
        body = response.json()
        self.assertEqual("live", body["status"])
        self.assertTrue(body["can_edit"])
        self.assertEqual(2, body["round_count"])

        merged = self.client.post(
            f"{BASE_URL}/{self.fleet.id}/fights/merge",
            {
                "start": body["rounds"][0]["start"],
                "end": body["rounds"][1]["end"],
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        ).json()
        self.assertEqual(1, merged["round_count"])
        self.assertEqual(1, len(merged["edits"]))

        reset = self.client.delete(
            f"{BASE_URL}/{self.fleet.id}/fights/edits",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        ).json()
        self.assertEqual(2, reset["round_count"])
        self.assertFalse(EveFleetFightEdit.objects.exists())

    def test_split_and_undo_one_edit(self):
        self.fight()
        fights.rebuild(self.fleet, now=self.now)
        first_kill = FeedKillmail.objects.get(killmail_id=103).killmail_time

        split = self.client.post(
            f"{BASE_URL}/{self.fleet.id}/fights/split",
            {"at": first_kill.isoformat()},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        ).json()
        self.assertEqual(3, len(split["rounds"]))
        edit_id = split["edits"][0]["id"]

        undone = self.client.delete(
            f"{BASE_URL}/{self.fleet.id}/fights/edits/{edit_id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        ).json()
        self.assertEqual(2, len(undone["rounds"]))

    def test_while_live_a_stranger_cannot_see_the_fights(self):
        self.fight()
        fights.rebuild(self.fleet, now=self.now)
        stranger = User.objects.create(username="stranger")

        endpoint = importlib.import_module(
            "fleets.endpoints.fleet.get_fleet_fights"
        )
        with patch.object(endpoint, "_fleet_authorized", return_value=True):
            self.assertEqual(403, self.get(make_token(stranger)).status_code)
            EveCharacter.objects.create(
                character_id=2002, character_name="Pilot 2002", user=stranger
            )
            self.assertEqual(200, self.get(make_token(stranger)).status_code)

    def test_editing_needs_a_fleet_manager(self):
        self.fight()
        fights.rebuild(self.fleet, now=self.now)
        stranger = User.objects.create(username="stranger")

        response = self.client.delete(
            f"{BASE_URL}/{self.fleet.id}/fights/edits",
            HTTP_AUTHORIZATION=f"Bearer {make_token(stranger)}",
        )
        self.assertEqual(403, response.status_code)

    def test_first_read_queues_a_build(self):
        with patch("fleets.tasks.rebuild_fight_timeline.delay") as delay:
            body = self.get().json()

        self.assertEqual("building", body["status"])
        delay.assert_called_once_with(self.fleet.id)

    def test_feed_behind_shows_on_a_live_fleet(self):
        self.fight()
        fights.rebuild(self.fleet, now=self.now)
        FeedR2z2Cursor.objects.create(
            pk=1, last_request_at=timezone.now() - timedelta(minutes=10)
        )

        self.assertIsNotNone(self.get().json()["feed_behind_since"])

    def test_due_fleets_skip_settled_and_standing(self):
        self.assertEqual([self.fleet.id], fights.due_fleet_ids(self.now))
        EveFleetFightTimeline.objects.create(
            eve_fleet=self.fleet, settled_at=self.now
        )
        self.assertEqual([], fights.due_fleet_ids(self.now))

    def test_reship_wave_becomes_an_event(self):
        members = list(EveFleetInstanceMember.objects.all())
        for row in members:
            for ship, minutes in ((587, 1), (17732, 30)):
                snapshot = EveFleetInstanceMemberShipSnapshot.objects.create(
                    member=row,
                    ship_type_id=ship,
                    ship_name=(
                        "Rifter" if ship == 587 else "Tempest Fleet Issue"
                    ),
                    solar_system_id=AMAMAKE,
                    solar_system_name="Amamake",
                )
                EveFleetInstanceMemberShipSnapshot.objects.filter(
                    pk=snapshot.pk
                ).update(created_at=self.at(minutes))
        with patch("fleets.helpers.fights.collect.RESHIP_WAVE_MIN", 3):
            events = collect_events([self.instance])

        reship = [e for e in events if e["kind"] == "reship"]
        self.assertEqual(1, len(reship))
        self.assertEqual(
            [{"name": "Tempest Fleet Issue", "count": 3}], reship[0]["ships"]
        )

    def test_sweep_adds_a_missed_mail_and_reprices_an_esi_one(self):
        self.fight()
        timeline = fights.rebuild(self.fleet, now=self.now)
        FeedKillmail.objects.filter(killmail_id=100).update(
            zkb_meta={"hash": "h100"}
        )
        missed = make_killmail_payload(
            300,
            solar_system_id=JITA,
            killmail_time=self.at(12),
            attacker_id_base=2001,
            attacker_count=1,
        )["killmail"]
        entries = [
            {"killmail_id": 100, "zkb": {"hash": "h100", "totalValue": 5}},
            {**missed, "zkb": {"hash": "h300", "totalValue": 7}},
        ]

        class Response:
            status_code = 200

            def __init__(self, data):
                self.data = data

            def raise_for_status(self):
                return None

            def json(self):
                return self.data

        pages = iter([Response(entries)] + [Response([])] * 5)
        with patch(
            "fleets.helpers.fights.timeline.zkill_get",
            lambda url: next(pages),
        ), patch("fleets.helpers.fights.timeline.time.sleep"):
            stats = fights.sweep(self.fleet, now=self.now)

        self.assertEqual(1, stats["added"])
        self.assertEqual(1, stats["repriced"])
        self.assertTrue(FeedKillmail.objects.filter(killmail_id=300).exists())
        timeline.refresh_from_db()
        self.assertIsNotNone(timeline.swept_at)


class FleetPilotIngestTests(TestCase):
    def setUp(self):
        super().setUp()
        invalidate_fleet_pilot_cache()
        disconnect_fleet_signals()
        FeedMonitoredSystem.objects.create(solar_system_id=AMAMAKE)
        fleet = EveFleet.objects.create(
            start_time=timezone.now(),
            type="non_strategic",
            created_by=self.user,
        )
        instance = EveFleetInstance.objects.create(id=77, eve_fleet=fleet)
        member(instance, 2001, timezone.now(), timezone.now())

    def tearDown(self):
        invalidate_fleet_pilot_cache()

    def test_mail_outside_the_warzone_is_kept_when_a_fleet_pilot_is_on_it(
        self,
    ):
        ours = make_killmail_payload(
            1, solar_system_id=JITA, attacker_id_base=2001, attacker_count=2
        )
        theirs = make_killmail_payload(
            2, solar_system_id=JITA, attacker_id_base=9000, attacker_count=2
        )

        self.assertIsNotNone(upsert_feed_killmail_from_r2z2(ours))
        self.assertIsNone(upsert_feed_killmail_from_r2z2(theirs))


class ZkillResponse:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


@patch("fleets.helpers.fights.collect.resolve_entity_names", lambda ids: {})
@patch("feed.helpers.fleet_kills.resolve_character_names", lambda ids: {})
@patch("fleets.helpers.fights.timeline.lookup_evekill_battles", lambda t: {})
class FleetHistoryBackfillTests(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        invalidate_fleet_pilot_cache()
        disconnect_fleet_signals()
        FeedMonitoredSystem.objects.create(solar_system_id=LANTORN)
        self.now = timezone.now()
        self.start = self.now - timedelta(days=10)
        self.end = self.start + timedelta(hours=2)
        self.fleet = self.make_fleet(1, self.start, self.end)
        for pilot in (2001, 2002, 2003):
            member(
                self.fleet.evefleetinstance_set.get(),
                pilot,
                self.start,
                self.end,
            )

    def tearDown(self):
        invalidate_fleet_pilot_cache()

    def make_fleet(self, instance_id, start, end, fleet_type="non_strategic"):
        fleet = EveFleet.objects.create(
            start_time=start, type=fleet_type, created_by=self.user
        )
        instance = EveFleetInstance.objects.create(
            id=instance_id, eve_fleet=fleet
        )
        EveFleetInstance.objects.filter(pk=instance.pk).update(
            start_time=start, end_time=end, last_updated=end or self.now
        )
        return fleet

    def at(self, minutes):
        return self.start + timedelta(minutes=minutes)

    def zkill_entry(self, killmail_id, minutes, attacker_id_base):
        raw = make_killmail_payload(
            killmail_id,
            solar_system_id=JITA,
            killmail_time=self.at(minutes),
            attacker_id_base=attacker_id_base,
            attacker_count=2,
        )["killmail"]
        raw["killmail_time"] = raw["killmail_time"].replace("+00:00", "Z")
        return {**raw, "zkb": {"hash": f"h{killmail_id}", "totalValue": 9}}

    def test_fleets_pick_ended_unsettled_ones_only(self):
        self.make_fleet(2, self.now - timedelta(hours=1), None)
        self.make_fleet(
            3, self.now - timedelta(hours=2), self.now - timedelta(hours=1)
        )
        self.make_fleet(4, self.start, self.end, fleet_type="standing")
        settled = self.make_fleet(5, self.start, self.end)
        EveFleetFightTimeline.objects.create(
            eve_fleet=settled, settled_at=self.now
        )
        self.make_fleet(6, self.now - timedelta(days=40), self.end)

        since = self.now - timedelta(days=30)
        self.assertEqual(
            [self.fleet.id], [f.id for f in backfill_fleets(since)]
        )
        self.assertEqual(
            {self.fleet.id, settled.id},
            {f.id for f in backfill_fleets(since, force=True)},
        )

    def test_zkill_months_fill_missed_mails_then_settle(self):
        killmail(100, self.at(10), victim=4000, attackers=[2001, 5000])
        entries = [
            self.zkill_entry(300, 200, 2001),  # after the fleet
            self.zkill_entry(301, 30, 2001),  # missed, outside the warzone
            self.zkill_entry(302, 31, 9000),  # nobody from the fleet
            {
                "killmail_id": 100,
                "killmail_time": self.at(10).isoformat(),
                "victim": {"character_id": 4000},
                "attackers": [{"character_id": 2001}],
                "zkb": {"hash": "h100", "totalValue": 1},
            },
            self.zkill_entry(303, -60 * 24, 2001),  # older: stop paging
        ]
        # The alliance's month; the fleet's other groups have nothing.
        month = (
            f"allianceID/99011978/year/{self.start.year}"
            f"/month/{self.start.month}/"
        )
        urls = []

        def get(url):
            urls.append(url)
            first = month in url and url.endswith("/page/1/")
            return ZkillResponse(entries if first else [])

        with patch("fleets.helpers.fights.backfill.zkill_get", get), patch(
            "fleets.helpers.fights.backfill.time.sleep"
        ):
            stats = fleet_backfill.backfill(backfill_fleets(self.start))

        self.assertEqual(1, stats["zkill"]["added"])
        self.assertEqual(1, stats["zkill"]["known"])
        self.assertEqual(3, stats["zkill"]["outside"])
        self.assertFalse(
            any("/page/2/" in url for url in urls if month in url)
        )
        self.assertTrue(FeedKillmail.objects.filter(killmail_id=301).exists())
        self.assertFalse(FeedKillmail.objects.filter(killmail_id=302).exists())

        timeline = EveFleetFightTimeline.objects.get(eve_fleet=self.fleet)
        self.assertIsNotNone(timeline.settled_at)
        self.assertIsNotNone(timeline.swept_at)
        self.assertEqual([100, 301], [r["id"] for r in timeline.killmails])
        self.assertEqual(
            {"cards": 1, "killmails": 2},
            {
                key: stats["fleets"][self.fleet.id][key]
                for key in ("cards", "killmails")
            },
        )
        self.assertTrue(
            FeedEventFleetLink.objects.filter(
                fleet_instance_id=1, feed_event__rollup_code="fleet_kills"
            ).exists()
        )
        self.assertEqual([], backfill_fleets(self.start))

    def test_rebuildable_fleets_take_settled_and_old_fleets(self):
        live = self.make_fleet(2, self.now - timedelta(hours=1), None)
        settled = self.make_fleet(5, self.start, self.end)
        EveFleetFightTimeline.objects.create(
            eve_fleet=settled, settled_at=self.now
        )
        old = self.make_fleet(6, self.now - timedelta(days=400), self.end)
        picked = [self.fleet.id, live.id, settled.id, old.id]

        self.assertEqual(
            {self.fleet.id, settled.id, old.id},
            {f.id for f in fleet_backfill.rebuildable_fleets(picked)},
        )

    def test_task_backfills_one_fleet(self):
        # pylint: disable-next=import-outside-toplevel
        from fleets.tasks import backfill_fleet_history

        stats = {
            "zkill": {"added": 1},
            "fleets": {self.fleet.id: {"cards": 1}},
        }
        with patch(
            "fleets.helpers.fights.backfill.backfill", return_value=stats
        ) as run:
            live = self.make_fleet(2, self.now - timedelta(hours=1), None)
            result = backfill_fleet_history([self.fleet.id, live.id])
        run.assert_called_once()
        self.assertEqual(
            [self.fleet.id], [f.id for f in run.call_args.args[0]]
        )
        self.assertEqual(
            {
                "zkill": {"added": 1},
                "fleets": {str(self.fleet.id): {"cards": 1}},
            },
            result,
        )

        with patch("fleets.helpers.fights.backfill.backfill") as run:
            self.assertIsNone(backfill_fleet_history([live.id]))
        run.assert_not_called()

    def test_backfill_task_runs_on_the_intel_queue(self):
        # pylint: disable-next=import-outside-toplevel
        from app.queues import matched_route

        self.assertEqual(
            "intel", matched_route("fleets.tasks.backfill_fleet_history")
        )

    def test_admin_action_queues_eligible_fleets(self):
        self.user.is_staff = True
        self.make_superuser()
        live = self.make_fleet(2, self.now - timedelta(hours=1), None)
        client = Client()
        client.force_login(self.user)
        with patch("fleets.tasks.backfill_fleet_history.delay") as delay:
            response = client.post(
                "/admin/fleets/evefleet/",
                {
                    "action": "backfill_fleet_history_action",
                    "_selected_action": [self.fleet.id, live.id],
                },
                follow=True,
            )
        self.assertEqual(200, response.status_code)
        delay.assert_called_once_with([self.fleet.id])
        self.assertContains(
            response, "Queued the history backfill for 1 fleet(s)."
        )
        self.assertContains(response, "Skipped 1")


class MinorShipNamesTests(TestCase):
    def test_resolve_names_lists_pods_shuttles_and_corvettes(self):
        category = EveCategory.objects.create(
            id=6, name="Ship", published=True
        )
        for group_id, name, type_id, type_name in (
            (29, "Capsule", CAPSULE, "Capsule"),
            (31, "Shuttle", SHUTTLE, "Minmatar Shuttle"),
            (237, "Corvette", VELATOR, "Velator"),
            (25, "Frigate", RIFTER, "Rifter"),
        ):
            group = EveGroup.objects.create(
                id=group_id, name=name, eve_category=category, published=True
            )
            EveType.objects.create(
                id=type_id, name=type_name, eve_group=group, published=True
            )
        rows = [
            pickings(n, "17:05:00", ship=ship, pod=ship == CAPSULE)
            for n, ship in enumerate((CAPSULE, SHUTTLE, VELATOR, RIFTER), 1)
        ]

        names = resolve_names(rows, Counter(), None)

        self.assertEqual(
            sorted([CAPSULE, SHUTTLE, VELATOR]), names["minor_ships"]
        )


class RecutRecentMigrationTests(TestCase):
    """fleets 0074: the five latest timelines lose their pod skirmishes."""

    def setUp(self):
        super().setUp()
        disconnect_fleet_signals()
        category = EveCategory.objects.create(
            id=6, name="Ship", published=True
        )
        shuttles = EveGroup.objects.create(
            id=31, name="Shuttle", eve_category=category, published=True
        )
        EveType.objects.create(
            id=SHUTTLE,
            name="Minmatar Shuttle",
            eve_group=shuttles,
            published=True,
        )
        self.migration = importlib.import_module(
            "fleets.migrations.0074_recut_recent_fight_skirmishes"
        )

    def timeline(self, days_ago):
        fleet = EveFleet.objects.create(
            start_time=START - timedelta(days=days_ago),
            type="non_strategic",
            status="complete",
            created_by=self.user,
        )
        rows = [
            pickings(1, "17:05:00", ship=SHUTTLE),
            pickings(2, "17:05:20", ship=SHUTTLE),
            pickings(3, "17:05:40", pod=True),
            *fleet_2405_rows(),
        ]
        names = {"our_groups": [99011978]}
        EveFleetFightEdit.objects.create(
            eve_fleet=fleet,
            kind="split",
            start=datetime(2026, 10, 18, 18, 44, 47, tzinfo=UTC),
        )
        return EveFleetFightTimeline.objects.create(
            eve_fleet=fleet,
            killmails=rows,
            names=names,
            payload=cut(rows),
        )

    def test_recuts_the_five_latest_and_keeps_edits(self):
        timelines = [self.timeline(days_ago) for days_ago in range(6)]
        self.assertEqual("skirmish", timelines[0].payload["rounds"][0]["kind"])

        self.migration.recut_recent(django_apps, None)

        for timeline in timelines:
            timeline.refresh_from_db()
        latest, oldest = timelines[0], timelines[5]
        self.assertEqual([SHUTTLE], latest.names["minor_ships"])
        self.assertEqual("17:17", latest.payload["rounds"][0]["start"][11:16])
        self.assertEqual(
            1,
            len([r for r in latest.payload["rounds"] if r["split_edit_ids"]]),
        )
        self.assertEqual("17:05", oldest.payload["rounds"][0]["start"][11:16])
        self.assertNotIn("minor_ships", oldest.names)

    def test_no_timelines_is_a_no_op(self):
        self.migration.recut_recent(django_apps, None)

        self.assertFalse(EveFleetFightTimeline.objects.exists())
