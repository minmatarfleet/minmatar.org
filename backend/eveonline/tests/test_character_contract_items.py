"""Contract items: the ``contract_items`` character sync section, and the
full sync queued when a token is re-added."""

import dataclasses
from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from eveonline import character_sync
from eveonline.client import EsiResponse
from eveonline.helpers.characters import contract_items
from eveonline.models import (
    EveCharacter,
    EveCharacterContract,
    EveCharacterContractItem,
    EveCharacterSyncState,
)

ITEMS = [
    {
        "record_id": 1,
        "type_id": 587,
        "quantity": 2,
        "is_included": True,
        "is_singleton": False,
    },
    {
        "record_id": 2,
        "type_id": 34,
        "quantity": 1000,
        "is_included": False,
        "is_singleton": False,
        "raw_quantity": -1,
    },
]


def ok(rows=None):
    return EsiResponse(response_code=0, data=ITEMS if rows is None else rows)


@mock.patch("eveonline.helpers.characters.contract_items.EsiClient")
class ContractItemsTestCase(TestCase):
    def setUp(self):
        self.character = EveCharacter.objects.create(
            character_id=101, character_name="Pilot"
        )

    def contract(self, contract_id, days_ago=0, **fields):
        return EveCharacterContract.objects.create(
            contract_id=contract_id,
            character=self.character,
            type="item_exchange",
            status=fields.pop("status", "finished"),
            issuer_id=101,
            date_issued=timezone.now() - timedelta(days=days_ago),
            **fields,
        )

    def calls(self, client):
        return [
            c.args[0]
            for c in client.return_value.get_character_contract_items.call_args_list
        ]

    def test_reads_items_and_marks_the_contract_read(self, client):
        contract = self.contract(10)
        client.return_value.get_character_contract_items.return_value = ok()

        result = contract_items.update_character_contract_items(101)

        self.assertEqual({"read": 1, "items": 2, "left": 0}, result)
        contract.refresh_from_db()
        self.assertIsNotNone(contract.items_fetched_at)
        asked = EveCharacterContractItem.objects.get(record_id=2)
        self.assertEqual(
            (34, 1000, False, -1),
            (
                asked.type_id,
                asked.quantity,
                asked.is_included,
                asked.raw_quantity,
            ),
        )

    def test_read_contracts_and_deleted_ones_are_not_asked_for(self, client):
        self.contract(10, items_fetched_at=timezone.now())
        self.contract(11, status="deleted")
        self.contract(12)
        client.return_value.get_character_contract_items.return_value = ok()

        contract_items.update_character_contract_items(101)

        self.assertEqual([12], self.calls(client))

    def test_contracts_esi_no_longer_lists_are_left_alone(self, client):
        # Two stale headers (one still "outstanding", as an expired contract
        # stays) and one the contracts list returned lately.
        self.contract(10, days_ago=45)
        self.contract(11, days_ago=45, status="outstanding")
        self.contract(12, days_ago=45, status="in_progress")
        EveCharacterContract.objects.filter(pk__in=[10, 11]).update(
            updated_at=timezone.now() - timedelta(days=3)
        )
        client.return_value.get_character_contract_items.return_value = ok()

        result = contract_items.update_character_contract_items(101)

        self.assertEqual([12], self.calls(client))
        self.assertEqual(0, result["left"])

    def test_a_low_esi_error_budget_stops_before_calling(self, client):
        self.contract(10)
        with mock.patch.object(
            contract_items.esi_budget, "error_budget", return_value=5
        ):
            result = contract_items.update_character_contract_items(101)
        client.return_value.get_character_contract_items.assert_not_called()
        self.assertEqual({"read": 0, "items": 0, "left": 1}, result)

    def test_newest_first_and_capped_per_run(self, client):
        self.contract(10, days_ago=3)
        self.contract(11, days_ago=1)
        self.contract(12, days_ago=2)
        client.return_value.get_character_contract_items.return_value = ok()

        with mock.patch.object(contract_items, "MAX_CONTRACTS_PER_RUN", 2):
            result = contract_items.update_character_contract_items(101)

        self.assertEqual([11, 12], self.calls(client))
        self.assertEqual(1, result["left"])

    def test_a_gone_contract_is_marked_read_with_no_items(self, client):
        contract = self.contract(10)
        client.return_value.get_character_contract_items.return_value = (
            EsiResponse(response_code=404)
        )

        result = contract_items.update_character_contract_items(101)

        self.assertEqual({"read": 1, "items": 0, "left": 0}, result)
        contract.refresh_from_db()
        self.assertIsNotNone(contract.items_fetched_at)

    def test_a_rate_or_server_refusal_stops_the_run(self, client):
        for code in (420, 429, 502, 906):
            with self.subTest(code=code):
                EveCharacterContract.objects.all().delete()
                self.contract(10, days_ago=1)
                self.contract(11, days_ago=2)
                esi = client.return_value.get_character_contract_items
                esi.reset_mock()
                esi.return_value = EsiResponse(response_code=code)

                result = contract_items.update_character_contract_items(101)

                self.assertEqual(1, esi.call_count)
                self.assertEqual({"read": 0, "items": 0, "left": 2}, result)
                self.assertFalse(
                    EveCharacterContract.objects.filter(
                        items_failures__gt=0
                    ).exists()
                )

    def test_a_refused_contract_goes_last_and_is_given_up(self, client):
        self.contract(10, days_ago=1)
        self.contract(11, days_ago=2)
        esi = client.return_value.get_character_contract_items
        esi.side_effect = lambda cid: (
            EsiResponse(response_code=403) if cid == 10 else ok()
        )

        first = contract_items.update_character_contract_items(101)

        self.assertEqual([10, 11], self.calls(client))
        self.assertEqual({"read": 1, "items": 2, "left": 1}, first)
        self.assertEqual(
            1, EveCharacterContract.objects.get(pk=10).items_failures
        )

        for _ in range(contract_items.MAX_FAILURES - 1):
            contract_items.update_character_contract_items(101)

        refused = EveCharacterContract.objects.get(pk=10)
        self.assertIsNotNone(refused.items_fetched_at)
        self.assertFalse(refused.items.exists())
        self.assertEqual(
            contract_items.MAX_FAILURES,
            esi.call_args_list.count(mock.call(10)),
        )

    def test_two_refusals_in_a_row_stop_the_run(self, client):
        # A token refused for everything costs two errors a run, not one
        # per contract, and only the first contract is counted.
        for contract_id in (10, 11, 12):
            self.contract(contract_id, days_ago=contract_id)
        esi = client.return_value.get_character_contract_items
        esi.return_value = EsiResponse(response_code=403)

        result = contract_items.update_character_contract_items(101)

        self.assertEqual([10, 11], self.calls(client))
        self.assertEqual({"read": 0, "items": 0, "left": 3}, result)
        self.assertEqual(
            [1, 0, 0],
            list(
                EveCharacterContract.objects.order_by("pk").values_list(
                    "items_failures", flat=True
                )
            ),
        )

    def test_contracts_that_failed_before_go_last(self, client):
        self.contract(10, days_ago=1, items_failures=1)
        self.contract(11, days_ago=2)
        client.return_value.get_character_contract_items.return_value = ok()

        contract_items.update_character_contract_items(101)

        self.assertEqual([11, 10], self.calls(client))

    def test_a_repeated_record_is_stored_once(self, client):
        self.contract(10)
        client.return_value.get_character_contract_items.return_value = ok(
            [*ITEMS, ITEMS[0]]
        )
        self.assertEqual(
            2, contract_items.update_character_contract_items(101)["items"]
        )

    def test_suspended_character_is_skipped(self, client):
        EveCharacter.objects.filter(pk=self.character.pk).update(
            esi_suspended=True
        )
        self.assertEqual(
            {}, contract_items.update_character_contract_items(101)
        )
        client.assert_not_called()


class ContractItemsSectionTestCase(TestCase):
    def setUp(self):
        self.character = EveCharacter.objects.create(
            character_id=101, character_name="Pilot"
        )

    def test_section_runs_after_contracts_with_the_contracts_scope(self):
        names = [s.name for s in character_sync.SECTIONS]
        self.assertEqual(
            names.index(character_sync.CONTRACTS) + 1,
            names.index(character_sync.CONTRACT_ITEMS),
        )
        self.assertEqual(
            (("esi-contracts.read_character_contracts.v1",),),
            character_sync.SECTIONS_BY_NAME[
                character_sync.CONTRACT_ITEMS
            ].scopes,
        )

    def test_a_handled_refusal_does_not_fail_the_section(self):
        section = character_sync.SECTIONS_BY_NAME[
            character_sync.CONTRACT_ITEMS
        ]

        def run(_):
            EsiResponse(response_code=404)
            EsiResponse(response_code=0)

        # pylint: disable-next=protected-access
        outcome, detail = character_sync._run_section(
            self.character, dataclasses.replace(section, run=run)
        )
        self.assertEqual((character_sync.Outcome.OK, ""), (outcome, detail))

    def test_a_backlog_brings_the_section_back_soon(self):
        section = character_sync.SECTIONS_BY_NAME[
            character_sync.CONTRACT_ITEMS
        ]
        # pylint: disable-next=protected-access
        stamp = character_sync._stamp_timing
        now = timezone.now()
        self.assertEqual(
            section.interval,
            stamp(
                self.character,
                section,
                character_sync.Outcome.OK,
                section.interval,
                now,
            )[0],
        )
        EveCharacterContract.objects.create(
            contract_id=10,
            character=self.character,
            type="courier",
            status="outstanding",
            issuer_id=101,
        )
        self.assertEqual(
            character_sync.CONTRACT_ITEMS_BACKLOG_INTERVAL,
            stamp(
                self.character,
                section,
                character_sync.Outcome.OK,
                section.interval,
                now,
            )[0],
        )

    def test_queue_full_sync_queues_the_fetch_without_marking_due(self):
        # The scheduler must not see the rows as due, or it would race the
        # fetch with a second run of the same sections.
        later = timezone.now() + timedelta(days=1)
        for name in (character_sync.WALLET, character_sync.CONTRACT_ITEMS):
            EveCharacterSyncState.objects.create(
                character=self.character, section=name, next_due_at=later
            )
        with mock.patch(
            "eveonline.tasks.update_character_urgent.apply_async"
        ) as queue:
            character_sync.queue_full_sync(self.character)

        queue.assert_called_once()
        self.assertEqual([101], queue.call_args.kwargs["args"])
        self.assertEqual(
            2,
            EveCharacterSyncState.objects.filter(
                character=self.character, next_due_at=later
            ).count(),
        )

    def test_the_urgent_fetch_names_every_section(self):
        # Named sections run even when keep_interval_when_forced would skip
        # them (wallet, orders): an applicant's re-auth reads them all.
        tasks = "eveonline.tasks.characters"
        with mock.patch(
            f"{tasks}.get_esi_downtime_countdown", return_value=0
        ), mock.patch(f"{tasks}.refresh_character_public_data"), mock.patch(
            f"{tasks}.character_sync.run_character_sync"
        ) as run:
            from eveonline.tasks import (  # pylint: disable=import-outside-toplevel
                update_character_urgent,
            )

            update_character_urgent.run(101)

        self.assertEqual(
            list(character_sync.SECTIONS_BY_NAME),
            list(run.call_args.kwargs["sections"]),
        )
        self.assertTrue(run.call_args.kwargs["force"])
