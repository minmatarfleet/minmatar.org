"""Tests for character corporation history sync and enrichment."""

from datetime import timedelta
from unittest.mock import patch

import factory
from django.db import IntegrityError, OperationalError
from django.db.models import signals
from django.test import override_settings
from django.utils import timezone
from esi.exceptions import ESIErrorLimitException

from app.test import TestCase
from eveonline.client import EsiResponse
from eveonline.helpers.characters import corporation_history
from eveonline.helpers.characters.affiliations import (
    update_character_with_affiliations,
)
from eveonline.helpers.characters.corporation_history import (
    alliance_id_at,
    character_corporation_history_is_stale,
    ensure_corporation_alliance_history,
    CORPORATION_ID_MAX,
    corporation_history_ids_without_a_name,
    store_corporation_names,
    sync_character_corporation_history,
)
from eveonline.helpers.characters.public_data import (
    apply_character_public_data,
    update_character_public_data,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCorporation,
    EveCorporationAllianceHistory,
)

ESI_PUBLIC = "eveonline.helpers.characters.corporation_history.esi_public"
MINMATAR_MILITIA_CORPORATION_ID = 1000182  # Tribal Liberation Force


def _history_response(rows):
    return EsiResponse(response_code=200, data=rows)


def _names_resolver(known):
    """A fake /universe/names/: 404 for the whole call when any id is
    unknown, as ESI does."""

    def resolve(ids):
        if any(i not in known for i in ids):
            return EsiResponse(response_code=404)
        return EsiResponse(
            response_code=200,
            data=[
                {"id": i, "name": known[i], "category": "corporation"}
                for i in ids
            ],
        )

    return resolve


class AllianceIdAtTests(TestCase):
    def test_picks_alliance_interval_containing_join(self):
        rows = [
            EveCorporationAllianceHistory(
                corporation_id=1,
                record_id=3,
                alliance_id=99012009,
                start_date=timezone.now() - timedelta(days=10),
            ),
            EveCorporationAllianceHistory(
                corporation_id=1,
                record_id=2,
                alliance_id=99011978,
                start_date=timezone.now() - timedelta(days=100),
            ),
            EveCorporationAllianceHistory(
                corporation_id=1,
                record_id=1,
                alliance_id=None,
                start_date=timezone.now() - timedelta(days=365),
            ),
        ]
        join = timezone.now() - timedelta(days=50)
        self.assertEqual(99011978, alliance_id_at(rows, join))


class CorporationHistorySyncTests(TestCase):
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        self.character = EveCharacter.objects.create(
            character_id=91000001,
            character_name="History Pilot",
            corporation_id=2001,
            faction_id=500002,
        )

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_ttl_skip_when_synced_recently(self):
        self.character.corporation_history_synced_at = timezone.now()
        self.character.save(update_fields=["corporation_history_synced_at"])
        EveCharacterCorporationHistory.objects.create(
            character=self.character,
            record_id=1,
            corporation_id=2001,
            start_date=timezone.now() - timedelta(days=1),
        )
        self.assertFalse(
            character_corporation_history_is_stale(self.character)
        )

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_never_synced_skipped_when_include_false(self):
        self.assertIsNone(self.character.corporation_history_synced_at)
        self.assertTrue(character_corporation_history_is_stale(self.character))
        self.assertFalse(
            character_corporation_history_is_stale(
                self.character, include_never_synced=False
            )
        )

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_stale_when_corporation_changed(self):
        self.character.corporation_history_synced_at = timezone.now()
        self.character.corporation_id = 3001
        self.character.save()
        EveCharacterCorporationHistory.objects.create(
            character=self.character,
            record_id=1,
            corporation_id=2001,
            start_date=timezone.now() - timedelta(days=1),
        )
        self.assertTrue(character_corporation_history_is_stale(self.character))

    @override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.corporation_history.esi_public")
    def test_sync_upserts_and_resolves_alliance(self, esi_public):
        join_old = timezone.now() - timedelta(days=200)
        join_new = timezone.now() - timedelta(days=30)
        client = esi_public.return_value
        client.get_character_corporation_history.return_value = (
            _history_response(
                [
                    {
                        "record_id": 10,
                        "corporation_id": 2001,
                        "start_date": join_new.isoformat(),
                    },
                    {
                        "record_id": 9,
                        "corporation_id": 1001,
                        "start_date": join_old.isoformat(),
                    },
                ]
            )
        )
        client.get_corporation_alliance_history.side_effect = [
            _history_response(
                [
                    {
                        "record_id": 1,
                        "alliance_id": 99011978,
                        "start_date": (
                            timezone.now() - timedelta(days=400)
                        ).isoformat(),
                    },
                    {
                        "record_id": 2,
                        "alliance_id": 99012009,
                        "start_date": (
                            timezone.now() - timedelta(days=50)
                        ).isoformat(),
                    },
                ]
            ),
            _history_response(
                [
                    {
                        "record_id": 1,
                        "alliance_id": 99011978,
                        "start_date": (
                            timezone.now() - timedelta(days=400)
                        ).isoformat(),
                    },
                ]
            ),
        ]

        self.assertTrue(sync_character_corporation_history(self.character))

        rows = list(
            EveCharacterCorporationHistory.objects.filter(
                character=self.character
            ).order_by("record_id")
        )
        self.assertEqual(2, len(rows))
        self.assertEqual(1001, rows[0].corporation_id)
        self.assertEqual(99011978, rows[0].alliance_id)
        self.assertEqual(2001, rows[1].corporation_id)
        self.assertEqual(99012009, rows[1].alliance_id)
        self.assertEqual(500002, rows[1].faction_id)
        self.character.refresh_from_db()
        self.assertIsNotNone(self.character.corporation_history_synced_at)

    @override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.corporation_history.esi_public")
    def test_faction_null_when_no_matching_source(self, esi_public):
        join = timezone.now() - timedelta(days=30)
        self.character.faction_id = None
        self.character.save(update_fields=["faction_id"])
        client = esi_public.return_value
        client.get_character_corporation_history.return_value = (
            _history_response(
                [
                    {
                        "record_id": 1,
                        "corporation_id": 2001,
                        "start_date": join.isoformat(),
                    }
                ]
            )
        )
        client.get_corporation_alliance_history.return_value = (
            _history_response(
                [
                    {
                        "record_id": 1,
                        "alliance_id": 111,
                        "start_date": (
                            timezone.now() - timedelta(days=100)
                        ).isoformat(),
                    }
                ]
            )
        )

        sync_character_corporation_history(self.character)
        row = EveCharacterCorporationHistory.objects.get(
            character=self.character
        )
        self.assertEqual(111, row.alliance_id)
        self.assertIsNone(row.faction_id)

    @override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.corporation_history.esi_public")
    def test_faction_not_overwritten_on_resync(self, esi_public):
        join = timezone.now() - timedelta(days=30)
        EveCharacterCorporationHistory.objects.create(
            character=self.character,
            record_id=1,
            corporation_id=2001,
            start_date=join,
            alliance_id=99011978,
            faction_id=500001,
        )
        client = esi_public.return_value
        client.get_character_corporation_history.return_value = (
            _history_response(
                [
                    {
                        "record_id": 1,
                        "corporation_id": 2001,
                        "start_date": join.isoformat(),
                    }
                ]
            )
        )
        client.get_corporation_alliance_history.return_value = (
            _history_response(
                [
                    {
                        "record_id": 1,
                        "alliance_id": 99011978,
                        "start_date": (
                            timezone.now() - timedelta(days=100)
                        ).isoformat(),
                    }
                ]
            )
        )

        sync_character_corporation_history(self.character, force=True)
        row = EveCharacterCorporationHistory.objects.get(
            character=self.character, record_id=1
        )
        self.assertEqual(500001, row.faction_id)

    @override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.corporation_history.esi_public")
    def test_alliance_cache_avoids_second_esi(self, esi_public):
        client = esi_public.return_value
        client.get_corporation_alliance_history.return_value = (
            _history_response(
                [
                    {
                        "record_id": 1,
                        "alliance_id": 99011978,
                        "start_date": (
                            timezone.now() - timedelta(days=10)
                        ).isoformat(),
                    }
                ]
            )
        )
        ensure_corporation_alliance_history(555)
        ensure_corporation_alliance_history(555)
        self.assertEqual(1, client.get_corporation_alliance_history.call_count)

    @override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.corporation_history.esi_public")
    def test_orphan_record_removed(self, esi_public):
        EveCharacterCorporationHistory.objects.create(
            character=self.character,
            record_id=99,
            corporation_id=9999,
            start_date=timezone.now() - timedelta(days=5),
        )
        join = timezone.now() - timedelta(days=1)
        client = esi_public.return_value
        client.get_character_corporation_history.return_value = (
            _history_response(
                [
                    {
                        "record_id": 1,
                        "corporation_id": 2001,
                        "start_date": join.isoformat(),
                    }
                ]
            )
        )
        client.get_corporation_alliance_history.return_value = (
            _history_response([])
        )

        sync_character_corporation_history(self.character, force=True)
        self.assertFalse(
            EveCharacterCorporationHistory.objects.filter(
                character=self.character, record_id=99
            ).exists()
        )

    @override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.corporation_history.esi_public")
    def test_history_error_skips_without_raising(self, esi_public):
        esi_public.return_value.get_character_corporation_history.return_value = EsiResponse(
            response_code=500, response="boom"
        )
        self.assertFalse(sync_character_corporation_history(self.character))
        self.assertIsNone(self.character.corporation_history_synced_at)

    @override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.corporation_history.esi_public")
    def test_error_limit_reraise(self, esi_public):
        esi_public.return_value.get_character_corporation_history.return_value = EsiResponse(
            response_code=420,
            response=ESIErrorLimitException(reset=12),
        )
        with self.assertRaises(ESIErrorLimitException):
            sync_character_corporation_history(self.character)

    @override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch(
        "eveonline.helpers.characters.public_data.sync_character_corporation_history"
    )
    @patch("eveonline.helpers.characters.public_data.esi_public")
    def test_public_data_skips_history_without_corp_change(
        self, esi_public, sync_history
    ):
        esi_public.return_value.get_character_public_data.return_value = (
            EsiResponse(
                response_code=200,
                data={
                    "name": "History Pilot",
                    "corporation_id": 2001,
                    "security_status": 1.0,
                },
            )
        )
        update_character_public_data(self.character.character_id)
        sync_history.assert_not_called()

    @override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch(
        "eveonline.helpers.characters.public_data.sync_character_corporation_history"
    )
    @patch("eveonline.helpers.characters.public_data.esi_public")
    def test_public_data_syncs_history_on_corp_change(
        self, esi_public, sync_history
    ):
        esi_public.return_value.get_character_public_data.return_value = (
            EsiResponse(
                response_code=200,
                data={
                    "name": "History Pilot",
                    "corporation_id": 9999,
                    "security_status": 1.0,
                },
            )
        )
        update_character_public_data(self.character.character_id)
        sync_history.assert_called_once()


class EsiCorporationIsAuthoritativeTests(TestCase):
    """The current corporation comes from ESI, never from cached history."""

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        self.character = EveCharacter.objects.create(
            character_id=91000011,
            character_name="Corp Mover",
            corporation_id=1000045,
        )
        now = timezone.now()
        # Cached history: was in 98838034, left for an NPC corp. It has not
        # recorded the rejoin that ESI affiliation already reports.
        EveCharacterCorporationHistory.objects.create(
            character=self.character,
            record_id=2,
            corporation_id=1000045,
            start_date=now - timedelta(days=400),
        )
        EveCharacterCorporationHistory.objects.create(
            character=self.character,
            record_id=1,
            corporation_id=98838034,
            start_date=now - timedelta(days=500),
        )

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_affiliations_apply_esi_corp_over_lagging_history(self):
        updated = update_character_with_affiliations(
            character_id=self.character.character_id,
            corporation_id=98838034,
            alliance_id=99000001,
        )
        self.character.refresh_from_db()
        self.assertTrue(updated)
        self.assertEqual(98838034, self.character.corporation_id)
        self.assertEqual(99000001, self.character.alliance_id)

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_affiliations_apply_esi_corp_when_history_shows_a_newer_join(self):
        # History has a join ESI does not report yet. ESI still wins: the
        # next affiliation run picks up the join within minutes.
        EveCharacterCorporationHistory.objects.create(
            character=self.character,
            record_id=3,
            corporation_id=98741376,
            start_date=timezone.now(),
        )
        EveCharacter.objects.filter(pk=self.character.pk).update(
            corporation_id=98741376
        )
        updated = update_character_with_affiliations(
            character_id=self.character.character_id,
            corporation_id=1000045,
        )
        self.character.refresh_from_db()
        self.assertTrue(updated)
        self.assertEqual(1000045, self.character.corporation_id)

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_public_data_applies_esi_corp_over_lagging_history(self):
        updated = apply_character_public_data(
            self.character,
            {
                "name": "Corp Mover",
                "corporation_id": 98838034,
                "security_status": 1.0,
            },
        )
        self.assertTrue(updated)
        self.assertEqual(98838034, self.character.corporation_id)
        self.assertEqual(1.0, self.character.security_status)


@override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
class CorporationNamesTests(TestCase):
    """Corporations the site has no name for are stored as untracked
    EveCorporation rows by the history sync, never by a page."""

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        super().setUp()
        self.character = EveCharacter.objects.create(
            character_id=91000002,
            character_name="Named Pilot",
            corporation_id=98638996,
        )
        esi = patch(ESI_PUBLIC)
        self.esi = esi.start().return_value
        self.addCleanup(esi.stop)
        self.names = self.esi.resolve_universe_names

    def _names(self, **filters):
        return dict(
            EveCorporation.objects.filter(**filters).values_list(
                "corporation_id", "name"
            )
        )

    def _esi_history(self, corporation_ids, deleted=()):
        self.esi.get_character_corporation_history.return_value = (
            _history_response(
                [
                    {
                        "record_id": index + 1,
                        "corporation_id": corporation_id,
                        "is_deleted": index in deleted,
                        "start_date": (
                            timezone.now() - timedelta(days=30 * (index + 1))
                        ).isoformat(),
                    }
                    for index, corporation_id in enumerate(corporation_ids)
                ]
            )
        )
        self.esi.get_corporation_alliance_history.return_value = (
            _history_response([])
        )

    def test_sync_stores_outside_and_npc_corporations_untracked(self):
        self._esi_history([98638996, 1000044])
        self.names.side_effect = _names_resolver(
            {
                1000044: "School of Applied Knowledge",
                98638996: "Regiment Of Naga Association",
            }
        )

        self.assertTrue(sync_character_corporation_history(self.character))

        self.names.assert_called_once_with([1000044, 98638996])
        self.assertEqual(
            list(
                EveCorporation.objects.order_by("corporation_id").values_list(
                    "corporation_id", "name", "tracked", "recruitment_active"
                )
            ),
            [
                (1000044, "School of Applied Knowledge", False, False),
                (98638996, "Regiment Of Naga Association", False, False),
            ],
        )

    def test_corporations_with_a_name_are_not_asked_about(self):
        """The militia corporations and every corporation with a name,
        tracked or not, cost no ESI call."""
        EveCorporation.objects.create(corporation_id=98000001, name="Ours")
        EveCorporation.objects.create(
            corporation_id=98000002, name="Stored", tracked=False
        )

        stored = store_corporation_names(
            [MINMATAR_MILITIA_CORPORATION_ID, 98000001, 98000002]
        )

        self.assertEqual(stored, 0)
        self.names.assert_not_called()

    def test_a_corporation_of_ours_without_a_name_gets_the_name_only(self):
        """A tracked row with a blank name is named and stays tracked, with
        its other fields as they were; an untracked one stays untracked."""
        ours = EveCorporation.objects.create(
            corporation_id=98000004,
            name="",
            recruitment_active=True,
            trial=True,
        )
        EveCorporation.objects.create(
            corporation_id=98000005,
            name="",
            tracked=False,
            recruitment_active=False,
        )
        self.names.side_effect = _names_resolver(
            {98000004: "Not Yet Named", 98000005: "Shell"}
        )

        self.assertEqual(store_corporation_names([98000004, 98000005]), 2)

        ours.refresh_from_db()
        self.assertEqual(ours.name, "Not Yet Named")
        self.assertTrue(ours.tracked)
        self.assertTrue(ours.recruitment_active)
        self.assertTrue(ours.trial)
        self.assertEqual(self._names(tracked=False), {98000005: "Shell"})
        self.assertEqual(EveCorporation.objects.count(), 2)

    def test_a_corporation_only_in_deleted_history_rows_is_not_asked_about(
        self,
    ):
        """ESI marks a closed corporation's history rows deleted: an id
        whose every row is deleted costs no lookup."""
        self._esi_history([98000020, 98000021, 98000020], deleted={1, 2})
        self.names.side_effect = _names_resolver({98000020: "Open Corp"})

        self.assertTrue(sync_character_corporation_history(self.character))

        self.names.assert_called_once_with([98000020])
        self.assertEqual(self._names(), {98000020: "Open Corp"})

    def test_ids_a_corporation_can_not_have_are_never_asked_about(self):
        """Zero, negative, and past EveCorporation's 32-bit corporation_id."""
        self.names.side_effect = _names_resolver(
            {CORPORATION_ID_MAX: "Largest"}
        )

        self.assertEqual(
            store_corporation_names(
                [0, -5, None, CORPORATION_ID_MAX + 1, CORPORATION_ID_MAX]
            ),
            1,
        )

        self.names.assert_called_once_with([CORPORATION_ID_MAX])
        self.assertEqual(self._names(), {CORPORATION_ID_MAX: "Largest"})

    def test_an_entity_that_is_not_a_corporation_is_not_stored(self):
        """POST /universe/names/ names any kind of id: a character or an
        alliance is not a corporation, and no row is made for it."""
        self.names.return_value = EsiResponse(
            response_code=200,
            data=[
                {"id": 98000006, "name": "A Pilot", "category": "character"},
                {"id": 98000007, "name": "A Bloc", "category": "alliance"},
                {"id": 98000008, "name": "Real", "category": "corporation"},
            ],
        )

        self.assertEqual(
            store_corporation_names([98000006, 98000007, 98000008]), 1
        )

        self.assertEqual(self._names(), {98000008: "Real"})

    def test_an_answer_without_a_name_is_not_stored(self):
        self.names.return_value = EsiResponse(
            response_code=200,
            data=[
                {"id": 98000009, "name": "", "category": "corporation"},
                {"id": 98000010, "category": "corporation"},
            ],
        )

        self.assertEqual(store_corporation_names([98000009, 98000010]), 0)

        self.assertFalse(EveCorporation.objects.exists())

    def test_a_404_stores_nothing_and_the_others_still_get_names(self):
        """One id ESI doesn't know fails the whole call: the batch is split,
        the others are named, and the unknown id gets no row (no blank
        tombstone), so it is asked again on its history's next sync."""
        self.names.side_effect = _names_resolver(
            {98000011: "A", 98000012: "B", 98000014: "D"}
        )

        stored = store_corporation_names(
            [98000011, 98000012, 98000013, 98000014]
        )

        self.assertEqual(stored, 3)
        self.assertEqual(
            self._names(), {98000011: "A", 98000012: "B", 98000014: "D"}
        )

        self.names.reset_mock()
        store_corporation_names([98000013])
        self.names.assert_called_once_with([98000013])

    def test_404s_per_call_are_capped(self):
        """Many unknown ids never spend more than the cap in one call."""
        ids = list(range(98001000, 98001064))
        self.names.side_effect = _names_resolver({})

        self.assertEqual(store_corporation_names(ids), 0)

        self.assertEqual(
            self.names.call_count,
            corporation_history.CORPORATION_NAMES_MAX_NOT_FOUND,
        )
        self.assertFalse(EveCorporation.objects.exists())

    def test_a_long_name_is_cut_to_fit(self):
        self.names.return_value = EsiResponse(
            response_code=200,
            data=[
                {"id": 98000015, "name": "N" * 300, "category": "corporation"}
            ],
        )

        store_corporation_names([98000015])

        self.assertEqual(
            EveCorporation.objects.get(corporation_id=98000015).name,
            "N" * EveCorporation._meta.get_field("name").max_length,
        )

    def test_a_failed_lookup_leaves_the_history_synced(self):
        """A 5xx, a timeout or the error limit on the names call: the
        history is saved all the same, and the ids are asked about on the
        next sync."""
        self._esi_history([98638996])
        for failure in (
            EsiResponse(response_code=502),
            EsiResponse(response_code=420),
            TimeoutError("ESI timed out"),
        ):
            with self.subTest(failure=failure):
                self.names.reset_mock()
                if isinstance(failure, Exception):
                    self.names.side_effect = failure
                else:
                    self.names.side_effect = None
                    self.names.return_value = failure

                self.assertTrue(
                    sync_character_corporation_history(
                        self.character, force=True
                    )
                )

                self.names.assert_called_once_with([98638996])
                self.character.refresh_from_db()
                self.assertIsNotNone(
                    self.character.corporation_history_synced_at
                )
                self.assertEqual(
                    list(
                        EveCharacterCorporationHistory.objects.filter(
                            character=self.character
                        ).values_list("corporation_id", flat=True)
                    ),
                    [98638996],
                )
                self.assertFalse(EveCorporation.objects.exists())

        self.names.side_effect = _names_resolver({98638996: "Back Again"})
        sync_character_corporation_history(self.character, force=True)
        self.assertEqual(self._names(), {98638996: "Back Again"})

    def test_no_lookup_while_esi_is_error_limiting(self):
        with patch(
            "eveonline.helpers.universe_names.esi_gate.pause_remaining",
            return_value=30,
        ):
            self.assertEqual(store_corporation_names([98638996]), 0)

        self.names.assert_not_called()
        self.assertFalse(EveCorporation.objects.exists())

    def test_a_database_error_storing_the_names_is_rolled_back_to_a_savepoint(
        self,
    ):
        """A database error inside the insert rolls back to a savepoint: the
        sync's transaction stays usable and nothing half-stored is kept."""
        self._esi_history([98638996])
        self.names.side_effect = _names_resolver({98638996: "A Corp"})

        def failing_insert(*_args, **_kwargs):
            EveCorporation.objects.create(corporation_id=98638996, name="A")
            EveCorporation.objects.create(corporation_id=98638996, name="A")

        with patch.object(
            EveCorporation.objects, "bulk_create", side_effect=failing_insert
        ), self.assertLogs(
            corporation_history.logger, level="WARNING"
        ) as logs:
            self.assertTrue(sync_character_corporation_history(self.character))

        self.assertIn(IntegrityError.__name__, "\n".join(logs.output))
        # Without the savepoint these queries raise TransactionManagementError.
        self.character.refresh_from_db()
        self.assertIsNotNone(self.character.corporation_history_synced_at)
        self.assertFalse(EveCorporation.objects.exists())

    def test_a_database_error_storing_the_names_leaves_the_history_synced(
        self,
    ):
        self._esi_history([98638996])
        self.names.side_effect = _names_resolver({98638996: "A Corp"})

        with patch.object(
            EveCorporation.objects,
            "bulk_create",
            side_effect=OperationalError(1205, "Lock wait timeout"),
        ), self.assertLogs(corporation_history.logger, level="WARNING"):
            self.assertTrue(sync_character_corporation_history(self.character))

        self.character.refresh_from_db()
        self.assertIsNotNone(self.character.corporation_history_synced_at)
        self.assertEqual(
            EveCharacterCorporationHistory.objects.filter(
                character=self.character
            ).count(),
            1,
        )
        self.assertFalse(EveCorporation.objects.exists())

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_backfill_batch_is_stored_history_ids_without_a_name(self):
        """Distinct ids, in order, after the cursor: not deleted-only, not
        named, not militia, within 32 bits."""
        EveCorporation.objects.create(corporation_id=98000031, name="Named")
        EveCorporation.objects.create(corporation_id=98000032, name="")
        other = EveCharacter.objects.create(
            character_id=91000003, character_name="Other Pilot"
        )
        rows = [
            (self.character, 98000030, False),
            (other, 98000030, False),
            (self.character, 98000031, False),
            (self.character, 98000032, False),
            (self.character, 98000033, True),
            (self.character, MINMATAR_MILITIA_CORPORATION_ID, False),
            (self.character, CORPORATION_ID_MAX + 1, False),
            (self.character, 98000034, False),
        ]
        for record_id, (character, corporation_id, deleted) in enumerate(
            rows, start=1
        ):
            EveCharacterCorporationHistory.objects.create(
                character=character,
                record_id=record_id,
                corporation_id=corporation_id,
                is_deleted=deleted,
                start_date=timezone.now() - timedelta(days=record_id),
            )

        self.assertEqual(
            corporation_history_ids_without_a_name(),
            [98000030, 98000032, 98000034],
        )
        self.assertEqual(
            corporation_history_ids_without_a_name(after=98000030, limit=1),
            [98000032],
        )
