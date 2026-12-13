"""Tests for character corporation history sync and enrichment."""

from datetime import timedelta
from unittest.mock import patch

import factory
from django.db import IntegrityError, OperationalError
from django.db.models import signals
from django.test import override_settings
from django.utils import timezone
from esi.exceptions import ESIErrorLimitException
from eveuniverse.models import EveEntity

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
    """Corporations the site has no name for are named in EveEntity by the
    history sync, never by a page."""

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

    def _entity_names(self):
        return dict(EveEntity.objects.values_list("id", "name"))

    def _esi_history(self, corporation_ids):
        self.esi.get_character_corporation_history.return_value = (
            _history_response(
                [
                    {
                        "record_id": index + 1,
                        "corporation_id": corporation_id,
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

    def test_sync_stores_the_names_of_unknown_corporations(self):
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
            self._entity_names(),
            {
                1000044: "School of Applied Knowledge",
                98638996: "Regiment Of Naga Association",
            },
        )
        self.assertEqual(
            set(EveEntity.objects.values_list("category", flat=True)),
            {EveEntity.CATEGORY_CORPORATION},
        )

    def test_corporations_with_a_name_are_not_asked_about(self):
        """The militia corporations, our own corporations and every id
        already in EveEntity (tombstones included) cost no ESI call."""
        EveCorporation.objects.create(corporation_id=98000001, name="Ours")
        EveEntity.objects.create(
            id=98000002,
            name="Stored Corp",
            category=EveEntity.CATEGORY_CORPORATION,
        )
        EveEntity.objects.create(
            id=98000003, name="", category=EveEntity.CATEGORY_CORPORATION
        )

        stored = store_corporation_names(
            [MINMATAR_MILITIA_CORPORATION_ID, 98000001, 98000002, 98000003]
        )

        self.assertEqual(stored, 0)
        self.names.assert_not_called()

    def test_a_corporation_of_ours_without_a_name_is_asked_about(self):
        EveCorporation.objects.create(corporation_id=98000004, name="")
        self.names.side_effect = _names_resolver({98000004: "Not Yet Named"})

        self.assertEqual(store_corporation_names([98000004]), 1)

        self.assertEqual(self._entity_names(), {98000004: "Not Yet Named"})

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
                self.assertFalse(EveEntity.objects.exists())

        self.names.side_effect = _names_resolver({98638996: "Back Again"})
        sync_character_corporation_history(self.character, force=True)
        self.assertEqual(self._entity_names(), {98638996: "Back Again"})

    def test_no_lookup_while_esi_is_error_limiting(self):
        with patch(
            "eveonline.helpers.universe_names.esi_gate.pause_remaining",
            return_value=30,
        ):
            self.assertEqual(store_corporation_names([98638996]), 0)

        self.names.assert_not_called()
        self.assertFalse(EveEntity.objects.exists())

    def test_a_lone_404_is_stored_blank_and_not_asked_again(self):
        self.names.side_effect = _names_resolver({})

        self.assertEqual(store_corporation_names([98000005]), 1)

        entity = EveEntity.objects.get(id=98000005)
        self.assertEqual(entity.name, "")
        self.assertIsNone(entity.category)

        self.names.reset_mock()
        self.assertEqual(store_corporation_names([98000005]), 0)
        self.names.assert_not_called()

    def test_a_404_batch_is_split_until_the_unknown_id_is_alone(self):
        """One id ESI doesn't know fails the whole call: the others still
        get their names, and only the unknown one is stored blank."""
        self.names.side_effect = _names_resolver(
            {98000011: "A", 98000012: "B", 98000014: "D"}
        )

        stored = store_corporation_names(
            [98000011, 98000012, 98000013, 98000014]
        )

        self.assertEqual(stored, 4)
        self.assertEqual(
            self._entity_names(),
            {98000011: "A", 98000012: "B", 98000013: "", 98000014: "D"},
        )

    def test_404s_per_call_are_capped(self):
        """Many unknown ids never spend more than the cap in one call; the
        ones not isolated yet have no row and wait for the next run."""
        ids = list(range(98001000, 98001064))
        self.names.side_effect = _names_resolver({})

        stored = store_corporation_names(ids)

        self.assertEqual(
            self.names.call_count,
            corporation_history.CORPORATION_NAMES_MAX_NOT_FOUND,
        )
        self.assertGreater(stored, 0)
        self.assertLess(stored, len(ids))
        self.assertEqual(EveEntity.objects.exclude(name="").count(), 0)

    def test_an_entity_of_another_category_keeps_its_own_category(self):
        """EveEntity is shared with eveuniverse: an id that turns out to be
        a character or an alliance is stored as what it is, never as a
        corporation without a name, and is not asked about again."""
        self.names.return_value = EsiResponse(
            response_code=200,
            data=[
                {"id": 98000006, "name": "A Pilot", "category": "character"},
                {"id": 98000007, "name": "A Bloc", "category": "alliance"},
            ],
        )

        self.assertEqual(store_corporation_names([98000006, 98000007]), 2)

        self.assertEqual(
            set(EveEntity.objects.values_list("id", "name", "category")),
            {
                (98000006, "A Pilot", EveEntity.CATEGORY_CHARACTER),
                (98000007, "A Bloc", EveEntity.CATEGORY_ALLIANCE),
            },
        )

        self.names.reset_mock()
        self.assertEqual(store_corporation_names([98000006, 98000007]), 0)
        self.names.assert_not_called()

    def test_an_answer_esi_gave_no_usable_name_for_is_stored_blank(self):
        """No name, or a category EveEntity doesn't have: a blank row with
        no category, like a 404."""
        self.names.return_value = EsiResponse(
            response_code=200,
            data=[
                {"id": 98000008, "name": "", "category": "corporation"},
                {"id": 98000009, "name": "Odd", "category": "wormhole"},
                {"id": 98000010, "name": "No Category"},
            ],
        )

        self.assertEqual(
            store_corporation_names([98000008, 98000009, 98000010]), 3
        )

        self.assertEqual(
            set(EveEntity.objects.values_list("id", "name", "category")),
            {(98000008, "", None), (98000009, "", None), (98000010, "", None)},
        )

    def test_a_long_name_is_cut_to_fit(self):
        self.names.return_value = EsiResponse(
            response_code=200,
            data=[
                {"id": 98000015, "name": "N" * 300, "category": "corporation"}
            ],
        )

        store_corporation_names([98000015])

        self.assertEqual(
            EveEntity.objects.get(id=98000015).name,
            "N" * EveEntity._meta.get_field("name").max_length,
        )

    def test_zero_and_negative_ids_are_never_asked_about(self):
        self.assertEqual(store_corporation_names([0, -5, None]), 0)

        self.names.assert_not_called()
        self.assertFalse(EveEntity.objects.exists())

    def test_a_database_error_storing_the_names_is_rolled_back_to_a_savepoint(
        self,
    ):
        """A database error inside the insert rolls back to a savepoint: the
        sync's transaction stays usable and nothing half-stored is kept."""
        self._esi_history([98638996])
        self.names.side_effect = _names_resolver({98638996: "A Corp"})

        def failing_insert(*_args, **_kwargs):
            EveEntity.objects.create(id=98638996, name="A Corp")
            EveEntity.objects.create(id=98638996, name="A Corp")

        with patch.object(
            EveEntity.objects, "bulk_create", side_effect=failing_insert
        ), self.assertLogs(
            corporation_history.logger, level="WARNING"
        ) as logs:
            self.assertTrue(sync_character_corporation_history(self.character))

        self.assertIn(IntegrityError.__name__, "\n".join(logs.output))
        # Without the savepoint these queries raise TransactionManagementError.
        self.character.refresh_from_db()
        self.assertIsNotNone(self.character.corporation_history_synced_at)
        self.assertFalse(EveEntity.objects.exists())

    def test_a_database_error_storing_the_names_leaves_the_history_synced(
        self,
    ):
        """The names are stored after the history is saved: a database error
        or timeout while storing them is logged, and the sync still counts."""
        self._esi_history([98638996])
        self.names.side_effect = _names_resolver({98638996: "A Corp"})

        with patch.object(
            EveEntity.objects,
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
        self.assertFalse(EveEntity.objects.exists())
