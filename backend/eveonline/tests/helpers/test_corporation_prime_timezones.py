from importlib import import_module

from django.apps import apps
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db.models import signals
from django.utils import timezone

from app.test import TestCase
from eveonline.helpers.corporations.prime_timezones import (
    listed_timezones,
    prime_timezones,
)
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from timezones.models import PilotTimezone

LIST_URL = "/api/eveonline/corporations/corporations"


class ListedTimezonesTestCase(TestCase):
    def test_reads_the_text_ceos_write(self):
        self.assertEqual(
            ["AU", "EU", "US"],
            listed_timezones(
                "AUTZ (10:00 - 13:00)\r\nEUTZ (16:00 - 20:00)\r\nUSTZ"
            ),
        )
        self.assertEqual(["EU"], listed_timezones("EUTZ (1900-2200)"))
        self.assertEqual(["EU"], listed_timezones("eutz, EUTZ late"))
        for nothing in ("", None, "All day"):
            self.assertEqual([], listed_timezones(nothing))


class PrimeTimezonesTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        for uid in (
            "populate_eve_character_public_data",
            "populate_eve_character_private_data",
        ):
            signals.post_save.disconnect(sender=EveCharacter, dispatch_uid=uid)
        signals.post_save.disconnect(
            sender=EveAlliance, dispatch_uid="eve_alliance_post_save"
        )
        self.next_id = 1000

    def corporation(self, corporation_id, timezones):
        return EveCorporation.objects.create(
            corporation_id=corporation_id,
            name=f"Corp {corporation_id}",
            timezones=timezones,
        )

    def pilot(self, corporation, brackets, characters=1):
        self.next_id += 10
        user = User.objects.create(username=f"pilot{self.next_id}")
        now = timezone.now()
        PilotTimezone.objects.create(
            user=user, brackets=brackets, assessed_at=now, changed_at=now
        )
        for offset in range(characters):
            EveCharacter.objects.create(
                character_id=self.next_id + offset,
                character_name=f"Pilot {self.next_id + offset}",
                corporation_id=corporation.corporation_id,
                user=user,
            )

    def test_most_pilots_first_and_alts_count_once(self):
        corporation = self.corporation(1, "AUTZ\nEUTZ\nUSTZ")
        self.pilot(corporation, ["AUTZ"], characters=5)
        for _ in range(3):
            self.pilot(corporation, ["EUTZ", "EUTZ+"])
        for _ in range(2):
            self.pilot(corporation, ["USTZ+"])
        self.assertEqual(
            {1: ["EU", "US", "AU"]}, prime_timezones([corporation])
        )

    def test_never_adds_a_timezone_the_corporation_does_not_list(self):
        corporation = self.corporation(1, "EUTZ\nAUTZ")
        silent = self.corporation(2, "")
        for _ in range(3):
            self.pilot(corporation, ["USTZ"])
            self.pilot(silent, ["USTZ"])
        # No pilots in either listed one: the corporation's own order.
        self.assertEqual(
            {1: ["EU", "AU"], 2: []}, prime_timezones([corporation, silent])
        )

    def test_list_endpoint_orders_without_a_query_per_corporation(self):
        first = self.corporation(1, "AUTZ\nEUTZ")
        self.pilot(first, ["EUTZ"])
        with self.assertNumQueries(4):
            rows = self.client.get(LIST_URL).json()
        self.assertEqual(["EU", "AU"], rows[0]["prime_timezones"])
        self.assertEqual("", rows[0]["tagline"])

        cache.clear()
        for corporation_id in (2, 3):
            self.pilot(
                self.corporation(corporation_id, "USTZ\nEUTZ"), ["EUTZ"]
            )
        with self.assertNumQueries(4):
            rows = self.client.get(LIST_URL).json()
        self.assertEqual(3, len(rows))

    def test_corporation_info_carries_the_same_order(self):
        corporation = self.corporation(1, "AUTZ\nEUTZ")
        self.pilot(corporation, ["EUTZ"])
        info = self.client.get(f"{LIST_URL}/1/info").json()
        self.assertEqual(["EU", "AU"], info["prime_timezones"])


class ApprovedTaglinesTestCase(TestCase):
    def test_migration_fills_only_empty_taglines(self):
        migration = import_module(
            "eveonline.migrations.0136_evecorporation_tagline"
        )
        rattini = EveCorporation.objects.create(corporation_id=98726134)
        redux = EveCorporation.objects.create(
            corporation_id=98530454, tagline="Our own words"
        )
        other = EveCorporation.objects.create(corporation_id=5)
        migration.set_approved_taglines(apps, None)
        for corporation in (rattini, redux, other):
            corporation.refresh_from_db()
        self.assertEqual("Casual PvP", rattini.tagline)
        self.assertEqual("Our own words", redux.tagline)
        self.assertEqual("", other.tagline)
