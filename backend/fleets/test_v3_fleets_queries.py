"""GET /api/fleets/v3 runs the same queries however many fleets it lists
and however many tribe groups there are (#3529)."""

import json
from datetime import timedelta

from django.contrib.auth.models import Permission
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from ninja.responses import NinjaJSONEncoder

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
