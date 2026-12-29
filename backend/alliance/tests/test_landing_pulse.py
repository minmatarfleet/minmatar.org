"""The homepage heartbeat and week table: totals, the Live band's pilot
lines, Fleet activity engagements, mining from ledger deltas and the 60-minute
delay on fleets and comms."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from alliance.helpers.landing_pulse import (
    _entity_names,
    _feed_rows,
    build_fast,
    build_slow,
)
from alliance.helpers.landing_week import build_week, landing_week
from app.test import TestCase
from campaigns.services import sites
from discord.models import DiscordChannelActivityRecord, DiscordUser
from eveonline.constants import (
    AMARR_FACTION_ID,
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from eveonline.helpers.characters import set_primary_character
from eveonline.helpers.characters.mining import _record_delta
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterKillmail,
    EveCharacterKillmailAttacker,
    EveCharacterFwLpPayout,
    EveCharacterMiningDelta,
    EveCorporation,
    EveCorporationContract,
    EveLocation,
)
from eveuniverse.models import (
    EveCategory,
    EveConstellation,
    EveGroup,
    EveMarketPrice,
    EveRegion,
    EveSolarSystem,
    EveType,
)
from feed.models import FeedKillmail
from fleets.models import EveFleet, EveFleetInstance, EveFleetInstanceMember
from fleets.tests import disconnect_fleet_signals
from freight.models import EveFreightRoute

ENEMY_ALLIANCE_ID = 99000001
OTHER_ENEMY_ALLIANCE_ID = 99000002


RENS = 30002510
AMAMAKE = 30002537
J_SYSTEM = 31000005


def _system(system_id, name, security, region_id, region_name):
    region, _ = EveRegion.objects.get_or_create(
        id=region_id, defaults={"name": region_name}
    )
    constellation, _ = EveConstellation.objects.get_or_create(
        id=region_id + 10000000,
        defaults={
            "name": region_name,
            "eve_region": region,
            "position_x": 0.0,
            "position_y": 0.0,
            "position_z": 0.0,
        },
    )
    return EveSolarSystem.objects.create(
        id=system_id,
        name=name,
        eve_constellation=constellation,
        security_status=security,
        position_x=0.0,
        position_y=0.0,
        position_z=0.0,
        enabled_sections=0,
    )


class LandingPulseTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.now = timezone.now()
        self.pilot = EveCharacter.objects.create(
            character_id=2001,
            character_name="Orion Sa-Solo",
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
        )
        self.wingman = EveCharacter.objects.create(
            character_id=2002,
            character_name="Ender Locke",
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
        )
        _system(RENS, "Rens", 0.9, 10000030, "Heimatar")
        EveAlliance.objects.create(
            alliance_id=ENEMY_ALLIANCE_ID, name="Snuffed Out"
        )
        EveAlliance.objects.create(
            alliance_id=OTHER_ENEMY_ALLIANCE_ID, name="Templis CALSF"
        )
        category, _ = EveCategory.objects.get_or_create(
            id=6, defaults={"name": "Ship", "published": True}
        )
        group, _ = EveGroup.objects.get_or_create(
            id=25,
            defaults={
                "name": "Frigate",
                "published": True,
                "eve_category": category,
            },
        )
        EveType.objects.get_or_create(
            id=587,
            defaults={"name": "Rifter", "published": True, "eve_group": group},
        )

    def _large_fleet(self, character, start, end):
        """A fleet of LARGE_FLEET_PILOTS with ``character`` in it."""
        disconnect_fleet_signals()
        fc = User.objects.create(username="fc")
        fleet = EveFleet.objects.create(
            start_time=start,
            type="strategic",
            status="complete",
            created_by=fc,
        )
        instance = EveFleetInstance.objects.create(id=4242, eve_fleet=fleet)
        EveFleetInstance.objects.filter(pk=instance.pk).update(
            start_time=start, end_time=end
        )
        for index in range(10):
            EveFleetInstanceMember.objects.create(
                eve_fleet_instance=instance,
                character_id=(
                    character.character_id if index == 0 else 8000 + index
                ),
                character_name=f"Pilot {index}",
                role="squad_member",
                role_name="Squad Member",
                ship_type_id=587,
                ship_name="Rifter",
                solar_system_id=30002537,
                solar_system_name="Amamake",
                squad_id=1,
                wing_id=1,
            )

    def _killmail(self, row_id, killmail_id, character, ago, **victim):
        return EveCharacterKillmail.objects.create(
            id=row_id,
            killmail_id=killmail_id,
            killmail_hash=f"h{row_id}",
            killmail_time=self.now - ago,
            solar_system_id=30002537,
            ship_type_id=587,
            attackers="[]",
            items="[]",
            character=character,
            **victim,
        )

    def _event_actions(self, data):
        return [
            (e["character_name"], e["others"], e["action"])
            for e in data["events"]
        ]

    def _week_actions(self, tab):
        return [
            (e["character_name"], e["others"], e["action"])
            for e in build_week(self.now)["tabs"][tab]
        ]

    def test_small_gang_kill_names_the_hull_and_counts_our_pilots(self):
        for row_id, character in ((1, self.pilot), (2, self.wingman)):
            self._killmail(
                row_id,
                500,
                character,
                timedelta(hours=2),
                victim_character_id=9001,
                victim_alliance_id=ENEMY_ALLIANCE_ID,
            )

        data = build_fast(self.now)

        self.assertEqual(data["day"]["ships_destroyed"], 1)
        self.assertEqual(data["week"]["ships_destroyed"], 1)
        self.assertEqual(
            self._event_actions(data),
            [("Orion Sa-Solo", 1, "killed a Rifter")],
        )
        self.assertEqual(sum(h["kills"] for h in data["hourly_kills"]), 1)
        self.assertEqual(len(data["hourly_kills"]), 24)
        line = data["events"][0]
        self.assertEqual(
            (line["verb"], line["subject"], line["subject_type"]),
            ("killed a", "Rifter", "type"),
        )
        self.assertEqual(line["subject_id"], 587)

    def test_large_fleet_kill_names_the_victims_alliance(self):
        self._large_fleet(
            self.pilot,
            self.now - timedelta(hours=3),
            self.now - timedelta(hours=1),
        )
        self._killmail(
            1,
            500,
            self.pilot,
            timedelta(hours=2),
            victim_character_id=9001,
            victim_alliance_id=ENEMY_ALLIANCE_ID,
        )

        data = build_fast(self.now)

        # A fleet fight is Fleet activity, not a Live band line.
        self.assertEqual(data["events"], [])
        self.assertIn(
            ("Orion Sa-Solo", 0, "fought Snuffed Out and won"),
            self._week_actions("kills"),
        )
        row = build_week(self.now)["tabs"]["kills"][0]
        self.assertEqual(
            (row["subject_type"], row["subject_id"]),
            ("alliance", ENEMY_ALLIANCE_ID),
        )

    def test_solo_loss_names_the_hull(self):
        self._killmail(
            3,
            501,
            self.pilot,
            timedelta(hours=3),
            victim_character_id=self.pilot.character_id,
            victim_alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
        )

        data = build_fast(self.now)

        self.assertEqual(
            self._event_actions(data), [("Orion Sa-Solo", 0, "lost a Rifter")]
        )

    def test_large_fleet_loss_names_the_largest_attacking_alliance(self):
        self._large_fleet(
            self.pilot,
            self.now - timedelta(hours=4),
            self.now - timedelta(hours=2),
        )
        killmail = self._killmail(
            3,
            501,
            self.pilot,
            timedelta(hours=3),
            victim_character_id=self.pilot.character_id,
            victim_alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
        )
        for character_id, alliance_id in (
            (9101, OTHER_ENEMY_ALLIANCE_ID),
            (9102, OTHER_ENEMY_ALLIANCE_ID),
            (9103, ENEMY_ALLIANCE_ID),
        ):
            EveCharacterKillmailAttacker.objects.create(
                killmail=killmail,
                character_id=character_id,
                alliance_id=alliance_id,
            )

        data = build_fast(self.now)

        self.assertEqual(data["day"]["ships_lost"], 1)
        self.assertEqual(data["day"]["ships_destroyed"], 0)
        self.assertIn(
            (
                "Orion Sa-Solo",
                0,
                "fought Templis CALSF and went down swinging",
            ),
            self._week_actions("kills"),
        )

    def test_kills_are_live(self):
        self._killmail(
            4,
            502,
            self.pilot,
            timedelta(minutes=20),
            victim_character_id=9001,
            victim_alliance_id=ENEMY_ALLIANCE_ID,
        )

        data = build_fast(self.now)

        self.assertEqual(data["day"]["ships_destroyed"], 1)
        self.assertEqual(
            self._event_actions(data),
            [("Orion Sa-Solo", 0, "killed a Rifter")],
        )

    def test_fleets_from_the_last_hour_are_held_back(self):
        self._large_fleet(
            self.pilot,
            self.now - timedelta(hours=2),
            self.now - timedelta(minutes=20),
        )

        data = build_fast(self.now)

        self.assertEqual(
            [e for e in data["events"] if e["kind"] == "fleet"], []
        )

    def test_comms_from_the_last_hour_are_held_back(self):
        user = User.objects.create(username="voice")
        DiscordUser.objects.create(id=7100, discord_tag="bear", user=user)
        character = EveCharacter.objects.create(
            character_id=2100, character_name="BearThatCares", user=user
        )
        set_primary_character(user, character)
        minute = (self.now - timedelta(minutes=20)).replace(
            second=0, microsecond=0
        )
        for tag in ("anna", "bear", "cass"):
            record = DiscordChannelActivityRecord.objects.create(
                activity_type=DiscordChannelActivityRecord.VOICE_MINUTE,
                username=tag,
                quantity=1,
                channel_name="Ops 1",
            )
            DiscordChannelActivityRecord.objects.filter(pk=record.pk).update(
                created_on=minute
            )

        data = build_fast(self.now)

        self.assertEqual(data["week"]["peak_comms"], 0)
        self.assertEqual(data["events"], [])

    def test_solo_kill_on_a_militia_pilot(self):
        self._killmail(
            5,
            503,
            self.pilot,
            timedelta(hours=2),
            victim_character_id=9001,
            victim_faction_id=AMARR_FACTION_ID,
        )

        data = build_fast(self.now)

        self.assertEqual(
            self._event_actions(data),
            [("Orion Sa-Solo", 0, "killed a Rifter")],
        )

    def test_voice_counts_toward_peak_comms_only(self):
        minute = (self.now - timedelta(hours=2)).replace(
            second=0, microsecond=0
        )
        for index, tag in enumerate(("anna", "bear", "cass")):
            user = User.objects.create(username=f"voice{index}")
            DiscordUser.objects.create(
                id=7000 + index, discord_tag=tag, user=user
            )
            if tag == "bear":
                character = EveCharacter.objects.create(
                    character_id=2100,
                    character_name="BearThatCares",
                    user=user,
                )
                set_primary_character(user, character)
            record = DiscordChannelActivityRecord.objects.create(
                activity_type=DiscordChannelActivityRecord.VOICE_MINUTE,
                username=tag,
                quantity=1,
                channel_name="Ops 1",
            )
            DiscordChannelActivityRecord.objects.filter(pk=record.pk).update(
                created_on=minute
            )

        data = build_fast(self.now)

        self.assertEqual(data["week"]["peak_comms"], 3)
        self.assertEqual(data["events"], [])
        self.assertNotIn("Ops 1", str(data))

    def _ore(self):
        category, _ = EveCategory.objects.get_or_create(
            id=25, defaults={"name": "Asteroid", "published": True}
        )
        group, _ = EveGroup.objects.get_or_create(
            id=462,
            defaults={
                "name": "Veldspar",
                "published": True,
                "eve_category": category,
            },
        )
        ore, _ = EveType.objects.get_or_create(
            id=1230,
            defaults={
                "name": "Veldspar",
                "published": True,
                "eve_group": group,
                "volume": 0.1,
            },
        )
        return ore

    def test_ledger_sync_records_only_what_was_added(self):
        ore = self._ore()
        today = self.now.date()
        _record_delta(self.pilot, ore, 30002537, today, 1000, None)
        _record_delta(self.pilot, ore, 30002537, today, 1500, 1000)
        _record_delta(self.pilot, ore, 30002537, today, 1500, 1500)
        _record_delta(
            self.pilot, ore, 30002537, today - timedelta(days=5), 900, None
        )

        self.assertEqual(
            list(
                EveCharacterMiningDelta.objects.values_list(
                    "quantity", flat=True
                ).order_by("quantity")
            ),
            [500, 1000],
        )

    def test_mining_lines_and_volume_come_from_deltas(self):
        ore = self._ore()
        EveCharacterMiningDelta.objects.create(
            character=self.pilot,
            eve_type=ore,
            solar_system_id=RENS,
            quantity=420000,
            observed_at=self.now - timedelta(minutes=30),
        )

        data = build_fast(self.now)

        self.assertEqual(data["day"]["mined_volume"], 42000)
        self.assertEqual(
            self._event_actions(data),
            [("Orion Sa-Solo", 0, "mined 42,000 m³ of Veldspar")],
        )
        self.assertEqual(len(build_week(self.now)["tabs"]["mining"]), 1)

    def test_one_sync_of_many_ores_is_one_line(self):
        veldspar = self._ore()
        group = veldspar.eve_group
        grades = []
        for type_id, name in (
            (17470, "Veldspar II-Grade"),
            (1228, "Scordite"),
            (17463, "Scordite II-Grade"),
            (20, "Kernite"),
            (18, "Plagioclase"),
            (1224, "Pyroxeres"),
        ):
            ore, _ = EveType.objects.get_or_create(
                id=type_id,
                defaults={
                    "name": name,
                    "published": True,
                    "eve_group": group,
                    "volume": 0.1,
                },
            )
            grades.append(ore)
        when = self.now - timedelta(minutes=30)
        for ore, quantity in zip(
            [veldspar, *grades], (100, 900, 400, 300, 200, 150, 50)
        ):
            EveCharacterMiningDelta.objects.create(
                character=self.pilot,
                eve_type=ore,
                solar_system_id=RENS,
                quantity=quantity,
                observed_at=when,
            )

        rows = build_week(self.now)["tabs"]["mining"]

        # Veldspar and Veldspar II-Grade are one ore; five ores in all, named
        # biggest first on hover.
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["verb"], "mined 210 m³ of")
        self.assertEqual(rows[0]["subject"], "5 ores")
        self.assertEqual(rows[0]["subject_id"], 17470)
        self.assertEqual(rows[0]["tail"], "")
        self.assertEqual(
            rows[0]["detail"],
            "Veldspar, Scordite, Kernite, Plagioclase, Pyroxeres",
        )

    def test_mining_names_the_main_and_marks_alt_lines(self):
        ore = self._ore()
        user = User.objects.create(username="miner")
        main = EveCharacter.objects.create(
            character_id=2003, character_name="Main Pilot", user=user
        )
        set_primary_character(user, main)
        when = self.now - timedelta(minutes=30)
        for character_id, quantity in ((2003, 500), (2004, 1000)):
            if character_id != 2003:
                EveCharacter.objects.create(
                    character_id=character_id,
                    character_name="Barge Alt",
                    user=user,
                )
            EveCharacterMiningDelta.objects.create(
                character_id=EveCharacter.objects.get(
                    character_id=character_id
                ).pk,
                eve_type=ore,
                solar_system_id=RENS,
                quantity=quantity,
                observed_at=when,
            )

        rows = build_week(self.now)["tabs"]["mining"]

        # One line per character, both under the main; the alt's line is
        # marked, and its name never shows.
        self.assertEqual(
            sorted(
                (
                    r["character_id"],
                    r["character_name"],
                    r["amount"],
                    r["on_alt"],
                )
                for r in rows
            ),
            [(2003, "Main Pilot", 50, False), (2003, "Main Pilot", 100, True)],
        )
        self.assertNotIn("Barge Alt", str(build_fast(self.now)["events"]))

    def test_mining_outside_high_sec_hides_the_pilot(self):
        ore = self._ore()
        _system(AMAMAKE, "Amamake", 0.4, 10000042, "Metropolis")
        _system(J_SYSTEM, "J100820", -0.99, 11000001, "A-R00001")
        when = self.now - timedelta(minutes=30)
        for system_id, quantity in ((AMAMAKE, 1000), (J_SYSTEM, 2000)):
            EveCharacterMiningDelta.objects.create(
                character=self.pilot,
                eve_type=ore,
                solar_system_id=system_id,
                quantity=quantity,
                observed_at=when + timedelta(minutes=quantity // 1000),
            )

        rows = build_week(self.now)["tabs"]["mining"]

        self.assertEqual(
            [
                (
                    r["character_id"],
                    r["character_name"],
                    r["region"],
                    r["undisclosed"],
                    r["on_alt"],
                )
                for r in rows
            ],
            [
                (0, "Undisclosed Character", "J-space", True, False),
                (0, "Undisclosed Character", "Metropolis", True, False),
            ],
        )
        self.assertNotIn("Orion", str(build_fast(self.now)["events"]))

    def _feed_mail(self, killmail_id, ago, attackers, victim):
        return FeedKillmail.objects.create(
            killmail_id=killmail_id,
            hash=f"f{killmail_id}",
            killmail_time=self.now - ago,
            solar_system_id=30002537,
            victim_character_id=victim.get("character_id"),
            victim_ship_type_id=587,
            attacker_summary=attackers,
            raw_killmail={"victim": {**victim, "items": []}},
        )

    def test_fresh_kills_come_from_the_feed(self):
        # The ESI sync hasn't caught up with these yet; the zKill feed has.
        ours = {"alliance_id": MINMATAR_FLEET_ALLIANCE_ID}
        self._feed_mail(
            900,
            timedelta(minutes=5),
            [
                {**ours, "character_id": self.pilot.character_id},
                {**ours, "character_id": self.wingman.character_id},
            ],
            {"character_id": 9001, "alliance_id": ENEMY_ALLIANCE_ID},
        )
        # A mail with none of ours on it stays out.
        self._feed_mail(
            901,
            timedelta(minutes=6),
            [{"character_id": 9100, "alliance_id": OTHER_ENEMY_ALLIANCE_ID}],
            {"character_id": 9002, "alliance_id": ENEMY_ALLIANCE_ID},
        )

        week = build_week(self.now)["tabs"]

        self.assertEqual(
            [(r["character_name"], r["verb"]) for r in week["kills"]],
            [("Orion Sa-Solo", "killed a")],
        )
        self.assertEqual(week["kills"][0]["others"], 1)
        self.assertEqual(len(week["fights"]), 1)
        self.assertEqual(week["fights"][0]["subject"], "Snuffed Out")

    def test_week_reads_the_feed_once_and_asks_esi_for_a_name_once(self):
        self._feed_mail(
            961,
            timedelta(minutes=5),
            [
                {
                    "alliance_id": MINMATAR_FLEET_ALLIANCE_ID,
                    "character_id": pilot.character_id,
                }
                for pilot in (self.pilot, self.wingman)
            ],
            # An alliance the site has no row for, so ESI names it.
            {"character_id": 9001, "alliance_id": 99012345},
        )
        with (
            patch(
                "alliance.helpers.landing_pulse.live_esi_allowed",
                return_value=True,
            ),
            patch(
                "alliance.helpers.landing_pulse.resolve_entity_names",
                return_value={99012345: "Named By ESI"},
            ) as resolve,
        ):
            with CaptureQueriesContext(connection) as queries:
                first = build_week(self.now)["tabs"]
            second = build_week(self.now)["tabs"]

        reads = [
            q
            for q in queries
            if "attacker_summary" in q["sql"].split("FROM")[0]
        ]
        self.assertEqual(len(reads), 1)
        self.assertEqual(resolve.call_count, 1)
        self.assertEqual(first, second)
        self.assertEqual(first["fights"][0]["subject"], "Named By ESI")

    def test_a_name_esi_could_not_give_is_asked_for_again(self):
        with (
            patch(
                "alliance.helpers.landing_pulse.live_esi_allowed",
                return_value=True,
            ),
            patch(
                "alliance.helpers.landing_pulse.resolve_entity_names",
                side_effect=[
                    {99012346: "Entity 99012346"},
                    {99012346: "Named Later"},
                ],
            ),
        ):
            self.assertEqual(_entity_names([99012346], []), {})
            self.assertEqual(
                _entity_names([99012346], []), {99012346: "Named Later"}
            )

    def test_feed_victims_come_from_columns_not_the_raw_json(self):
        # The week is rebuilt every two minutes from every feed mail of
        # seven days: reading the victim from raw_killmail JSON made that
        # query slow.
        mail = self._feed_mail(
            960,
            timedelta(minutes=5),
            [],
            {
                "character_id": self.pilot.character_id,
                "corporation_id": 98000123,
                "alliance_id": MINMATAR_FLEET_ALLIANCE_ID,
            },
        )
        FeedKillmail.objects.filter(pk=mail.pk).update(raw_killmail={})

        rows = _feed_rows(self.now - timedelta(hours=1), self.now)[960]

        self.assertEqual(
            (rows[0]["victim_corporation_id"], rows[0]["victim_alliance_id"]),
            (98000123, MINMATAR_FLEET_ALLIANCE_ID),
        )

    def test_feed_and_esi_copies_of_a_mail_count_once(self):
        self._killmail(
            41,
            950,
            self.pilot,
            timedelta(minutes=30),
            victim_character_id=9001,
            victim_alliance_id=ENEMY_ALLIANCE_ID,
        )
        self._feed_mail(
            950,
            timedelta(minutes=30),
            [
                {
                    "character_id": self.pilot.character_id,
                    "alliance_id": MINMATAR_FLEET_ALLIANCE_ID,
                }
            ],
            {"character_id": 9001, "alliance_id": ENEMY_ALLIANCE_ID},
        )

        self.assertEqual(len(build_week(self.now)["tabs"]["kills"]), 1)

    def test_associates_are_ours_not_the_enemy(self):
        # Two BUILD pilots lose ships; BUILD wingmen whored on the mails
        # alongside the hostiles. BUILD is the alt alliance: the losses are
        # ours and the side we fought is the hostile one.
        for row_id, killmail_id, character in (
            (31, 620, self.pilot),
            (32, 621, self.wingman),
        ):
            row = self._killmail(
                row_id,
                killmail_id,
                character,
                timedelta(hours=2),
                victim_character_id=character.character_id,
                victim_alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
            )
            for attacker_alliance, count in (
                (MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID, 3),
                (ENEMY_ALLIANCE_ID, 1),
            ):
                for _ in range(count):
                    EveCharacterKillmailAttacker.objects.create(
                        killmail=row, alliance_id=attacker_alliance
                    )

        rows = build_week(self.now)["tabs"]["fights"]

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["subject"], "Snuffed Out")
        self.assertEqual(
            {r["subject"] for r in build_week(self.now)["tabs"]["kills"]},
            {"Rifter"},
        )
        self.assertTrue(
            all(
                r["verb"].startswith("lost")
                for r in build_week(self.now)["tabs"]["kills"]
            )
        )

    def test_fleet_activity_groups_a_gang_and_skips_solo(self):
        # Two of ours on two kills in the same system within 20 minutes...
        for row_id, killmail_id, character, ago in (
            (11, 600, self.pilot, timedelta(hours=3)),
            (12, 601, self.wingman, timedelta(hours=3, minutes=-10)),
        ):
            self._killmail(
                row_id,
                killmail_id,
                character,
                ago,
                victim_character_id=9001,
                victim_alliance_id=ENEMY_ALLIANCE_ID,
            )
        # ...and a solo kill a day earlier, which stays out.
        self._killmail(
            13,
            602,
            self.pilot,
            timedelta(days=1),
            victim_character_id=9002,
            victim_alliance_id=ENEMY_ALLIANCE_ID,
        )

        rows = build_week(self.now)["tabs"]["fights"]

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["others"], 1)
        self.assertEqual(rows[0]["verb"], "fought")
        self.assertEqual(rows[0]["subject"], "Snuffed Out")
        # No market prices in the test DB, so nothing to value yet.
        self.assertEqual(rows[0]["amount"], 0)

    def test_fleet_activity_tail_is_isk_destroyed(self):
        EveMarketPrice.objects.create(
            eve_type=EveType.objects.get(id=587), average_price=1_250_000.0
        )
        for row_id, killmail_id, character in (
            (21, 610, self.pilot),
            (22, 610, self.wingman),
            (23, 611, self.wingman),
        ):
            self._killmail(
                row_id,
                killmail_id,
                character,
                timedelta(hours=2),
                victim_character_id=9001,
                victim_alliance_id=ENEMY_ALLIANCE_ID,
            )

        rows = build_week(self.now)["tabs"]["fights"]

        # Two kills (one shared by both pilots), each hull 1.25M.
        self.assertEqual(rows[0]["amount"], 2_500_000)
        self.assertEqual(rows[0]["tail"], "")

    def test_warzone_sites_come_from_every_payout_not_only_campaigns(self):
        """No campaign is running: the payouts alone fill the warzone."""
        sites.seed_event_codes()
        payouts = [
            ("FacWarLPPayoutEvent", 371, 120),
            ("FacWarLPPayoutEvent", 516, 15_000),
            ("FacWarLPPayoutKill", None, 3_000),
        ]
        for index, (kind, code, amount) in enumerate(payouts):
            EveCharacterFwLpPayout.objects.create(
                character=self.pilot,
                notification_id=500 + index,
                notification_type=kind,
                occurred_at=self.now - timedelta(hours=2, minutes=index),
                amount_lp=amount,
                event_code=code,
                location_id=RENS,
            )

        week = build_fast(self.now)["week"]
        rows = build_week(self.now)["tabs"]["warzone"]

        self.assertEqual((week["warzone_sites"], week["complexes"]), (2, 1))
        self.assertEqual(
            [(e["action"], e["amount"]) for e in rows],
            [
                ("captured a complex", 120),
                ("ran a supply cache site", 15_000),
            ],
        )

    def test_week_pages_twelve_rows(self):
        for index in range(13):
            self._killmail(
                100 + index,
                700 + index,
                self.pilot,
                timedelta(hours=2, minutes=index),
                victim_character_id=9001,
                victim_alliance_id=ENEMY_ALLIANCE_ID,
            )

        first = landing_week("kills", 1)
        last = landing_week("kills", 9)

        self.assertEqual((first["pages"], first["total"]), (2, 13))
        self.assertEqual(len(first["rows"]), 12)
        self.assertEqual((last["page"], len(last["rows"])), (2, 1))
        self.assertEqual(first["counts"]["kills"], 13)
        self.assertEqual(landing_week("nonsense", 1)["tab"], "fights")

    def test_month_moments_and_timezone_chart(self):
        self._killmail(
            6,
            504,
            self.pilot,
            timedelta(days=3),
            victim_character_id=9001,
            victim_alliance_id=ENEMY_ALLIANCE_ID,
        )

        data = build_slow(self.now)

        self.assertEqual(len(data["timezone_kills"]), 24)
        self.assertEqual(
            data["moments"][0]["title"], "Biggest day of the month"
        )
        self.assertEqual(data["moments"][0]["value"], 1)


class LandingPulseEndpointTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()

    def test_pulse_is_public(self):
        response = self.client.get("/api/alliance/landing/pulse")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["delay_minutes"], 60)
        self.assertEqual(len(data["hourly_kills"]), 24)
        self.assertEqual(data["events"], [])

    def test_public_pulse_hides_shadow_freight_with_a_warm_cache(self):
        origin = EveLocation.objects.create(
            location_id=60000001, solar_system_id=RENS
        )
        destination = EveLocation.objects.create(
            location_id=60000002, solar_system_id=AMAMAKE
        )
        route = EveFreightRoute.objects.create(
            origin_location=origin,
            destination_location=destination,
            active=False,
        )
        corporation = EveCorporation.objects.create(
            corporation_id=98000001, name="Courier Test Corporation"
        )
        now = timezone.now()
        for contract_id, start, end, volume, hours_ago in (
            (1, origin, destination, 900, 1),
            (2, destination, origin, 250, 1),
            (3, destination, origin, 100, 48),
        ):
            EveCorporationContract.objects.create(
                contract_id=contract_id,
                corporation=corporation,
                issuer_id=1,
                type="courier",
                status="finished",
                date_completed=now - timedelta(hours=hours_ago),
                start_location_id=start.pk,
                end_location_id=end.pk,
                volume=volume,
            )

        url = "/api/alliance/landing/pulse"
        initial = self.client.get(url).json()
        for period, count, volume in (("day", 2, 1150), ("week", 3, 1250)):
            self.assertEqual(initial[period]["freight_contracts"], count)
            self.assertEqual(initial[period]["freight_volume"], volume)

        route.shadow_contracts = True
        route.save(update_fields=["shadow_contracts"])

        public = self.client.get(url).json()
        self.assertEqual(public["generated_at"], initial["generated_at"])
        for period, count, volume in (("day", 1, 250), ("week", 2, 350)):
            self.assertEqual(public[period]["freight_contracts"], count)
            self.assertEqual(public[period]["freight_volume"], volume)

    def test_week_is_public(self):
        response = self.client.get("/api/alliance/landing/week?tab=mining")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(
            (data["tab"], data["page"], data["pages"]), ("mining", 1, 1)
        )
        self.assertEqual(data["per_page"], 12)
        self.assertEqual(data["rows"], [])
