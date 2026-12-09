"""GET /api/applications/corporations/{id}/applications/{id}/activity: the
applicant's characters and kills, for the applicant and the corporation's
reviewers."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.db import connection
from django.db.models import signals
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from esi.models import Token
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from app.testing import auth_headers
from applications.models import EveCorporationApplication
from eveonline.character_sync import KILLMAILS
from eveonline.models import EveCharacter, EveCorporation, EvePlayer
from eveonline.models.character_sync import EveCharacterSyncState
from eveonline.models.characters import (
    EveCharacterCorporationHistory,
    EveCharacterKillmail,
    EveCharacterKillmailAttacker,
    EveCharacterSkill,
)

HURRICANE = 24702
RIFTER = 587
# The request: sign-in, application, review rights (5), main, characters,
# kills (4), skill points, ages, fetch times, hull name.
QUERIES = 17


class ApplicationActivityTest(TestCase):
    def setUp(self):
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        signals.post_save.disconnect(
            sender=EveCorporation,
            dispatch_uid="eve_corporation_post_save",
        )
        super().setUp()
        self.client = Client()
        self.corporation = EveCorporation.objects.create(
            corporation_id=98726134, name="Rattini Tribe"
        )
        self.recruiter = User.objects.create(username="recruiter")
        self.corporation.recruiters.add(
            EveCharacter.objects.create(
                character_id=1001,
                character_name="Recruiter",
                user=self.recruiter,
            )
        )
        self.stranger = User.objects.create(username="stranger")
        # self.user (from app.test.TestCase) is the applicant.
        self.main = self._character(2001, "Main")
        self.alt = self._character(2002, "Alt")
        EvePlayer.objects.update_or_create(
            user=self.user, defaults={"primary_character": self.main}
        )
        self.application = EveCorporationApplication.objects.create(
            corporation_id=self.corporation.corporation_id,
            user=self.user,
            status="pending",
        )
        self.url = self._url(self.application.pk)
        self.now = timezone.now()
        self.killmail_id = 9_000_000_000
        group = EveGroup.objects.create(
            id=419,
            name="Combat Battlecruiser",
            published=True,
            eve_category=EveCategory.objects.create(
                id=6, name="Ship", published=True
            ),
        )
        EveType.objects.create(
            id=HURRICANE, name="Hurricane", eve_group=group, published=True
        )

    # helpers

    def _url(self, application_id, corporation_id=98726134):
        return (
            f"/api/applications/corporations/{corporation_id}/applications/"
            f"{application_id}/activity"
        )

    def _character(self, character_id, name):
        """A character the applicant added with an ESI token."""
        return EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            user=self.user,
            token=Token.objects.create(
                user=self.user, character_id=character_id
            ),
        )

    def _kill(self, character, days_ago, attackers=1, ship=HURRICANE):
        """A kill by character with `attackers` on the mail."""
        self.killmail_id += 1
        killmail = EveCharacterKillmail.objects.create(
            id=self.killmail_id,
            killmail_id=self.killmail_id,
            killmail_hash="x",
            killmail_time=self.now - timedelta(days=days_ago),
            solar_system_id=30002537,
            ship_type_id=RIFTER,
            victim_character_id=90000001,
            attackers="[]",
            items="[]",
            character=character,
        )
        EveCharacterKillmailAttacker.objects.create(
            killmail=killmail,
            character_id=character.character_id,
            ship_type_id=ship,
        )
        for _ in range(attackers - 1):
            EveCharacterKillmailAttacker.objects.create(
                killmail=killmail, character_id=None, ship_type_id=RIFTER
            )

    def _loss(self, character, days_ago):
        self.killmail_id += 1
        EveCharacterKillmail.objects.create(
            id=self.killmail_id,
            killmail_id=self.killmail_id,
            killmail_hash="x",
            killmail_time=self.now - timedelta(days=days_ago),
            solar_system_id=30002537,
            ship_type_id=RIFTER,
            victim_character_id=character.character_id,
            attackers="[]",
            items="[]",
            character=character,
        )

    def _get(self, user, url=None):
        return self.client.get(url or self.url, **auth_headers(user))

    # tests

    def test_recruiter_gets_the_figures(self):
        EveCharacterSkill.objects.create(
            character=self.main,
            skill_id=3327,
            skill_name="Spaceship Command",
            skill_points=124_300_000,
            skill_level=5,
        )
        EveCharacterCorporationHistory.objects.create(
            character=self.main,
            record_id=1,
            corporation_id=1000128,
            start_date=self.now - timedelta(days=3962, hours=1),
        )
        self._kill(self.main, 3)  # solo
        self._kill(self.main, 10, attackers=5)  # small gang
        self._kill(self.main, 20, attackers=30, ship=RIFTER)  # fleet
        self._kill(self.main, 120)  # outside 90 days
        self._loss(self.main, 6)
        synced = self.now - timedelta(days=2)
        EveCharacterSyncState.objects.create(
            character=self.main,
            section=KILLMAILS,
            next_due_at=self.now,
            synced_at=synced,
        )

        response = self._get(self.recruiter)

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            body["characters"],
            [
                {
                    "character_id": 2001,
                    "character_name": "Main",
                    "is_main": True,
                    "days_old": 3962,
                    "skill_points": 124_300_000,
                },
                {
                    "character_id": 2002,
                    "character_name": "Alt",
                    "is_main": False,
                    "days_old": None,
                    "skill_points": None,
                },
            ],
        )
        self.assertEqual((body["kills"], body["losses"]), (3, 1))
        self.assertEqual(body["top_ship_name"], "Hurricane")
        self.assertEqual(
            body["last_active_at"][:10],
            (self.now - timedelta(days=3)).isoformat()[:10],
        )
        # The alt was never fetched: when the data was refreshed is unknown.
        self.assertIsNone(body["synced_at"])
        EveCharacterSyncState.objects.create(
            character=self.alt,
            section=KILLMAILS,
            next_due_at=self.now,
            synced_at=self.now - timedelta(days=1),
        )
        body = self._get(self.recruiter).json()
        self.assertEqual(body["synced_at"][:10], synced.isoformat()[:10])

    def test_refreshed_is_unknown_while_any_fetch_is_missing(self):
        for character, synced_at in ((self.main, self.now), (self.alt, None)):
            EveCharacterSyncState.objects.create(
                character=character,
                section=KILLMAILS,
                next_due_at=self.now,
                synced_at=synced_at,
            )
        self.assertIsNone(self._get(self.recruiter).json()["synced_at"])

    def test_main_comes_first(self):
        EvePlayer.objects.filter(user=self.user).update(
            primary_character=self.alt
        )
        body = self._get(self.recruiter).json()
        self.assertEqual(
            [(c["character_id"], c["is_main"]) for c in body["characters"]],
            [(2002, True), (2001, False)],
        )

    def test_applicant_gets_their_own_figures(self):
        self._kill(self.alt, 4)
        response = self._get(self.user)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            sorted(c["character_id"] for c in body["characters"]), [2001, 2002]
        )
        self.assertEqual(body["kills"], 1)

    def test_signed_out_is_refused(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_signed_in_stranger_is_refused(self):
        self.assertEqual(self._get(self.stranger).status_code, 403)

    def test_unknown_application_is_404(self):
        response = self._get(self.recruiter, self._url(999_999))
        self.assertEqual(response.status_code, 404)
        # An application of another corporation isn't found under this one.
        response = self._get(
            self.recruiter, self._url(self.application.pk, 98000001)
        )
        self.assertEqual(response.status_code, 404)

    def test_applicant_with_no_data_gets_zeros_and_nulls(self):
        body = self._get(self.recruiter).json()
        self.assertEqual(
            body,
            {
                "characters": [
                    {
                        "character_id": character_id,
                        "character_name": name,
                        "is_main": character_id == 2001,
                        "days_old": None,
                        "skill_points": None,
                    }
                    for character_id, name in ((2001, "Main"), (2002, "Alt"))
                ],
                "kills": 0,
                "losses": 0,
                "top_ship_name": None,
                "last_active_at": None,
                "synced_at": None,
            },
        )

    def test_shared_kill_counts_once_and_last_active_from_a_later_loss(self):
        self._kill(self.main, 30)
        self._kill(self.main, 20)
        self._kill(self.alt, 15)
        self._loss(self.alt, 2)
        # Both on one mail: one kill for the person.
        self.killmail_id += 1
        shared = EveCharacterKillmail.objects.create(
            id=self.killmail_id,
            killmail_id=self.killmail_id,
            killmail_hash="x",
            killmail_time=self.now - timedelta(days=12),
            solar_system_id=30002537,
            ship_type_id=RIFTER,
            victim_character_id=90000002,
            attackers="[]",
            items="[]",
            character=self.main,
        )
        for character in (self.main, self.alt):
            EveCharacterKillmailAttacker.objects.create(
                killmail=shared,
                character_id=character.character_id,
                ship_type_id=HURRICANE,
            )

        body = self._get(self.recruiter).json()

        self.assertEqual(body["kills"], 4)
        self.assertEqual(body["losses"], 1)
        # The loss two days ago, after the last kill (12 days ago).
        self.assertEqual(
            body["last_active_at"][:10],
            (self.now - timedelta(days=2)).isoformat()[:10],
        )

    def test_main_without_a_token_is_still_listed_first(self):
        """The page shows the main from the pilot's profile, token or not."""
        Token.objects.filter(character_id=2001).delete()
        body = self._get(self.recruiter).json()
        self.assertEqual(
            [(c["character_id"], c["is_main"]) for c in body["characters"]],
            [(2001, True), (2002, False)],
        )

    def test_characters_without_a_token_or_of_others_are_not_listed(self):
        self._character(2003, "Revoked").token.delete()
        other = User.objects.create(username="other")
        EveCharacter.objects.create(
            character_id=3001,
            character_name="Someone else",
            user=other,
            token=Token.objects.create(user=other, character_id=3001),
        )
        body = self._get(self.recruiter).json()
        self.assertEqual(
            [c["character_id"] for c in body["characters"]], [2001, 2002]
        )

    def test_query_count_does_not_grow_with_characters(self):
        for character in (self.main, self.alt):
            self._kill(character, 5)
            self._loss(character, 8)
        with CaptureQueriesContext(connection) as two:
            self._get(self.recruiter)
        for character_id in (2003, 2004, 2005):
            character = self._character(character_id, f"Alt {character_id}")
            self._kill(character, 5)
            self._loss(character, 8)
        self.assertEqual(len(two), QUERIES)
        with self.assertNumQueries(QUERIES):
            body = self._get(self.recruiter).json()
        self.assertEqual(len(body["characters"]), 5)
        self.assertEqual((body["kills"], body["losses"]), (5, 5))

    # edge cases

    def test_ceo_director_and_superuser_can_see_it(self):
        ceo = User.objects.create(username="ceo")
        director = User.objects.create(username="director")
        boss = User.objects.create(username="boss", is_superuser=True)
        self.corporation.ceo = EveCharacter.objects.create(
            character_id=1101, character_name="Ceo", user=ceo
        )
        self.corporation.save()
        self.corporation.directors.add(
            EveCharacter.objects.create(
                character_id=1102, character_name="Director", user=director
            )
        )
        for user in (ceo, director, boss):
            with self.subTest(user=user.username):
                self.assertEqual(self._get(user).status_code, 200)

    def test_recruiter_of_another_corporation_is_refused(self):
        other = EveCorporation.objects.create(
            corporation_id=98000002, name="Other Corp"
        )
        outsider = User.objects.create(username="outsider")
        other.recruiters.add(
            EveCharacter.objects.create(
                character_id=1201, character_name="Outsider", user=outsider
            )
        )
        self.assertEqual(self._get(outsider).status_code, 403)

    def test_the_90_day_window_is_respected_at_its_edge(self):
        self._kill(self.main, 89.9)
        self._kill(self.main, 90.1)
        self._loss(self.main, 89.9)
        self._loss(self.main, 90.1)
        body = self._get(self.recruiter).json()
        self.assertEqual((body["kills"], body["losses"]), (1, 1))

    def test_a_mail_whose_victim_is_their_own_alt_is_not_a_kill(self):
        self._kill(self.main, 5)
        self.killmail_id += 1
        friendly = EveCharacterKillmail.objects.create(
            id=self.killmail_id,
            killmail_id=self.killmail_id,
            killmail_hash="x",
            killmail_time=self.now - timedelta(days=4),
            solar_system_id=30002537,
            ship_type_id=RIFTER,
            victim_character_id=self.alt.character_id,
            attackers="[]",
            items="[]",
            character=self.main,
        )
        EveCharacterKillmailAttacker.objects.create(
            killmail=friendly,
            character_id=self.main.character_id,
            ship_type_id=RIFTER,
        )
        body = self._get(self.recruiter).json()
        self.assertEqual(body["kills"], 1)
        self.assertEqual(body["losses"], 1)
        self.assertEqual(body["top_ship_name"], "Hurricane")

    def test_a_loss_stored_by_two_characters_counts_once(self):
        self.killmail_id += 1
        for index, character in enumerate((self.main, self.alt)):
            EveCharacterKillmail.objects.create(
                id=self.killmail_id * 10 + index,
                killmail_id=self.killmail_id,
                killmail_hash="x",
                killmail_time=self.now - timedelta(days=3),
                solar_system_id=30002537,
                ship_type_id=RIFTER,
                victim_character_id=self.main.character_id,
                attackers="[]",
                items="[]",
                character=character,
            )
        body = self._get(self.recruiter).json()
        self.assertEqual((body["kills"], body["losses"]), (0, 1))

    def test_no_player_and_no_characters_gets_empty_figures(self):
        EvePlayer.objects.filter(user=self.user).delete()
        Token.objects.filter(user=self.user).delete()
        response = self._get(self.recruiter)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["characters"], [])
        self.assertEqual((body["kills"], body["losses"]), (0, 0))
        self.assertIsNone(body["top_ship_name"])
        self.assertIsNone(body["synced_at"])

    def test_top_ship_is_the_most_flown_hull(self):
        self._kill(self.main, 5, ship=RIFTER)
        self._kill(self.alt, 6, ship=RIFTER)
        self._kill(self.main, 7)
        EveType.objects.create(
            id=RIFTER,
            name="Rifter",
            eve_group=EveGroup.objects.get(id=419),
            published=True,
        )
        body = self._get(self.recruiter).json()
        self.assertEqual(body["top_ship_name"], "Rifter")

    def test_top_ship_tie_is_one_of_the_tied_hulls(self):
        self._kill(self.main, 5, ship=RIFTER)
        self._kill(self.main, 7)
        EveType.objects.create(
            id=RIFTER,
            name="Rifter",
            eve_group=EveGroup.objects.get(id=419),
            published=True,
        )
        body = self._get(self.recruiter).json()
        self.assertIn(body["top_ship_name"], ("Rifter", "Hurricane"))

    def test_refreshed_is_the_oldest_when_every_fetch_is_recorded(self):
        for character, days in ((self.main, 1), (self.alt, 5)):
            EveCharacterSyncState.objects.create(
                character=character,
                section=KILLMAILS,
                next_due_at=self.now,
                synced_at=self.now - timedelta(days=days),
            )
        body = self._get(self.recruiter).json()
        self.assertEqual(
            body["synced_at"][:10],
            (self.now - timedelta(days=5)).isoformat()[:10],
        )
