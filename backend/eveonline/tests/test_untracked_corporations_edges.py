"""Adversarial edge cases for untracked corporations (tracked=False) and
the corporation names kept for pilots' histories."""

from datetime import timedelta
from unittest.mock import patch

import factory
from django.core.cache import cache
from django.db.models import signals
from django.test import override_settings
from django.utils import timezone

from app.test import TestCase
from eveonline.client import EsiResponse
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.helpers.characters.corporation_history import (
    corporation_history_ids_without_a_name,
    store_corporation_names,
    sync_character_corporation_history,
)
from eveonline.helpers.corporations.slugs import corporation_for_slug
from eveonline.helpers.corporations.update import (
    sync_alliance_corporations_from_esi,
)
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCorporation,
)
from eveonline.tasks import characters as character_tasks
from eveonline.tasks.corporations import update_corporation

ESI_PUBLIC = "eveonline.helpers.characters.corporation_history.esi_public"
POPULATE_ESI = "eveonline.models.corporations.EsiClient"
CORPORATIONS_URL = "/api/eveonline/corporations/corporations"
MILITIA_ID = 1000182


def _answer(category_by_id, names=None):
    """A fake /universe/names/ that 404s the whole call on any id not in
    category_by_id, else answers each id with its category."""

    def resolve(ids):
        if any(i not in category_by_id for i in ids):
            return EsiResponse(response_code=404)
        return EsiResponse(
            response_code=200,
            data=[
                {
                    "id": i,
                    "name": (names or {}).get(i, f"Name {i}"),
                    "category": category_by_id[i],
                }
                for i in ids
            ],
        )

    return resolve


@override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
class NamesEdgeTests(TestCase):
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        super().setUp()
        self.character = EveCharacter.objects.create(
            character_id=91000502,
            character_name="Edge Pilot",
            corporation_id=98638996,
        )
        esi = patch(ESI_PUBLIC)
        self.esi = esi.start().return_value
        self.addCleanup(esi.stop)
        self.names = self.esi.resolve_universe_names

    def _history(self, rows):
        """rows: list of (corporation_id, is_deleted)."""
        self.esi.get_character_corporation_history.return_value = EsiResponse(
            response_code=200,
            data=[
                {
                    "record_id": index + 1,
                    "corporation_id": corporation_id,
                    "is_deleted": deleted,
                    "start_date": (
                        timezone.now() - timedelta(days=30 * (index + 1))
                    ).isoformat(),
                }
                for index, (corporation_id, deleted) in enumerate(rows)
            ],
        )
        self.esi.get_corporation_alliance_history.return_value = EsiResponse(
            response_code=200, data=[]
        )

    def test_duplicate_ids_make_one_row_and_one_lookup(self):
        self.names.side_effect = _answer({98100001: "corporation"})

        stored = store_corporation_names([98100001, 98100001, 98100001])

        self.assertEqual(1, stored)
        self.assertEqual(
            1, EveCorporation.objects.filter(corporation_id=98100001).count()
        )
        self.assertEqual(1, self.names.call_count)
        asked = self.names.call_args[0][0]
        self.assertEqual(len(set(asked)), len(asked))

    def test_a_second_run_is_a_no_op(self):
        self.names.side_effect = _answer({98100002: "corporation"})
        store_corporation_names([98100002])
        self.names.reset_mock()

        self.assertEqual(0, store_corporation_names([98100002]))

        self.names.assert_not_called()
        self.assertEqual(
            1, EveCorporation.objects.filter(corporation_id=98100002).count()
        )

    def test_an_empty_list_costs_nothing(self):
        self.assertEqual(0, store_corporation_names([]))
        self.names.assert_not_called()

    def test_a_mix_of_non_corporations_and_a_404_stores_only_corporations(
        self,
    ):
        self.names.side_effect = _answer(
            {98100010: "corporation", 98100011: "character"}
        )

        stored = store_corporation_names([98100010, 98100011, 98100012])

        self.assertEqual(1, stored)
        self.assertEqual(
            [98100010],
            list(
                EveCorporation.objects.values_list("corporation_id", flat=True)
            ),
        )

    def test_a_whole_batch_of_non_corporations_stores_nothing(self):
        self.names.side_effect = _answer(
            {98100020: "character", 98100021: "alliance"}
        )

        self.assertEqual(0, store_corporation_names([98100020, 98100021]))

        self.assertFalse(EveCorporation.objects.exists())

    def test_a_non_corporation_answer_does_not_name_an_existing_blank_row(
        self,
    ):
        EveCorporation.objects.create(corporation_id=98100030, name="")
        self.names.side_effect = _answer({98100030: "character"})

        self.assertEqual(0, store_corporation_names([98100030]))

        self.assertEqual(
            "", EveCorporation.objects.get(corporation_id=98100030).name
        )

    def test_a_named_tracked_row_is_never_renamed_by_esi(self):
        EveCorporation.objects.create(corporation_id=98100031, name="Ours")
        self.names.side_effect = _answer(
            {98100031: "corporation"}, {98100031: "Theirs"}
        )

        store_corporation_names([98100031, 98100032])

        self.assertEqual(
            "Ours", EveCorporation.objects.get(corporation_id=98100031).name
        )
        for call in self.names.call_args_list:
            self.assertNotIn(98100031, call[0][0])

    def test_a_blank_tracked_row_named_by_esi_keeps_its_fields_and_page(
        self,
    ):
        row = EveCorporation.objects.create(
            corporation_id=98100033, name="", ticker="TKR", member_count=7
        )
        self.names.side_effect = _answer(
            {98100033: "corporation"}, {98100033: "Newly Named"}
        )

        store_corporation_names([98100033])

        row.refresh_from_db()
        self.assertEqual("Newly Named", row.name)
        self.assertTrue(row.tracked)
        self.assertEqual("TKR", row.ticker)
        self.assertEqual(7, row.member_count)
        self.assertEqual(row.pk, corporation_for_slug("newly-named").pk)

    def test_a_name_of_exactly_255_chars_is_kept_whole(self):
        self.names.side_effect = _answer(
            {98100034: "corporation"}, {98100034: "N" * 255}
        )

        store_corporation_names([98100034])

        self.assertEqual(
            "N" * 255,
            EveCorporation.objects.get(corporation_id=98100034).name,
        )

    def test_a_whitespace_only_name_is_not_stored(self):
        self.names.return_value = EsiResponse(
            response_code=200,
            data=[{"id": 98100035, "name": "   ", "category": "corporation"}],
        )

        store_corporation_names([98100035])

        self.assertFalse(
            EveCorporation.objects.filter(corporation_id=98100035)
            .exclude(name="")
            .exists()
        )

    def test_an_answer_for_an_id_not_asked_about_is_not_stored(self):
        self.names.return_value = EsiResponse(
            response_code=200,
            data=[
                {"id": 98100036, "name": "Asked", "category": "corporation"},
                {"id": 98100037, "name": "Stray", "category": "corporation"},
            ],
        )

        store_corporation_names([98100036])

        self.assertFalse(
            EveCorporation.objects.filter(corporation_id=98100037).exists()
        )

    def test_a_null_or_malformed_answer_never_raises(self):
        for data in (None, [], [{"id": 98100038}]):
            with self.subTest(data=data):
                self.names.return_value = EsiResponse(
                    response_code=200, data=data
                )
                self.assertEqual(0, store_corporation_names([98100038]))
        self.assertFalse(EveCorporation.objects.exists())

    def test_the_militia_corporation_is_never_asked_even_beside_others(self):
        self.names.side_effect = _answer({98100040: "corporation"})

        store_corporation_names([MILITIA_ID, 98100040])

        self.names.assert_called_once_with([98100040])

    def test_a_sync_with_only_deleted_history_makes_no_lookup(self):
        self._history([(98100050, True), (98100051, True)])

        self.assertTrue(sync_character_corporation_history(self.character))

        self.names.assert_not_called()
        self.assertEqual(
            2,
            EveCharacterCorporationHistory.objects.filter(
                character=self.character
            ).count(),
        )

    def test_a_forced_resync_is_idempotent(self):
        self._history([(98100060, False), (98100061, False)])
        self.names.side_effect = _answer(
            {98100060: "corporation", 98100061: "corporation"}
        )
        self.assertTrue(sync_character_corporation_history(self.character))
        self.names.reset_mock()

        self.assertTrue(
            sync_character_corporation_history(self.character, force=True)
        )

        self.names.assert_not_called()
        self.assertEqual(2, EveCorporation.objects.count())
        self.assertEqual(
            2,
            EveCharacterCorporationHistory.objects.filter(
                character=self.character
            ).count(),
        )

    def test_a_sync_survives_the_names_call_returning_garbage(self):
        self._history([(98100062, False)])
        self.names.side_effect = ValueError("not json")

        self.assertTrue(sync_character_corporation_history(self.character))

        self.assertFalse(EveCorporation.objects.exists())


class UntrackedListingEdgeTests(TestCase):
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        super().setUp()
        cache.clear()
        self.alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            name="Minmatar Fleet Alliance",
            ticker="FL33T",
        )
        self.ours = EveCorporation.objects.create(
            corporation_id=98200001,
            name="Ours",
            alliance=self.alliance,
        )
        self.untracked = EveCorporation.objects.create(
            corporation_id=98200002,
            name="Quiet Shell",
            tracked=False,
            recruitment_active=False,
            alliance=self.alliance,
        )

    def test_no_listing_type_ever_includes_an_untracked_corporation(self):
        for query in (
            "",
            "?corporation_type=alliance",
            "?corporation_type=associate",
            "?corporation_type=militia",
        ):
            with self.subTest(query=query):
                response = self.client.get(CORPORATIONS_URL + query)
                self.assertEqual(200, response.status_code)
                ids = [row["corporation_id"] for row in response.json()]
                self.assertNotIn(98200002, ids)

    def test_an_untracked_row_with_an_alliance_is_still_not_listed(self):
        response = self.client.get(
            CORPORATIONS_URL + "?corporation_type=alliance"
        )

        self.assertEqual(
            [98200001], [r["corporation_id"] for r in response.json()]
        )

    def test_flipping_tracked_back_on_lists_it_again(self):
        EveCorporation.objects.filter(pk=self.untracked.pk).update(
            tracked=True
        )

        response = self.client.get(CORPORATIONS_URL)

        self.assertIn(98200002, [r["corporation_id"] for r in response.json()])

    def test_a_blank_named_untracked_row_has_no_slug_match(self):
        EveCorporation.objects.filter(pk=self.untracked.pk).update(name="")
        self.assertIsNone(corporation_for_slug(""))

    def test_a_same_named_tracked_and_untracked_pair_resolves_to_tracked(
        self,
    ):
        EveCorporation.objects.create(
            corporation_id=98200003, name="Quiet Shell", tracked=True
        )

        found = corporation_for_slug("quiet-shell")

        self.assertIsNotNone(found)
        self.assertEqual(98200003, found.corporation_id)

    def test_the_default_for_a_new_row_is_tracked(self):
        row = EveCorporation.objects.create(corporation_id=98200004, name="N")
        self.assertTrue(row.tracked)
        self.assertTrue(
            EveCorporation._meta.get_field("tracked").db_default is True
        )


class UntrackedSyncEdgeTests(TestCase):
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        super().setUp()
        self.alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            name="Minmatar Fleet Alliance",
            ticker="FL33T",
        )
        self.shell = EveCorporation.objects.create(
            corporation_id=98300001,
            name="Shell",
            tracked=False,
            recruitment_active=False,
        )
        self.addCleanup(patch.stopall)

    def test_an_untracked_update_with_a_failing_esi_never_raises_or_deletes(
        self,
    ):
        with patch(POPULATE_ESI) as esi:
            esi.return_value.get_corporation.side_effect = RuntimeError("x")
            update_corporation(98300001)

        esi.assert_not_called()
        self.assertTrue(
            EveCorporation.objects.filter(corporation_id=98300001).exists()
        )

    def test_promotion_when_populate_fails_does_not_crash_the_sync(self):
        alliance_esi = patch(
            "eveonline.helpers.corporations.update.EsiClient"
        ).start()
        alliance_esi.return_value.get_alliance_corporations.return_value = (
            EsiResponse(response_code=200, data=[98300001])
        )
        populate_esi = patch(POPULATE_ESI).start()
        populate_esi.return_value.get_corporation.return_value = EsiResponse(
            response_code=502
        )

        try:
            sync_alliance_corporations_from_esi()
        except Exception as error:  # pylint: disable=broad-except
            self.fail(f"the alliance sync raised {error!r}")

        # Never deleted, whichever way the promotion went.
        self.assertTrue(
            EveCorporation.objects.filter(corporation_id=98300001).exists()
        )

    def test_a_corporation_in_our_alliance_with_no_row_is_tracked(self):
        alliance_esi = patch(
            "eveonline.helpers.corporations.update.EsiClient"
        ).start()
        alliance_esi.return_value.get_alliance_corporations.return_value = (
            EsiResponse(response_code=200, data=[98300002])
        )
        populate_esi = patch(POPULATE_ESI).start()
        populate_esi.return_value.get_corporation.return_value = EsiResponse(
            response_code=200,
            data={
                "name": "Brand New",
                "ticker": "NEW",
                "member_count": 3,
                "ceo_id": 0,
                "alliance_id": MINMATAR_FLEET_ALLIANCE_ID,
            },
        )

        sync_alliance_corporations_from_esi()

        row = EveCorporation.objects.get(corporation_id=98300002)
        self.assertTrue(row.tracked)

    def test_an_untracked_row_outside_our_alliances_stays_untracked(self):
        alliance_esi = patch(
            "eveonline.helpers.corporations.update.EsiClient"
        ).start()
        alliance_esi.return_value.get_alliance_corporations.return_value = (
            EsiResponse(response_code=200, data=[])
        )
        populate_esi = patch(POPULATE_ESI).start()

        sync_alliance_corporations_from_esi()

        populate_esi.assert_not_called()
        self.shell.refresh_from_db()
        self.assertFalse(self.shell.tracked)
        self.assertFalse(self.shell.recruitment_active)


class BackfillEdgeTests(TestCase):
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        super().setUp()
        self.character = EveCharacter.objects.create(
            character_id=91000503,
            character_name="Backfill Pilot",
            corporation_id=98400001,
        )

    def _row(self, record_id, corporation_id, deleted=False):
        return EveCharacterCorporationHistory.objects.create(
            character=self.character,
            record_id=record_id,
            corporation_id=corporation_id,
            is_deleted=deleted,
            start_date=timezone.now() - timedelta(days=record_id),
        )

    def test_ids_are_distinct_ascending_and_after_the_cursor(self):
        self._row(1, 98400030)
        self._row(2, 98400010)
        self._row(3, 98400030)
        self._row(4, 98400020)

        self.assertEqual(
            [98400010, 98400020, 98400030],
            list(corporation_history_ids_without_a_name()),
        )
        self.assertEqual(
            [98400030],
            list(corporation_history_ids_without_a_name(after=98400020)),
        )
        self.assertEqual(
            [98400010, 98400020],
            list(corporation_history_ids_without_a_name(limit=2)),
        )

    def test_named_corporations_are_left_out_but_blank_ones_are_in(self):
        self._row(1, 98400040)
        self._row(2, 98400041)
        self._row(3, 98400042)
        EveCorporation.objects.create(corporation_id=98400040, name="Named")
        EveCorporation.objects.create(
            corporation_id=98400041, name="", tracked=False
        )

        self.assertEqual(
            [98400041, 98400042],
            list(corporation_history_ids_without_a_name()),
        )

    def test_ids_with_only_deleted_rows_do_not_hold_up_the_cursor(self):
        self._row(1, 98400050, deleted=True)
        self._row(2, 98400051)

        ids = list(corporation_history_ids_without_a_name())

        self.assertNotIn(98400050, ids)
        self.assertIn(98400051, ids)

    def test_an_id_with_a_deleted_and_a_live_row_is_included_once(self):
        self._row(1, 98400060, deleted=True)
        self._row(2, 98400060)

        self.assertEqual(
            [98400060], list(corporation_history_ids_without_a_name())
        )

    def test_invalid_ids_are_never_returned(self):
        self._row(1, 0)
        self._row(2, -4)
        self._row(3, 2_147_483_648)
        self._row(4, 1000182)

        ids = list(corporation_history_ids_without_a_name())

        for bad in (0, -4, 2_147_483_648):
            self.assertNotIn(bad, ids)

    def test_an_empty_database_gives_an_empty_batch(self):
        self.assertEqual([], list(corporation_history_ids_without_a_name()))

    def test_the_task_on_an_empty_database_finishes_without_esi(self):
        with patch.object(
            character_tasks, "get_esi_downtime_countdown", return_value=0
        ), patch.object(
            character_tasks, "esi_available", return_value=True
        ), patch.object(
            character_tasks, "store_corporation_names_answered"
        ) as store:
            totals = character_tasks.backfill_corporation_history_names()

        store.assert_not_called()
        self.assertEqual("done", totals["stopped"])
        self.assertEqual(0, totals["batches"])
