"""The [TICKER] in front of Mumble names: alliance first, corporation
otherwise, never an ESI call while Murmur waits."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.utils import timezone

from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from voice.access import voice_record
from voice.identity import upsert_identity
from voice.models import VoiceIdentity
from voice.tickers import fill_missing_tickers
from voice.tests.helpers import VoiceTestCase


def _esi(ticker):
    return SimpleNamespace(
        success=lambda: True, results=lambda: {"ticker": ticker}
    )


class DisplayNameTickerTest(VoiceTestCase):
    def test_member_shows_the_alliance_ticker_not_the_corporation(self):
        EveAlliance.objects.create(alliance_id=99011978, ticker="FL33T")
        _, character = self.pilot("Member Pilot", "Alliance", ticker="FOSFO")
        EveCharacter.objects.filter(pk=character.pk).update(
            alliance_id=99011978
        )
        self.assertEqual(
            voice_record(character.character_id).display_name,
            "[FL33T] Member Pilot",
        )

    def test_pilot_without_an_alliance_keeps_the_corporation_ticker(self):
        _, character = self.pilot("Solo Corp", "Alliance", ticker="SOLO")
        self.assertEqual(
            voice_record(character.character_id).display_name,
            "[SOLO] Solo Corp",
        )

    def test_ally_guest_shows_the_stored_alliance_ticker(self):
        VoiceIdentity.objects.create(
            character_id=91234568,
            character_name="Allied Pilot",
            corporation_id=98000002,
            alliance_id=99000002,
            corporation_ticker="ACORP",
            alliance_ticker="ALLY",
        )
        self.assertEqual(
            voice_record(91234568).display_name, "[ALLY] Allied Pilot"
        )

    def test_unknown_alliance_ticker_falls_back_to_the_corporation(self):
        VoiceIdentity.objects.create(
            character_id=91234569,
            character_name="Half Known",
            corporation_id=98000003,
            alliance_id=99000003,
            corporation_ticker="HALF",
        )
        self.assertEqual(
            voice_record(91234569).display_name, "[HALF] Half Known"
        )

    def test_reading_a_name_never_calls_esi(self):
        VoiceIdentity.objects.create(
            character_id=91234570,
            character_name="No Lookups",
            corporation_id=98000004,
            alliance_id=99000004,
        )
        with patch("voice.tickers.EsiClient") as esi:
            name = voice_record(91234570).display_name
        esi.assert_not_called()
        self.assertEqual(name, "No Lookups")


class TickerLookupTest(VoiceTestCase):
    def test_guest_sign_in_looks_up_both_tickers(self):
        with patch("voice.tickers.EsiClient") as esi:
            esi.return_value.get_alliance.return_value = _esi("ALLY")
            esi.return_value.get_corporation.return_value = _esi("ACORP")
            identity = upsert_identity(
                91234571,
                "New Ally",
                corporation_id=98000005,
                alliance_id=99000005,
                look_up_tickers=True,
            )
        identity.refresh_from_db()
        self.assertEqual(identity.alliance_ticker, "ALLY")
        self.assertEqual(identity.corporation_ticker, "ACORP")

    def test_site_rows_win_without_asking_esi(self):
        EveAlliance.objects.create(alliance_id=99000006, ticker="KNOWN")
        EveCorporation.objects.create(
            corporation_id=98000006, name="Known corp", ticker="KCORP"
        )
        with patch("voice.tickers.EsiClient") as esi:
            identity = upsert_identity(
                91234572,
                "Known Pilot",
                corporation_id=98000006,
                alliance_id=99000006,
                look_up_tickers=True,
            )
        esi.assert_not_called()
        self.assertEqual(identity.alliance_ticker, "KNOWN")

    def test_changing_alliance_drops_the_old_ticker(self):
        VoiceIdentity.objects.create(
            character_id=91234573,
            character_name="Mover",
            corporation_id=98000007,
            alliance_id=99000007,
            corporation_ticker="OLDC",
            alliance_ticker="OLD",
        )
        with patch("voice.tickers.EsiClient") as esi:
            esi.return_value.get_alliance.return_value = _esi("NEW")
            esi.return_value.get_corporation.return_value = _esi("NEWC")
            identity = upsert_identity(
                91234573,
                "Mover",
                corporation_id=98000008,
                alliance_id=99000008,
                look_up_tickers=True,
            )
        self.assertEqual(identity.alliance_ticker, "NEW")
        self.assertEqual(identity.corporation_ticker, "NEWC")

    def test_member_requests_do_not_call_esi(self):
        with patch("voice.tickers.EsiClient") as esi:
            upsert_identity(
                91234574,
                "Member",
                corporation_id=98000009,
                alliance_id=99000009,
            )
        esi.assert_not_called()

    def test_hourly_fill_backfills_existing_identities(self):
        VoiceIdentity.objects.create(
            character_id=91234575,
            character_name="Old Ally",
            corporation_id=98000010,
            alliance_id=99000010,
        )
        with patch("voice.tickers.EsiClient") as esi:
            esi.return_value.get_alliance.return_value = _esi("BACK")
            esi.return_value.get_corporation.return_value = _esi("BCORP")
            self.assertEqual(fill_missing_tickers(), 1)
        self.assertEqual(
            voice_record(91234575).display_name, "[BACK] Old Ally"
        )

    def test_esi_failure_leaves_the_name_untagged(self):
        with patch("voice.tickers.EsiClient") as esi:
            esi.return_value.get_alliance.side_effect = RuntimeError("down")
            esi.return_value.get_corporation.side_effect = RuntimeError("down")
            identity = upsert_identity(
                91234576,
                "Unlucky",
                corporation_id=98000011,
                alliance_id=99000011,
                look_up_tickers=True,
            )
        self.assertEqual(identity.alliance_ticker, "")
        self.assertEqual(voice_record(91234576).display_name, "Unlucky")


class FillBatchTest(VoiceTestCase):
    def _identity(self, character_id, **kwargs):
        return VoiceIdentity.objects.create(
            character_id=character_id,
            character_name=f"Pilot {character_id}",
            **kwargs,
        )

    def test_failing_identity_does_not_starve_a_newer_one(self):
        dead = self._identity(
            91234580, corporation_id=98000020, alliance_id=99000020
        )
        fresh = self._identity(
            91234581, corporation_id=98000021, alliance_id=99000021
        )

        def alliance(entity_id):
            if entity_id == 99000020:
                return SimpleNamespace(success=lambda: False)
            return _esi("LIVE")

        with patch("voice.tickers.EsiClient") as esi:
            esi.return_value.get_alliance.side_effect = alliance
            esi.return_value.get_corporation.return_value = _esi("CORP")
            # Batch of one: the dead alliance takes the slot first run.
            VoiceIdentity.objects.filter(pk=fresh.pk).update(
                ticker_checked_at=timezone.now() - timedelta(hours=1)
            )
            fill_missing_tickers(limit=1)
            dead.refresh_from_db()
            self.assertIsNotNone(dead.ticker_checked_at)
            self.assertEqual(dead.alliance_ticker, "")
            VoiceIdentity.objects.filter(pk=fresh.pk).update(
                ticker_checked_at=None
            )
            # Next run skips the dead one (checked < 24h ago).
            self.assertEqual(fill_missing_tickers(limit=1), 1)
        fresh.refresh_from_db()
        self.assertEqual(fresh.alliance_ticker, "LIVE")

    def test_failed_lookup_is_retried_after_a_day(self):
        dead = self._identity(
            91234582, corporation_id=98000022, alliance_id=99000022
        )
        VoiceIdentity.objects.filter(pk=dead.pk).update(
            ticker_checked_at=timezone.now() - timedelta(hours=25)
        )
        with patch("voice.tickers.EsiClient") as esi:
            esi.return_value.get_alliance.return_value = _esi("BACK")
            esi.return_value.get_corporation.return_value = _esi("BCORP")
            self.assertEqual(fill_missing_tickers(), 1)
        dead.refresh_from_db()
        self.assertEqual(dead.alliance_ticker, "BACK")

    def test_corporation_ticker_filled_for_an_allianced_pilot(self):
        identity = self._identity(
            91234583,
            corporation_id=98000023,
            alliance_id=99000023,
            alliance_ticker="HAVE",
        )
        with patch("voice.tickers.EsiClient") as esi:
            esi.return_value.get_corporation.return_value = _esi("CORPX")
            self.assertEqual(fill_missing_tickers(), 1)
            esi.return_value.get_alliance.assert_not_called()
        identity.refresh_from_db()
        self.assertEqual(identity.corporation_ticker, "CORPX")
        self.assertEqual(identity.alliance_ticker, "HAVE")
