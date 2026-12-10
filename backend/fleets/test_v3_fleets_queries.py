"""GET /api/fleets/v3 runs the same queries however many fleets it lists
and however many tribe groups there are (#3529)."""

import json
from datetime import timedelta

from django.contrib.auth.models import Permission, User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from ninja.responses import NinjaJSONEncoder

from eveonline.models import EveCharacter
from fleets.endpoints.helpers import make_fleet_response
from fleets.endpoints.schemas import EveFleetResponse
from fleets.models import EveFleet, EveFleetInstance
from fleets.test_group_fleets import (  # pylint: disable=unused-import
    GroupFleetTestBase,
    setUpModule,
    tearDownModule,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from tribes.models import TribeGroupChief
from tribes.tests.publishing_fixtures import make_tribe_group, make_user

ACTIVE = "/v3?fleet_filter=active"


def _as_json(fleet_response: dict) -> dict:
    """A fleet response as the API sends it."""
    return json.loads(
        json.dumps(
            EveFleetResponse.model_validate(fleet_response).model_dump(),
            cls=NinjaJSONEncoder,
        )
    )


class V3FleetsQueryCountTests(GroupFleetTestBase):
    """A member of one group, looking at the live board."""

    def setUp(self):
        super().setUp()
        clear_feature_cache()
        SyncCommand().handle()
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self._instance_id = 7000
        self._group_number = 0

    def _add_group(self):
        """Another tribe group, with a chief, the viewer is not in."""
        self._group_number += 1
        number = self._group_number
        group = make_tribe_group(
            name=f"Group {number}",
            code=f"capitals.group_{number}",
            role_id=None,
            allow_open_fleets=True,
        )
        TribeGroupChief.objects.create(
            tribe_group=group,
            region="EU",
            user=make_user(f"chief_{number}"),
        )
        return group

    def _add_live_fleets(self, count: int):
        """Group fleets open to the alliance, each tracked in game by its
        FC's main (so no alt lookup), half of them hosted by a group the
        viewer is not in."""
        for index in range(count):
            fields = {"open_to_alliance": True}
            if index % 2:
                fields["host_group"] = self._add_group()
            fleet = self.group_fleet(
                status="active",
                start_time=timezone.now() - timedelta(minutes=5),
                **fields,
            )
            self._instance_id += 1
            EveFleetInstance.objects.create(
                id=self._instance_id,
                eve_fleet=fleet,
                boss_id=self.fc.eveplayer.primary_character.character_id,
            )

    def _board(self, user=None):
        """(response body, queries) for a request with a warm feature
        snapshot, as most requests have."""
        user = user or self.member
        self.call("get", ACTIVE, user)
        with CaptureQueriesContext(connection) as queries:
            response = self.call("get", ACTIVE, user)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json(), queries

    def test_query_count_is_the_same_for_two_and_six_fleets(self):
        """Before #3529: one fleet-instance query for each fleet, and a
        chief-seat query (plus an executor lookup while the tribe has no
        chief) for each tribe group the viewer is not in."""
        self._add_live_fleets(2)
        few_body, few = self._board()
        self._add_live_fleets(4)
        many_body, many = self._board()

        self.assertEqual(len(few_body), 2)
        self.assertEqual(len(many_body), 6)
        self.assertEqual(
            len(many), len(few), [query["sql"][:120] for query in many]
        )

    def test_query_count_does_not_grow_with_tribe_groups(self):
        self._add_live_fleets(2)
        _, few = self._board()
        for _ in range(5):
            self._add_group()
        _, many = self._board()

        self.assertEqual(len(many), len(few))

    def test_each_fleet_still_carries_its_own_tracking_and_host(self):
        self._add_live_fleets(6)
        body, _ = self._board()

        self.assertEqual(len(body), 6)
        for row in body:
            fleet = EveFleet.objects.get(id=row["id"])
            instance = EveFleetInstance.objects.get(eve_fleet=fleet)
            with self.subTest(fleet=fleet.id):
                self.assertEqual(row["tracking"]["id"], instance.id)
                self.assertEqual(row["status"], "active")
                self.assertEqual(row["host_group"]["id"], fleet.host_group_id)
                self.assertIsNone(row["fleet_commander_alt_character_id"])
                # The batched lookup answers as the one-fleet lookup does.
                self.assertEqual(row, _as_json(make_fleet_response(fleet)))

    def test_a_fleet_without_an_instance_has_no_tracking(self):
        self._add_live_fleets(1)
        untracked = self.group_fleet(open_to_alliance=True)
        response = self.call("get", "/v3?fleet_filter=upcoming", self.member)

        rows = {row["id"]: row for row in response.json()}
        self.assertIsNone(rows[untracked.id]["tracking"])
        self.assertEqual(rows[untracked.id]["status"], "pending")

    def test_a_fleet_tracked_twice_lists_its_first_instance(self):
        """As ``.first()`` picked it: the lowest id, here a fleet whose FC
        restarted tracking."""
        self._add_live_fleets(1)
        fleet = EveFleet.objects.get()
        first = EveFleetInstance.objects.get(eve_fleet=fleet)
        first.end_time = timezone.now()
        first.save()
        EveFleetInstance.objects.create(
            id=first.id + 500, eve_fleet=fleet, boss_id=first.boss_id
        )
        body, _ = self._board()

        self.assertEqual([row["id"] for row in body], [fleet.id])
        self.assertEqual(body[0]["tracking"]["id"], first.id)

    def test_members_only_fleets_stay_hidden_from_other_groups(self):
        """The prefetch changes how chiefs are read, not who is one."""
        other = self._add_group()
        hidden = self.group_fleet(
            host_group=other,
            status="active",
            start_time=timezone.now() - timedelta(minutes=5),
        )
        EveFleetInstance.objects.create(id=7999, eve_fleet=hidden)
        other_chief = TribeGroupChief.objects.get(tribe_group=other).user
        other_chief.user_permissions.add(
            Permission.objects.get(codename="view_evefleet")
        )

        member_body, _ = self._board()
        chief_body, _ = self._board(other_chief)

        self.assertEqual(member_body, [])
        self.assertEqual([row["id"] for row in chief_body], [hidden.id])


class V3FleetsEdgeTests(GroupFleetTestBase):
    """Filters and odd fleets: the batched lookups answer as before."""

    def _add_group(self):
        # pylint: disable-next=protected-access
        return V3FleetsQueryCountTests._add_group(self)

    def setUp(self):
        super().setUp()
        clear_feature_cache()
        SyncCommand().handle()
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self._instance_id = 8000
        self._group_number = 0

    def _list(self, query, user=None):
        user = user or self.member
        self.call("get", query, user)
        with CaptureQueriesContext(connection) as queries:
            response = self.call("get", query, user)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json(), queries

    def _add_fleets(self, count, tracked=False, **fields):
        """Open group fleets; tracked ones are live in game."""
        fleets = []
        for _ in range(count):
            if tracked:
                fields.setdefault("status", "active")
                fields.setdefault(
                    "start_time", timezone.now() - timedelta(minutes=5)
                )
            fleet = self.group_fleet(open_to_alliance=True, **fields)
            if tracked:
                self._instance_id += 1
                EveFleetInstance.objects.create(
                    id=self._instance_id,
                    eve_fleet=fleet,
                    boss_id=self.fc.eveplayer.primary_character.character_id,
                )
            fleets.append(fleet)
        return fleets

    def _assert_rows_match_single_lookup(self, body):
        for row in body:
            fleet = EveFleet.objects.get(id=row["id"])
            with self.subTest(fleet=fleet.id):
                self.assertEqual(row, _as_json(make_fleet_response(fleet)))

    def test_zero_fleets_is_an_empty_list_for_every_filter(self):
        for name in ("active", "upcoming", "recent"):
            with self.subTest(fleet_filter=name):
                body, _ = self._list(f"/v3?fleet_filter={name}")
                self.assertEqual(body, [])

    def test_upcoming_filter_runs_the_same_queries_for_two_and_six(self):
        self._add_fleets(2)
        few_body, few = self._list("/v3?fleet_filter=upcoming")
        self._add_fleets(4)
        many_body, many = self._list("/v3?fleet_filter=upcoming")

        self.assertEqual((len(few_body), len(many_body)), (2, 6))
        self.assertEqual(len(many), len(few))
        self._assert_rows_match_single_lookup(many_body)

    def test_recent_filter_runs_the_same_queries_for_two_and_six(self):
        def finished(count):
            for fleet in self._add_fleets(
                count,
                tracked=True,
                status="complete",
                start_time=timezone.now() - timedelta(hours=3),
            ):
                EveFleetInstance.objects.filter(eve_fleet=fleet).update(
                    end_time=timezone.now() - timedelta(hours=1)
                )

        finished(2)
        few_body, few = self._list("/v3?fleet_filter=recent")
        finished(4)
        many_body, many = self._list("/v3?fleet_filter=recent")

        self.assertEqual((len(few_body), len(many_body)), (2, 6))
        self.assertEqual(len(many), len(few))
        self._assert_rows_match_single_lookup(many_body)
        for row in many_body:
            self.assertIsNotNone(row["tracking"])

    def test_host_group_filter_lists_only_that_group(self):
        self._add_fleets(3)
        other = self._add_group()
        self._add_fleets(2, host_group=other)
        query = f"/v3?fleet_filter=upcoming&host_group_id={self.group.id}"
        body, queries = self._list(query)
        self.assertEqual(len(body), 3)
        self.assertEqual(
            {row["host_group"]["id"] for row in body}, {self.group.id}
        )
        self._add_fleets(3)
        more, more_queries = self._list(query)
        self.assertEqual(len(more), 6)
        self.assertEqual(len(more_queries), len(queries))

    def test_an_ended_instance_and_a_cancelled_fleet_list_as_before(self):
        ended = self._add_fleets(1, tracked=True)[0]
        EveFleetInstance.objects.filter(eve_fleet=ended).update(
            end_time=timezone.now()
        )
        cancelled = self.group_fleet(open_to_alliance=True)
        cancelled.status = "cancelled"
        cancelled.save()
        for name in ("active", "upcoming", "recent"):
            body, _ = self._list(f"/v3?fleet_filter={name}")
            with self.subTest(fleet_filter=name):
                ids = [row["id"] for row in body]
                self.assertEqual(len(ids), len(set(ids)))
                self._assert_rows_match_single_lookup(body)
                for row in body:
                    if row["id"] == cancelled.id:
                        self.assertEqual(row["status"], "cancelled")

    def test_a_fleet_whose_creator_has_no_character_still_lists(self):
        nobody = User.objects.create_user(username="no_character")
        fleet = self.group_fleet(open_to_alliance=True, created_by=nobody)
        body, _ = self._list("/v3?fleet_filter=upcoming")

        rows = {row["id"]: row for row in body}
        self.assertIn(fleet.id, rows)
        self.assertEqual(rows[fleet.id], _as_json(make_fleet_response(fleet)))

    def test_fleets_flown_on_an_alt_name_the_alt_without_extra_queries(self):
        alt = EveCharacter.objects.create(
            character_id=91999001, character_name="FC Alt", user=self.fc
        )

        def on_alt(count):
            for fleet in self._add_fleets(count, tracked=True):
                EveFleetInstance.objects.filter(eve_fleet=fleet).update(
                    boss_id=alt.character_id
                )

        on_alt(2)
        few_body, few = self._list(ACTIVE)
        on_alt(4)
        many_body, many = self._list(ACTIVE)

        self.assertEqual((len(few_body), len(many_body)), (2, 6))
        for row in many_body:
            self.assertEqual(
                row["fleet_commander_alt_character_id"], alt.character_id
            )
        self._assert_rows_match_single_lookup(many_body)
        self.assertEqual(
            len(many),
            len(few),
            [query["sql"][:140] for query in many[len(few) - 4 :]],
        )

    def test_a_boss_who_is_another_pilots_character_is_not_named_as_the_alt(
        self,
    ):
        """The list reads every boss in one query, so it must still check
        the boss belongs to the FC: boss was passed to another pilot."""
        other = EveCharacter.objects.create(
            character_id=91999002,
            character_name="Someone Else",
            user=make_user("someone_else"),
        )
        nobody = EveCharacter.objects.create(
            character_id=91999003, character_name="Unowned"
        )
        fleets = self._add_fleets(3, tracked=True)
        for fleet, boss_id in zip(
            fleets, (other.character_id, nobody.character_id, 91999999)
        ):
            EveFleetInstance.objects.filter(eve_fleet=fleet).update(
                boss_id=boss_id
            )

        body, _ = self._list(ACTIVE)

        self.assertEqual(len(body), 3)
        for row in body:
            self.assertIsNone(row["fleet_commander_alt_character_id"])
        self._assert_rows_match_single_lookup(body)
