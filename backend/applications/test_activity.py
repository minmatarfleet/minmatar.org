"""GET /api/applications/corporations/{id}/applications/{id}/activity: the
applicant's characters and kills, for the corporation's recruiters only."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.db import connection
from django.db.models import signals
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from esi.models import Token
from eveuniverse.models import (
    EveCategory,
    EveConstellation,
    EveGroup,
    EveRegion,
    EveSolarSystem,
    EveType,
)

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
from eveonline.constants import (
    AMARR_FACTION_ID,
    CALDARI_FACTION_ID,
    GALLENTE_FACTION_ID,
    MINMATAR_FACTION_ID,
    MINMATAR_FLEET_ALLIANCE_ID,
)
from eveonline.tests.member_alliance import member_alliance
from timezones.models import PilotTimezone

HURRICANE = 24702
GURISTAS_FACTION_ID = 500010  # pirate faction warfare, not one of the four
RIFTER = 587
# The request: sign-in, application, review rights (5), main, characters,
# kills (4), skill points, ages, fetch times, hull name, top system, stored
# timezone, corp history, cyno skills.
QUERIES = 21


def _iso(when):
    """A datetime as the API writes it (UTC, milliseconds)."""
    return when.isoformat(timespec="milliseconds").replace("+00:00", "Z")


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
            corporation_id=98726134,
            name="Rattini Tribe",
            alliance=member_alliance(),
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

    def _kill(
        self,
        character,
        days_ago,
        attackers=1,
        ship=HURRICANE,
        solar_system_id=30002537,
        when=None,
    ):
        """A kill by character with `attackers` on the mail."""
        self.killmail_id += 1
        killmail = EveCharacterKillmail.objects.create(
            id=self.killmail_id,
            killmail_id=self.killmail_id,
            killmail_hash="x",
            killmail_time=when or (self.now - timedelta(days=days_ago)),
            solar_system_id=solar_system_id,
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
                    "minmatar_standing": None,
                    "security_status": None,
                    "cyno_types": [],
                },
                {
                    "character_id": 2002,
                    "character_name": "Alt",
                    "is_main": False,
                    "days_old": None,
                    "skill_points": None,
                    "minmatar_standing": None,
                    "security_status": None,
                    "cyno_types": [],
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

    def test_applicant_is_refused(self):
        self._kill(self.alt, 4)
        self.assertEqual(self._get(self.user).status_code, 403)
        # Even if the applicant happens to be a recruiter of the corporation.
        self.corporation.recruiters.add(self.main)
        self.assertEqual(self._get(self.user).status_code, 403)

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

    def test_recruiter_sees_zeros_and_nulls_when_applicant_has_no_data(self):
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
                        "minmatar_standing": None,
                        "security_status": None,
                        "cyno_types": [],
                    }
                    for character_id, name in ((2001, "Main"), (2002, "Alt"))
                ],
                "kills": 0,
                "solo": 0,
                "small_gang": 0,
                "fleet": 0,
                "losses": 0,
                "top_ship_type_id": None,
                "top_ship_name": None,
                "top_space": None,
                "timezone": {
                    "brackets": [],
                    "source": None,
                    "secondary": [],
                    "weekend": [],
                },
                "active_tz": None,
                "weekly_activity": [0] * 13,
                "last_active_at": None,
                "synced_at": None,
                "sync_warning": "unsynced",
                "corp_history_12m_count": 0,
                "corp_history_synced_at": None,
                "militia_stint": None,
                "fleet_stint": None,
                "discord_thread_url": None,
                "transferred_at": None,
                "nudges_paused_until": None,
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
        orphaned = self._character(2003, "Orphaned")
        orphaned.user = None
        orphaned.save(update_fields=["user"])
        orphaned.token.delete()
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
            corporation_id=98000002,
            name="Other Corp",
            alliance=member_alliance(),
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
        EveCharacter.objects.filter(user=self.user).update(user=None)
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
        self.assertIsNone(body["sync_warning"])

    def test_standings_and_security_status_returned_per_character(self):
        self.main.minmatar_standing = -3.4
        self.main.security_status = -1.8
        self.main.save(update_fields=["minmatar_standing", "security_status"])
        body = self._get(self.recruiter).json()
        main_row = body["characters"][0]
        alt_row = body["characters"][1]
        self.assertAlmostEqual(main_row["minmatar_standing"], -3.4)
        self.assertAlmostEqual(main_row["security_status"], -1.8)
        self.assertIsNone(alt_row["minmatar_standing"])
        self.assertIsNone(alt_row["security_status"])

    def test_sync_warning_reports_unsynced_or_suspended_only_when_unhealthy(
        self,
    ):
        body = self._get(self.recruiter).json()
        self.assertEqual(body["sync_warning"], "unsynced")

        self.alt.esi_suspended = True
        self.alt.save(update_fields=["esi_suspended"])
        body = self._get(self.recruiter).json()
        self.assertEqual(body["sync_warning"], "token_suspended")

    def test_gang_split_weekly_activity_and_active_tz(self):
        # 21:00 in London on every day, so the inferred timezone doesn't
        # change with daylight saving time.
        base = self.now.astimezone(ZoneInfo("Europe/London")).replace(
            hour=21, minute=0, second=0, microsecond=0
        )
        self._kill(self.main, 2, attackers=1, when=base - timedelta(days=2))
        self._kill(self.main, 3, attackers=4, when=base - timedelta(days=3))
        self._kill(self.alt, 10, attackers=12, when=base - timedelta(days=10))
        body = self._get(self.recruiter).json()
        self.assertEqual(
            (body["solo"], body["small_gang"], body["fleet"]), (1, 1, 1)
        )
        self.assertEqual(body["top_ship_type_id"], HURRICANE)
        self.assertEqual(len(body["weekly_activity"]), 13)
        self.assertEqual(sum(body["weekly_activity"]), 3)
        # Fewer than 5 events: reports the UTC window without a TZ bracket.
        self.assertIsNotNone(body["active_tz"])
        self.assertIsInstance(body["active_tz"]["start_hour"], int)
        self.assertIsInstance(body["active_tz"]["end_hour"], int)
        self.assertIsNone(body["active_tz"]["bracket"])

        for days in (4, 5, 6):
            self._kill(
                self.main, days, attackers=2, when=base - timedelta(days=days)
            )
        body = self._get(self.recruiter).json()
        self.assertEqual(body["active_tz"]["bracket"], "EUTZ")

    def test_stored_pilot_timezone_returned_as_timezone_tag(self):
        PilotTimezone.objects.create(
            user=self.user,
            home="EU",
            home_source="activity",
            brackets=["EUTZ", "USTZ"],
            assessed_at=self.now,
            changed_at=self.now,
        )
        body = self._get(self.recruiter).json()
        self.assertEqual(
            body["timezone"],
            {
                "brackets": ["EUTZ", "USTZ"],
                "source": "activity",
                "secondary": ["USTZ"],
                "weekend": [],
            },
        )

    def test_top_space_handles_lowsec_pochven_and_wormhole(self):
        heimatar = EveRegion.objects.create(id=10000030, name="Heimatar")
        constellation = EveConstellation.objects.create(
            id=20000371, name="Hed", eve_region=heimatar
        )
        EveSolarSystem.objects.create(
            id=30002537,
            name="Amamake",
            security_status=0.4,
            eve_constellation=constellation,
        )
        self._kill(self.main, 2, solar_system_id=30002537)
        self.assertEqual(
            self._get(self.recruiter).json()["top_space"],
            {"region_name": "Heimatar", "space_type": "lowsec"},
        )

        pochven = EveRegion.objects.create(id=10000070, name="Pochven")
        pochven_c = EveConstellation.objects.create(
            id=20000700, name="Krai Veles", eve_region=pochven
        )
        EveSolarSystem.objects.create(
            id=30000141,
            name="Niarja",
            security_status=-1.0,
            eve_constellation=pochven_c,
        )
        for days in (1, 3):
            self._kill(self.main, days, solar_system_id=30000141)
        self.assertEqual(
            self._get(self.recruiter).json()["top_space"],
            {"region_name": None, "space_type": "pochven"},
        )

        wh_region = EveRegion.objects.create(id=11000001, name="A-R00001")
        wh_c = EveConstellation.objects.create(
            id=21000001, name="A-C00001", eve_region=wh_region
        )
        EveSolarSystem.objects.create(
            id=31000001,
            name="J123456",
            security_status=-1.0,
            eve_constellation=wh_c,
        )
        for days in (1, 2, 3):
            self._kill(self.alt, days, solar_system_id=31000001)
        self.assertEqual(
            self._get(self.recruiter).json()["top_space"],
            {"region_name": "A-R00001", "space_type": "wormhole"},
        )

    def _stint(self, record_id, corporation_id, days_ago, **extra):
        return EveCharacterCorporationHistory.objects.create(
            character=self.main,
            record_id=record_id,
            corporation_id=corporation_id,
            start_date=self.now - timedelta(days=days_ago),
            **extra,
        )

    def _long_history(self):
        """Oldest first: Amarr militia, a FL33T corp, then six plain corps,
        so both stints are older than the five newest rows."""
        self._stint(1, 1000179, 2000)  # 24th Imperial Crusade
        self._stint(2, 98000100, 1800, alliance_id=MINMATAR_FLEET_ALLIANCE_ID)
        for index in range(6):
            self._stint(3 + index, 98000200 + index, 1500 - index * 280)

    def test_militia_and_fleet_stints_come_from_the_whole_history(self):
        self._long_history()
        body = self._get(self.recruiter).json()
        self.assertEqual(
            body["militia_stint"],
            {
                "faction_code": "amarr_militia",
                "corporation_id": 1000179,
                "start_date": _iso(self.now - timedelta(days=2000)),
                "end_date": _iso(self.now - timedelta(days=1800)),
            },
        )
        self.assertEqual(
            body["fleet_stint"],
            {
                "faction_code": "minmatar_fleet",
                "corporation_id": 98000100,
                "start_date": _iso(self.now - timedelta(days=1800)),
                "end_date": _iso(self.now - timedelta(days=1500)),
            },
        )
        # The stint list the card no longer shows isn't sent.
        self.assertNotIn("corp_history", body)
        self.assertEqual(body["corp_history_12m_count"], 2)

    def test_amarr_militia_wins_over_a_newer_militia(self):
        self._stint(1, 1000179, 900)  # Amarr militia
        self._stint(2, 1000180, 600)  # Caldari militia, newer
        self._stint(3, 98000300, 300, faction_id=MINMATAR_FACTION_ID)
        body = self._get(self.recruiter).json()
        self.assertEqual(
            body["militia_stint"]["faction_code"], "amarr_militia"
        )
        self.assertEqual(body["militia_stint"]["corporation_id"], 1000179)

    def test_without_amarr_the_newest_militia_is_sent(self):
        self._stint(1, 1000180, 900)  # Caldari militia
        self._stint(2, 98000300, 600, faction_id=MINMATAR_FACTION_ID)
        self._stint(3, 98000400, 300)
        stint = self._get(self.recruiter).json()["militia_stint"]
        self.assertEqual(stint["faction_code"], "minmatar_militia")
        self.assertEqual(stint["corporation_id"], 98000300)
        self.assertEqual(
            stint["end_date"], _iso(self.now - timedelta(days=300))
        )

    def test_current_stints_have_no_end_and_amarr_beats_fl33t(self):
        self._stint(1, 98000100, 400, alliance_id=MINMATAR_FLEET_ALLIANCE_ID)
        # A corp in the Amarr militia that was also in a FL33T alliance
        # reads as Amarr militia, as the card did before.
        self._stint(
            2,
            98000500,
            10,
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            faction_id=AMARR_FACTION_ID,
        )
        body = self._get(self.recruiter).json()
        self.assertEqual(body["militia_stint"]["corporation_id"], 98000500)
        self.assertIsNone(body["militia_stint"]["end_date"])
        self.assertEqual(body["fleet_stint"]["corporation_id"], 98000100)
        self.assertEqual(
            body["fleet_stint"]["end_date"],
            _iso(self.now - timedelta(days=10)),
        )

    def test_history_without_militia_or_fleet_sends_nulls(self):
        self._stint(1, 98000400, 900)
        self._stint(2, 98000401, 30)
        body = self._get(self.recruiter).json()
        self.assertIsNone(body["militia_stint"])
        self.assertIsNone(body["fleet_stint"])
        self.assertEqual(body["corp_history_12m_count"], 2)

    def test_corp_history_synced_at_is_the_mains(self):
        self.assertIsNone(
            self._get(self.recruiter).json()["corp_history_synced_at"]
        )
        synced = self.now - timedelta(hours=5)
        self.main.corporation_history_synced_at = synced
        self.main.save(update_fields=["corporation_history_synced_at"])
        # An alt's fetch time is not the main's.
        self.alt.corporation_history_synced_at = self.now
        self.alt.save(update_fields=["corporation_history_synced_at"])
        self.assertEqual(
            self._get(self.recruiter).json()["corp_history_synced_at"],
            _iso(synced),
        )

    def test_corp_history_fields_are_recruiter_only(self):
        self._long_history()
        self.main.corporation_history_synced_at = self.now
        self.main.save(update_fields=["corporation_history_synced_at"])
        for response, status in (
            (self.client.get(self.url), 401),
            (self._get(self.user), 403),
            (self._get(self.stranger), 403),
            (
                self._get(
                    self.recruiter, self._url(self.application.pk, 98000001)
                ),
                404,
            ),
        ):
            self.assertEqual(response.status_code, status)
            self.assertNotIn("militia_stint", response.json())
            self.assertNotIn("corp_history_synced_at", response.json())

    def test_break_pirate_faction_is_not_a_militia_stint(self):
        self._stint(1, 98000700, 900, faction_id=GALLENTE_FACTION_ID)
        self._stint(2, 98000800, 300, faction_id=GURISTAS_FACTION_ID)
        stint = self._get(self.recruiter).json()["militia_stint"]
        self.assertEqual(stint["faction_code"], "gallente_militia")
        self.assertEqual(stint["corporation_id"], 98000700)
        self.assertEqual(
            stint["end_date"], _iso(self.now - timedelta(days=300))
        )

    def test_break_duplicate_start_dates_keep_record_id_order(self):
        # ESI resync: two rows with the same start date. The higher record id
        # is current; the other ends when it starts.
        self._stint(1, 98000400, 500)
        self._stint(2, 1000179, 100)  # Amarr militia
        self._stint(3, 98000401, 100)
        body = self._get(self.recruiter).json()
        stint = body["militia_stint"]
        self.assertEqual(stint["corporation_id"], 1000179)
        self.assertEqual(
            stint["end_date"], _iso(self.now - timedelta(days=100))
        )
        self.assertEqual(body["corp_history_12m_count"], 3)

    def test_break_superuser_sees_the_corp_history_fields(self):
        self._long_history()
        self.main.corporation_history_synced_at = self.now
        self.main.save(update_fields=["corporation_history_synced_at"])
        boss = User.objects.create(username="boss", is_superuser=True)
        body = self._get(boss).json()
        self.assertEqual(body["militia_stint"]["corporation_id"], 1000179)
        self.assertEqual(body["fleet_stint"]["corporation_id"], 98000100)
        self.assertEqual(body["corp_history_synced_at"], _iso(self.now))

    def test_break_synced_with_no_rows_sends_zero_and_the_time(self):
        # The card reads a 0 count as "not synced" whatever the time says.
        self.main.corporation_history_synced_at = self.now
        self.main.save(update_fields=["corporation_history_synced_at"])
        body = self._get(self.recruiter).json()
        self.assertEqual(body["corp_history_12m_count"], 0)
        self.assertIsNone(body["militia_stint"])
        self.assertIsNone(body["fleet_stint"])

    def test_break_any_stored_history_counts_at_least_one(self):
        # A single stint from years ago is current, so the count is never 0
        # once rows exist (0 means "not synced" on the card).
        self._stint(1, 98000400, 4000)
        self.assertEqual(
            self._get(self.recruiter).json()["corp_history_12m_count"], 1
        )

    def test_cyno_capabilities_are_detected_and_private_to_recruiters(self):
        covert_alt = self._character(2003, "Covert Alt")
        no_cyno_alt = self._character(2004, "Plain Alt")
        br_alt = self._character(2005, "Blockade Runner Alt")
        skills = [
            # main: Hard + Covert (CFT V, Cloaking IV, Recon Ships I)
            (self.main, 21603, "Cynosural Field Theory", 5),
            (self.main, 11579, "Cloaking", 4),
            (self.main, 22761, "Recon Ships", 1),
            # alt: Indy cyno only (CFT I)
            (self.alt, 21603, "Cynosural Field Theory", 1),
            # covert_alt: Covert only (CFT V, Cloaking IV, Covert Ops I)
            (covert_alt, 21603, "Cynosural Field Theory", 5),
            (covert_alt, 11579, "Cloaking", 4),
            (covert_alt, 12093, "Covert Ops", 1),
            # no_cyno_alt: Recon Ships without Cynosural Field Theory
            (no_cyno_alt, 22761, "Recon Ships", 4),
            # br_alt: Covert via Transport Ships (Blockade Runner)
            (br_alt, 21603, "Cynosural Field Theory", 5),
            (br_alt, 11579, "Cloaking", 4),
            (br_alt, 19719, "Transport Ships", 1),
        ]
        for character, skill_id, skill_name, level in skills:
            EveCharacterSkill.objects.create(
                character=character,
                skill_id=skill_id,
                skill_name=skill_name,
                skill_points=100_000,
                skill_level=level,
            )

        recruiter_body = self._get(self.recruiter).json()
        by_id = {
            row["character_id"]: row["cyno_types"]
            for row in recruiter_body["characters"]
        }
        self.assertEqual(by_id[2001], ["hard", "covert"])
        self.assertEqual(by_id[2002], ["indy"])
        self.assertEqual(by_id[2003], ["covert"])
        self.assertEqual(by_id[2004], [])
        self.assertEqual(by_id[2005], ["covert"])
        self.assertEqual(self._get(self.user).status_code, 403)

    def test_corp_history_costs_one_query_however_long(self):
        with CaptureQueriesContext(connection) as without_history:
            self._get(self.recruiter)
        self._long_history()
        # One history query, and no corporation name lookups (19 before).
        self.assertEqual(len(without_history), 17)
        with self.assertNumQueries(17):
            body = self._get(self.recruiter).json()
        self.assertIsNotNone(body["militia_stint"])

    def test_query_count_with_corp_history_stays_flat_across_alts(self):
        self._long_history()
        with CaptureQueriesContext(connection) as two:
            self._get(self.recruiter)
        for character_id in (2003, 2004, 2005):
            character = self._character(character_id, f"Alt {character_id}")
            EveCharacterSkill.objects.create(
                character=character,
                skill_id=21603,
                skill_name="Cynosural Field Theory",
                skill_points=100_000,
                skill_level=1,
            )
        with self.assertNumQueries(len(two)):
            self._get(self.recruiter)

    # Try-to-break-it pass (verify-feature).

    def test_break_an_alts_militia_and_fleet_history_is_not_sent(self):
        for record_id, corporation_id, days, extra in (
            (1, 1000179, 900, {}),
            (2, 98000100, 600, {"alliance_id": MINMATAR_FLEET_ALLIANCE_ID}),
        ):
            EveCharacterCorporationHistory.objects.create(
                character=self.alt,
                record_id=record_id,
                corporation_id=corporation_id,
                start_date=self.now - timedelta(days=days),
                **extra,
            )
        self._stint(10, 98000400, 30)
        body = self._get(self.recruiter).json()
        self.assertIsNone(body["militia_stint"])
        self.assertIsNone(body["fleet_stint"])
        self.assertEqual(body["corp_history_12m_count"], 1)

    def test_break_of_two_amarr_stints_the_newer_is_sent(self):
        self._stint(1, 1000179, 1500)
        self._stint(2, 98000400, 1200)
        self._stint(3, 98000500, 800, faction_id=AMARR_FACTION_ID)
        self._stint(4, 98000401, 500)
        self._stint(5, 98000300, 100, faction_id=MINMATAR_FACTION_ID)
        stint = self._get(self.recruiter).json()["militia_stint"]
        self.assertEqual(stint["faction_code"], "amarr_militia")
        self.assertEqual(stint["corporation_id"], 98000500)
        self.assertEqual(
            stint["start_date"], _iso(self.now - timedelta(days=800))
        )
        self.assertEqual(
            stint["end_date"], _iso(self.now - timedelta(days=500))
        )

    def test_break_of_two_fleet_stints_the_current_one_is_sent(self):
        self._stint(1, 98000100, 1500, alliance_id=MINMATAR_FLEET_ALLIANCE_ID)
        self._stint(2, 98000400, 1000)
        self._stint(3, 98000101, 200, alliance_id=MINMATAR_FLEET_ALLIANCE_ID)
        stint = self._get(self.recruiter).json()["fleet_stint"]
        self.assertEqual(stint["faction_code"], "minmatar_fleet")
        self.assertEqual(stint["corporation_id"], 98000101)
        self.assertIsNone(stint["end_date"])

    def test_break_tribal_liberation_force_npc_corp_is_minmatar_militia(self):
        self._stint(1, 1000182, 400)  # Tribal Liberation Force, no faction_id
        self._stint(2, 98000400, 100)
        stint = self._get(self.recruiter).json()["militia_stint"]
        self.assertEqual(stint["faction_code"], "minmatar_militia")
        self.assertEqual(stint["corporation_id"], 1000182)
        self.assertEqual(
            stint["end_date"], _iso(self.now - timedelta(days=100))
        )

    def test_a_fl33t_corp_in_the_minmatar_militia_is_only_a_fleet_stint(self):
        # Owner's decision: a FL33T stint gives the Minmatar Fleet tag only,
        # never also a militia tag, so an older militia stint is the one sent.
        self._stint(1, 1000180, 900)  # Caldari militia
        self._stint(2, 98000400, 600)
        self._stint(
            3,
            98000100,
            200,
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            faction_id=MINMATAR_FACTION_ID,
        )
        body = self._get(self.recruiter).json()
        self.assertEqual(body["fleet_stint"]["corporation_id"], 98000100)
        self.assertEqual(
            body["militia_stint"]["faction_code"], "caldari_militia"
        )
        EveCharacterCorporationHistory.objects.filter(
            character=self.main, record_id__in=(1, 2)
        ).delete()
        body = self._get(self.recruiter).json()
        self.assertIsNotNone(body["fleet_stint"])
        self.assertIsNone(body["militia_stint"])

    def test_militia_npc_corporations_count_without_a_stored_faction(self):
        # State Protectorate, then Federal Defense Union, neither with a
        # faction stored: both are militia stints, the newer is sent.
        self._stint(1, 1000180, 900)
        self._stint(2, 1000181, 600)
        self._stint(3, 98000400, 300)
        stint = self._get(self.recruiter).json()["militia_stint"]
        self.assertEqual(stint["faction_code"], "gallente_militia")
        self.assertEqual(stint["corporation_id"], 1000181)
        self.assertEqual(
            stint["end_date"], _iso(self.now - timedelta(days=300))
        )
        EveCharacterCorporationHistory.objects.filter(
            character=self.main, corporation_id=1000181
        ).delete()
        stint = self._get(self.recruiter).json()["militia_stint"]
        self.assertEqual(stint["faction_code"], "caldari_militia")
        self.assertEqual(stint["corporation_id"], 1000180)

    def test_break_caldari_militia_only_is_sent_as_caldari(self):
        self._stint(1, 98000600, 300, faction_id=CALDARI_FACTION_ID)
        stint = self._get(self.recruiter).json()["militia_stint"]
        self.assertEqual(stint["faction_code"], "caldari_militia")
        self.assertIsNone(stint["end_date"])

    def test_break_changing_main_moves_every_corp_history_field(self):
        self._long_history()
        self.main.corporation_history_synced_at = self.now - timedelta(days=9)
        self.main.save(update_fields=["corporation_history_synced_at"])
        alt_synced = self.now - timedelta(hours=1)
        self.alt.corporation_history_synced_at = alt_synced
        self.alt.save(update_fields=["corporation_history_synced_at"])
        EveCharacterCorporationHistory.objects.create(
            character=self.alt,
            record_id=50,
            corporation_id=98000300,
            faction_id=MINMATAR_FACTION_ID,
            start_date=self.now - timedelta(days=40),
        )
        EvePlayer.objects.filter(user=self.user).update(
            primary_character=self.alt
        )
        body = self._get(self.recruiter).json()
        self.assertEqual(body["corp_history_synced_at"], _iso(alt_synced))
        self.assertEqual(body["corp_history_12m_count"], 1)
        self.assertEqual(body["militia_stint"]["corporation_id"], 98000300)
        self.assertIsNone(body["fleet_stint"])

    def test_break_no_main_sends_no_corp_history_even_with_rows(self):
        self._long_history()
        self.main.corporation_history_synced_at = self.now
        self.main.save(update_fields=["corporation_history_synced_at"])
        EvePlayer.objects.filter(user=self.user).delete()
        body = self._get(self.recruiter).json()
        self.assertEqual(body["corp_history_12m_count"], 0)
        self.assertIsNone(body["corp_history_synced_at"])
        self.assertIsNone(body["militia_stint"])
        self.assertIsNone(body["fleet_stint"])

    def test_break_main_without_a_token_still_has_its_corp_history(self):
        self._stint(1, 1000179, 300)
        self._stint(2, 98000400, 100)
        Token.objects.filter(character_id=2001).delete()
        body = self._get(self.recruiter).json()
        self.assertEqual(body["militia_stint"]["corporation_id"], 1000179)
        self.assertEqual(body["corp_history_12m_count"], 2)

    def test_break_12m_count_counts_stints_overlapping_the_year(self):
        # Stint 2 ended 366 days ago: outside. Stint 3 started 366 days ago
        # and ended 364 days ago: inside. Stint 4 is current: inside.
        self._stint(1, 98000400, 2000)
        self._stint(2, 98000401, 1000)
        self._stint(3, 98000402, 366)
        self._stint(4, 98000403, 364)
        body = self._get(self.recruiter).json()
        self.assertEqual(body["corp_history_12m_count"], 2)

    def test_break_a_stint_older_than_a_newer_record_id_still_ends_right(self):
        # Rows stored out of record_id order (a resync): dates decide.
        self._stint(5, 98000400, 100)
        self._stint(3, 1000179, 500)
        self._stint(4, 98000401, 300)
        stint = self._get(self.recruiter).json()["militia_stint"]
        self.assertEqual(stint["corporation_id"], 1000179)
        self.assertEqual(
            stint["end_date"], _iso(self.now - timedelta(days=300))
        )

    @override_settings(DISCORD_GUILD_ID=1041384161505722368)
    def test_application_thread_and_reviewer_meta_visibility(self):
        self.application.discord_thread_id = 123456789
        self.application.transferred_at = self.now - timedelta(days=2)
        self.application.nudges_paused_until = self.now + timedelta(days=3)
        self.application.save(
            update_fields=[
                "discord_thread_id",
                "transferred_at",
                "nudges_paused_until",
            ]
        )
        recruiter_body = self._get(self.recruiter).json()
        expected_url = (
            "https://discord.com/channels/1041384161505722368/123456789"
        )
        self.assertEqual(recruiter_body["discord_thread_url"], expected_url)
        self.assertIsNotNone(recruiter_body["transferred_at"])
        self.assertIsNotNone(recruiter_body["nudges_paused_until"])
        self.assertEqual(self._get(self.user).status_code, 403)
