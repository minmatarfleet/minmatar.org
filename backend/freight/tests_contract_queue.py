"""Who sees which open freight contracts, and in what order (#3371)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import auth_headers
from eveonline.models import EveCharacter, EveCorporation
from freight.models import (
    FREIGHT_CONTRACT_TYPE,
    FREIGHT_CORPORATION_ID,
    FREIGHT_TRIBE_GROUP_CODE,
    FreightContract,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

CONTRACTS_URL = "/api/freight/contracts"
HISTORY_URL = "/api/freight/contracts/history"


def make_hauler(user):
    """Make the user an active member of the Freighters tribe group."""
    tribe, _ = Tribe.objects.get_or_create(
        slug="supply", defaults={"name": "Supply"}
    )
    group, _ = TribeGroup.objects.get_or_create(
        code=FREIGHT_TRIBE_GROUP_CODE,
        defaults={"tribe": tribe, "name": "Freighters"},
    )
    clear_feature_cache()
    SyncCommand().handle()
    clear_feature_cache()
    TribeGroupMembership.objects.create(
        user=user,
        tribe_group=group,
        status=TribeGroupMembership.STATUS_ACTIVE,
    )
    clear_feature_cache()


class FreightContractQueueTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        public_data = patch("eveonline.signals.update_character_public_data")
        public_data.start()
        self.addCleanup(public_data.stop)
        self.addCleanup(clear_feature_cache)
        self.corp = EveCorporation.objects.create(
            corporation_id=FREIGHT_CORPORATION_ID,
            name="Freight Corp",
            ticker="FRT",
        )
        self.requester = User.objects.create(username="requester")
        EveCharacter.objects.create(
            character_id=81001, character_name="Main", user=self.requester
        )
        EveCharacter.objects.create(
            character_id=81002, character_name="Alt", user=self.requester
        )
        self.hauler = User.objects.create(username="hauler")
        make_hauler(self.hauler)
        self.now = timezone.now()

    def _contract(self, contract_id, *, issuer_id=99999, hours_ago=1, **kw):
        defaults = {
            "status": "outstanding",
            "title": "",
            "reward": 10_000_000,
        }
        defaults.update(kw)
        return FreightContract.objects.create(
            contract_id=contract_id,
            corporation=self.corp,
            type=FREIGHT_CONTRACT_TYPE,
            assignee_id=FREIGHT_CORPORATION_ID,
            issuer_id=issuer_id,
            start_location_id=100001,
            end_location_id=100002,
            date_issued=self.now - timedelta(hours=hours_ago),
            **defaults,
        )

    def _ids(self, **headers):
        response = self.client.get(CONTRACTS_URL, **headers)
        self.assertEqual(response.status_code, 200)
        return [row["contract_id"] for row in response.json()]

    def test_requesters_see_only_their_own_contracts(self):
        self._contract(1, issuer_id=81001)
        self._contract(2, issuer_id=81002)
        self._contract(3, issuer_id=99999)

        self.assertCountEqual(
            self._ids(**auth_headers(self.requester)), [1, 2]
        )
        self.assertEqual(self._ids(**auth_headers(self.user)), [])
        self.assertEqual(self._ids(), [])

    def test_haulers_freight_managers_and_superusers_see_every_contract(self):
        self._contract(1, issuer_id=81001)
        self._contract(2, issuer_id=99999)
        self.assertCountEqual(self._ids(**auth_headers(self.hauler)), [1, 2])

        self.make_superuser()
        self.assertCountEqual(self._ids(**auth_headers(self.user)), [1, 2])

        manager = User.objects.create(username="manager")
        with patch(
            "freight.helpers.permissions.can_use_feature",
            side_effect=lambda user, code: code == "freight.manage",
        ):
            self.assertCountEqual(self._ids(**auth_headers(manager)), [1, 2])

    def test_express_and_urgent_first_then_oldest_first(self):
        self._contract(1, hours_ago=1)
        self._contract(2, hours_ago=5)
        self._contract(3, hours_ago=2, title="EXPRESS", reward=200_000_000)
        self._contract(4, hours_ago=4, title="EXPRESS", reward=200_000_000)
        # Taken already: below everything still waiting for a hauler.
        self._contract(5, hours_ago=9, status="in_progress")
        # Says EXPRESS but doesn't pay the fee: an ordinary contract.
        self._contract(6, hours_ago=3, title="EXPRESS")

        self.assertEqual(
            self._ids(**auth_headers(self.hauler)), [4, 3, 2, 6, 1, 5]
        )

    def test_response_carries_the_expiry_date(self):
        expires = self.now + timedelta(hours=5)
        self._contract(1, date_expired=expires)
        self._contract(2)

        rows = {
            row["contract_id"]: row
            for row in self.client.get(
                CONTRACTS_URL, **auth_headers(self.hauler)
            ).json()
        }
        self.assertEqual(rows[1]["date_expired"], expires.isoformat())
        self.assertIsNone(rows[2]["date_expired"])

    def _row(self, url=CONTRACTS_URL, **headers):
        response = self.client.get(url, **headers)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        (row,) = body["items"] if url == HISTORY_URL else body
        return row

    def test_requesters_get_no_amounts_on_their_open_contract(self):
        self._contract(1, issuer_id=81001, collateral=900, volume=50)
        row = self._row(**auth_headers(self.requester))
        self.assertIsNone(row["reward"])
        self.assertIsNone(row["collateral"])
        self.assertEqual(row["volume"], 50)
        # Where it goes stays: the queue row shows it to everyone.
        self.assertEqual(row["start_location_name"], "Structure")
        self.assertEqual(row["end_location_name"], "Structure")

        row = self._row(**auth_headers(self.hauler))
        self.assertEqual((row["reward"], row["collateral"]), (10_000_000, 900))

    def test_history_keeps_its_details_for_those_who_see_every_contract(self):
        self._contract(
            1,
            issuer_id=81001,
            status="finished",
            title="EXPRESS",
            reward=200_000_000,
            collateral=900,
            volume=50,
            date_completed=self.now,
        )
        details = (
            "start_location_name",
            "end_location_name",
            "reward",
            "collateral",
            "date_completed",
            "updated_at",
        )
        # Not even for the pilot who issued it.
        for headers in (
            {},
            auth_headers(self.user),
            auth_headers(self.requester),
        ):
            row = self._row(HISTORY_URL, **headers)
            self.assertEqual({row[key] for key in details}, {None})
            self.assertEqual(row["volume"], 50)
            self.assertEqual(row["issuer_character_name"], "Main")
            self.assertEqual(row["status"], "finished")
            # Express would give the reward away.
            self.assertEqual(row["kind"], "standard")

        row = self._row(HISTORY_URL, **auth_headers(self.hauler))
        self.assertEqual(row["kind"], "express")
        for key in details:
            self.assertIsNotNone(row[key], key)
