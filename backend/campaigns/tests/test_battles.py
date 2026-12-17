"""War totals by side, battles, and battle reports (services/battles.py)."""

from datetime import datetime, timedelta, timezone as dt_timezone
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from campaigns.models import (
    BattleKind,
    BattleReportStatus,
    BattleSource,
    CampaignBattle,
    CampaignParty,
    CampaignSideKillmail,
    PartyKind,
    PartySide,
    SideOutcome,
)
from campaigns.services import battle_reports, battle_views, battles
from campaigns.services.attribution import attribute_feed_killmail
from campaigns.tests.helpers import KAMELA, auth_headers, make_campaign
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveuniverse.models import EveConstellation, EveRegion, EveSolarSystem
from feed.models import FeedKillmail

ALLY = 99012464
ENEMY = 1988009451
GOONS = 1354830081
XHQ = 30003730
KBP = 30003731
ALLY_PILOT = 2_000_000
ENEMY_PILOT = 3_000_000
GOON_PILOT = 4_000_000
NPSI_PILOT = 6_000_000


def _one_constellation(*system_ids):
    """Seed the map so these systems share a constellation."""
    region, _ = EveRegion.objects.get_or_create(
        id=10000047, defaults={"name": "Providence"}
    )
    constellation, _ = EveConstellation.objects.get_or_create(
        id=20000999, defaults={"name": "Test", "eve_region": region}
    )
    for system_id in system_ids:
        EveSolarSystem.objects.update_or_create(
            id=system_id,
            defaults={
                "name": str(system_id),
                "eve_constellation": constellation,
                "security_status": -0.5,
            },
        )


def _killmail(
    killmail_id,
    *,
    victim_alliance,
    attacker_alliances,
    minutes=0,
    system=KAMELA,
    isk=100_000_000,
    base=None,
    victim_character=None,
    attacker_characters=None,
):
    """One feed mail. Pilots get ids of their own unless
    ``victim_character``/``attacker_characters`` (one per alliance in
    ``attacker_alliances``) name them, so a test can put the same pilots
    on several mails."""
    moment = (base or timezone.now() - timedelta(hours=1)) + timedelta(
        minutes=minutes
    )
    characters = attacker_characters or [
        5000 + killmail_id * 10 + index
        for index in range(len(attacker_alliances))
    ]
    attackers = [
        {
            "character_id": character_id,
            "alliance_id": alliance_id,
            "final_blow": index == 0,
        }
        for index, (character_id, alliance_id) in enumerate(
            zip(characters, attacker_alliances)
        )
    ]
    raw = {
        "killmail_id": killmail_id,
        "killmail_time": moment.isoformat(),
        "solar_system_id": system,
        "victim": {
            "character_id": victim_character or 9000 + killmail_id,
            "alliance_id": victim_alliance,
        },
        "attackers": attackers,
    }
    return FeedKillmail.objects.create(
        killmail_id=killmail_id,
        hash="h",
        killmail_time=moment,
        solar_system_id=system,
        raw_killmail=raw,
        zkb_meta={"totalValue": isk},
    )


class BattlesTestCase(TestCase):
    def setUp(self):
        self.campaign = make_campaign(slug="war", short_code="WAR")
        for alliance_id, side, name in (
            (ALLY, PartySide.ALLY, "C A M E L O T"),
            (
                MINMATAR_FLEET_ALLIANCE_ID,
                PartySide.ALLY,
                "Minmatar Fleet Alliance",
            ),
            (ENEMY, PartySide.ENEMY, "Curatores Veritatis Alliance"),
        ):
            CampaignParty.objects.create(
                campaign=self.campaign,
                kind=PartyKind.ALLIANCE,
                side=side,
                alliance_id=alliance_id,
                name=name,
            )
        self.sides = battles.Sides(self.campaign)

    def _score(self, victim, attackers):
        raw = {
            "victim": {"character_id": 1, "alliance_id": victim},
            "attackers": [
                {"character_id": 10 + i, "alliance_id": a}
                for i, a in enumerate(attackers)
            ],
        }
        return battles.score(raw, self.sides)

    def test_score_by_side(self):
        self.assertEqual(
            self._score(ENEMY, [ALLY, GOONS])["outcome"], SideOutcome.DESTROYED
        )
        self.assertEqual(
            self._score(ALLY, [ENEMY])["outcome"], SideOutcome.LOST
        )
        self.assertEqual(
            self._score(ENEMY, [GOONS])["outcome"], SideOutcome.OTHER
        )
        # Friendly fire is not a loss.
        self.assertEqual(
            self._score(ALLY, [ALLY])["outcome"], SideOutcome.OTHER
        )

    def test_npc_attackers_do_not_make_a_loss(self):
        raw = {
            "victim": {"character_id": 1, "alliance_id": ALLY},
            "attackers": [{"corporation_id": 1000125}],
        }
        self.assertEqual(
            battles.score(raw, self.sides)["outcome"], SideOutcome.OTHER
        )

    def test_unenlisted_kill_counts_for_the_war(self):
        attribute_feed_killmail(
            _killmail(1, victim_alliance=ENEMY, attacker_alliances=[ALLY])
        )
        row = CampaignSideKillmail.objects.get(campaign=self.campaign)
        self.assertEqual(row.outcome, SideOutcome.DESTROYED)
        self.assertEqual(row.ally_alliance_ids, [ALLY])
        totals = battles.war_totals(self.campaign)
        self.assertEqual(totals["isk_destroyed"], 100_000_000)
        self.assertEqual(totals["kills"], 1)

    def test_outside_scope_is_not_counted(self):
        attribute_feed_killmail(
            _killmail(
                1, victim_alliance=ENEMY, attacker_alliances=[ALLY], system=XHQ
            )
        )
        self.assertFalse(CampaignSideKillmail.objects.exists())

    def _fight(
        self, start_id, count, minutes_apart=5, offset=0, pilots=5, **kwargs
    ):
        """Allies and enemies trading kills: ``pilots`` a side, every one
        of them on every mail their side wins."""
        allies = [ALLY_PILOT + n for n in range(pilots)]
        enemies = [ENEMY_PILOT + n for n in range(pilots)]
        for index in range(count):
            ally_wins = index % 2
            attribute_feed_killmail(
                _killmail(
                    start_id + index,
                    victim_alliance=ENEMY if ally_wins else ALLY,
                    victim_character=(enemies if ally_wins else allies)[
                        index % pilots
                    ],
                    attacker_alliances=[ALLY if ally_wins else ENEMY] * pilots,
                    attacker_characters=allies if ally_wins else enemies,
                    minutes=offset + index * minutes_apart,
                    base=timezone.now() - timedelta(hours=6),
                    **kwargs,
                )
            )

    def test_rebuild_groups_kills_into_battles(self):
        self._fight(1, 4)
        self._fight(100, 3, offset=120)
        result = battles.rebuild_feed_battles(self.campaign)
        self.assertEqual(result["battles"], 2)
        first = CampaignBattle.objects.get(anchor_killmail_id=1)
        self.assertEqual(first.killmail_count, 4)
        self.assertEqual(first.isk_destroyed, 400_000_000)
        self.assertEqual(first.solar_system_id, KAMELA)
        self.assertEqual(first.ally_alliance_ids, [ALLY])
        self.assertEqual(first.kind, BattleKind.BATTLE)
        self.assertEqual(
            (first.our_pilot_count, first.their_pilot_count), (5, 5)
        )
        self.assertFalse(first.npsi)
        self.assertFalse(first.third_party)
        self.assertEqual(battles.war_totals(self.campaign)["battles"], 2)

    def test_rebuild_is_stable_and_lists_small_fights_as_kills(self):
        self._fight(1, 4)
        self._fight(100, 2, offset=120, pilots=4)
        battles.rebuild_feed_battles(self.campaign)
        battles.rebuild_feed_battles(self.campaign)
        self.assertEqual(
            sorted(
                CampaignBattle.objects.values_list(
                    "anchor_killmail_id", "kind"
                )
            ),
            [(1, BattleKind.BATTLE), (100, BattleKind.KILLS)],
        )
        self.assertEqual(
            [
                b.anchor_killmail_id
                for b in battles.visible_battles(self.campaign)
            ],
            [1],
        )
        self.assertEqual(
            [
                b.anchor_killmail_id
                for b in battles.visible_battles(
                    self.campaign, kind=BattleKind.KILLS
                )
            ],
            [100],
        )
        self.assertEqual(battles.war_totals(self.campaign)["battles"], 1)

    def _record(self, killmail_id, *, system, victim, attackers, minutes):
        return battles.record_feed_killmail(
            self.campaign,
            _killmail(
                killmail_id,
                victim_alliance=victim,
                attacker_alliances=attackers,
                minutes=minutes,
                system=system,
                base=timezone.now() - timedelta(hours=6),
            ),
            sides=self.sides,
        )

    def test_rebuild_leaves_out_systems_no_ally_fought_in(self):
        _one_constellation(KAMELA, KBP)
        self._fight(1, 3)
        # A third party's kills next door, in the same constellation.
        for index in range(3):
            self._record(
                50 + index,
                system=KBP,
                victim=GOONS,
                attackers=[ENEMY],
                minutes=1 + index * 5,
            )
        battles.rebuild_feed_battles(self.campaign)
        battle = CampaignBattle.objects.get()
        self.assertEqual(battle.system_ids, [KAMELA])
        self.assertEqual(battle.killmail_count, 3)
        self.assertEqual(battle.isk_destroyed, 300_000_000)
        self.assertFalse(
            CampaignSideKillmail.objects.filter(
                solar_system_id=KBP, battle__isnull=False
            ).exists()
        )

    def test_friendly_fire_keeps_its_system_in_the_battle(self):
        _one_constellation(KAMELA, KBP)
        self._fight(1, 3)
        # An ally ship killed by allies: not a loss, but allies were there.
        self._record(60, system=KBP, victim=ALLY, attackers=[ALLY], minutes=2)
        battles.rebuild_feed_battles(self.campaign)
        battle = CampaignBattle.objects.get()
        self.assertEqual(sorted(battle.system_ids), sorted([KAMELA, KBP]))
        self.assertEqual(battle.killmail_count, 4)

    def test_small_fight_is_kills_once_other_systems_are_left_out(self):
        _one_constellation(KAMELA, KBP)
        self._fight(1, 2, pilots=1)
        self._record(
            70, system=KBP, victim=GOONS, attackers=[ENEMY], minutes=3
        )
        result = battles.rebuild_feed_battles(self.campaign)
        self.assertEqual(result["battles"], 1)
        kills = CampaignBattle.objects.get()
        self.assertEqual(kills.kind, BattleKind.KILLS)
        self.assertEqual(kills.system_ids, [KAMELA])
        self.assertEqual(kills.killmail_count, 2)
        self.assertEqual(battles.war_totals(self.campaign)["battles"], 0)

    def _skirmish(self, start_id, *, ours, theirs, system, minutes=0):
        """Each of ``theirs`` killed by all of ``ours``, then each of
        ``ours`` killed by all of ``theirs``. Pilots are (id, alliance)."""
        killmail_id = start_id
        for victims, attackers in ((theirs, ours), (ours, theirs)):
            for character_id, alliance_id in victims:
                self._record_pilots(
                    killmail_id,
                    system=system,
                    victim=(character_id, alliance_id),
                    attackers=attackers,
                    minutes=minutes,
                )
                killmail_id += 1
                minutes += 1

    def _record_pilots(
        self, killmail_id, *, system, victim, attackers, minutes
    ):
        return battles.record_feed_killmail(
            self.campaign,
            _killmail(
                killmail_id,
                victim_character=victim[0],
                victim_alliance=victim[1],
                attacker_characters=[c for c, _ in attackers],
                attacker_alliances=[a for _, a in attackers],
                minutes=minutes,
                system=system,
                base=timezone.now() - timedelta(hours=6),
            ),
            sides=self.sides,
        )

    def test_third_party_battle_is_listed_but_never_counted(self):
        _one_constellation(KAMELA, KBP)
        self._fight(1, 4)
        # Goons and the enemy, 5v5 next door, no ally on any mail.
        self._skirmish(
            50,
            ours=[(GOON_PILOT + n, GOONS) for n in range(5)],
            theirs=[(ENEMY_PILOT + 10 + n, ENEMY) for n in range(6)],
            system=KBP,
            minutes=2,
        )
        battles.rebuild_feed_battles(self.campaign)
        ours = CampaignBattle.objects.get(anchor_killmail_id=1)
        third = CampaignBattle.objects.get(anchor_killmail_id=50)
        self.assertFalse(ours.third_party)
        self.assertEqual(ours.system_ids, [KAMELA])
        self.assertTrue(third.third_party)
        self.assertEqual(third.kind, BattleKind.BATTLE)
        self.assertEqual(third.system_ids, [KBP])
        self.assertEqual(
            (third.our_pilot_count, third.their_pilot_count), (6, 5)
        )
        self.assertFalse(third.npsi)
        self.assertEqual(third.ally_alliance_ids, [])

        self.assertEqual(
            [b.id for b in battles.visible_battles(self.campaign)], [ours.id]
        )
        self.assertEqual(
            {
                b.id
                for b in battles.visible_battles(
                    self.campaign, third_party=True
                )
            },
            {ours.id, third.id},
        )
        totals = battles.war_totals(self.campaign)
        self.assertEqual(totals["battles"], 1)
        self.assertEqual(totals["kills"], 2)
        self.assertEqual(totals["losses"], 2)

    def test_third_party_brawl_hours_later_in_our_system_is_its_own(self):
        # An ally kill at 0:00, then a chain of third-party kills every 20
        # minutes reaching a 5v5 brawl at 2:05 in the same system.
        self._fight(1, 2)
        for index in range(6):
            self._record(
                40 + index,
                system=KAMELA,
                victim=GOONS,
                attackers=[ENEMY],
                minutes=20 + index * 20,
            )
        self._skirmish(
            50,
            ours=[(GOON_PILOT + n, GOONS) for n in range(5)],
            theirs=[(ENEMY_PILOT + 10 + n, ENEMY) for n in range(5)],
            system=KAMELA,
            minutes=125,
        )
        battles.rebuild_feed_battles(self.campaign)
        ours = CampaignBattle.objects.get(anchor_killmail_id=1)
        self.assertFalse(ours.third_party)
        self.assertEqual(ours.killmail_count, 3)
        self.assertEqual(ours.isk_destroyed, 300_000_000)
        third = CampaignBattle.objects.get(third_party=True)
        self.assertEqual(third.kind, BattleKind.BATTLE)
        self.assertFalse(
            CampaignSideKillmail.objects.filter(
                killmail_id__gte=50, battle=ours
            ).exists()
        )

    def test_third_party_kill_next_to_ours_stays_in_our_battle(self):
        self._fight(1, 2)
        self._record(
            40, system=KAMELA, victim=GOONS, attackers=[ENEMY], minutes=10
        )
        battles.rebuild_feed_battles(self.campaign)
        battle = CampaignBattle.objects.get()
        self.assertEqual(battle.killmail_count, 3)

    def test_two_systems_twenty_minutes_apart_stay_one_battle(self):
        _one_constellation(KAMELA, KBP)
        self._fight(1, 2)
        # Allies kill two ships next door 20 minutes after the last kill.
        for index in range(2):
            self._record(
                10 + index,
                system=KBP,
                victim=ENEMY,
                attackers=[ALLY],
                minutes=25 + index,
            )
        battles.rebuild_feed_battles(self.campaign)
        battle = CampaignBattle.objects.get()
        self.assertEqual(sorted(battle.system_ids), sorted([KAMELA, KBP]))

    def test_small_third_party_fight_is_left_out(self):
        _one_constellation(KAMELA, KBP)
        self._skirmish(
            50,
            ours=[(GOON_PILOT + n, GOONS) for n in range(4)],
            theirs=[(ENEMY_PILOT + n, ENEMY) for n in range(6)],
            system=KBP,
        )
        result = battles.rebuild_feed_battles(self.campaign)
        self.assertEqual(result["battles"], 0)
        self.assertFalse(CampaignBattle.objects.exists())

    def test_npsi_fleet_with_a_few_allies(self):
        # Two of ours in a fleet of seven; the other five are in no party.
        fleet = [(ALLY_PILOT, ALLY), (ALLY_PILOT + 1, ALLY)] + [
            (NPSI_PILOT + n, None) for n in range(5)
        ]
        self._skirmish(
            1,
            ours=fleet,
            theirs=[(ENEMY_PILOT + n, ENEMY) for n in range(5)],
            system=KAMELA,
        )
        battles.rebuild_feed_battles(self.campaign)
        battle = CampaignBattle.objects.get()
        self.assertEqual(battle.kind, BattleKind.BATTLE)
        self.assertTrue(battle.npsi)
        self.assertFalse(battle.third_party)
        self.assertEqual(
            (battle.our_pilot_count, battle.their_pilot_count), (7, 5)
        )

    def test_legacy_mails_are_reclassified_after_backfill(self):
        # Three kills, one pilot a side, recorded before the sides were.
        self._fight(1, 3, pilots=1)
        CampaignSideKillmail.objects.update(
            participants_recorded=False,
            victim_character_id=None,
            attacker_character_ids=[],
            ally_character_ids=[],
        )
        battles.rebuild_feed_battles(self.campaign, hours=None)
        battle = CampaignBattle.objects.get()
        # The old rule: three kills make a battle.
        self.assertEqual(battle.kind, BattleKind.BATTLE)

        result = battles.backfill_participants(self.campaign)
        self.assertEqual(result, {"feed": 3, "esi": 0, "missing": 0})
        self.assertFalse(
            CampaignSideKillmail.objects.filter(
                participants_recorded=False
            ).exists()
        )
        battles.rebuild_feed_battles(self.campaign, hours=None)
        battle.refresh_from_db()
        self.assertEqual(battle.kind, BattleKind.KILLS)
        self.assertEqual(
            (battle.our_pilot_count, battle.their_pilot_count), (1, 1)
        )

    def test_backfill_from_esi_once_the_feed_purged_the_mail(self):
        self._fight(1, 3, pilots=1)
        raws = {
            fk.killmail_id: fk.raw_killmail
            for fk in FeedKillmail.objects.all()
        }
        CampaignSideKillmail.objects.update(
            participants_recorded=False,
            victim_character_id=None,
            attacker_character_ids=[],
            ally_character_ids=[],
        )
        FeedKillmail.objects.all().delete()

        def fetch(killmail_id, killmail_hash):
            self.assertEqual(killmail_hash, "h")
            if killmail_id == 2:
                return None
            if killmail_id == 3:
                raise RuntimeError("ESI down")
            return raws[killmail_id]

        with self.assertLogs(
            "campaigns.services.battles", "WARNING"
        ), mock.patch("campaigns.services.battles.time.sleep") as sleep:
            result = battles.backfill_participants(
                self.campaign, fetch_esi=fetch
            )
        self.assertEqual(result, {"feed": 0, "esi": 1, "missing": 2})
        # Paced: a pause before every read but the first.
        self.assertEqual(sleep.call_count, 2)
        row = CampaignSideKillmail.objects.get(killmail_id=1)
        self.assertTrue(row.participants_recorded)
        self.assertEqual(row.victim_character_id, ALLY_PILOT)
        self.assertEqual(row.attacker_character_ids, [ENEMY_PILOT])
        self.assertEqual(row.ally_character_ids, [ALLY_PILOT])
        # Without ESI the rest stay to retry.
        self.assertEqual(
            battles.backfill_participants(self.campaign),
            {"feed": 0, "esi": 0, "missing": 2},
        )

    def test_backfill_stops_asking_esi_when_its_budget_is_spent(self):
        self._fight(1, 3, pilots=1)
        CampaignSideKillmail.objects.update(participants_recorded=False)
        FeedKillmail.objects.all().delete()
        fetch = mock.Mock(return_value=None)
        with mock.patch(
            "campaigns.services.battles.esi_budget.can_spend",
            side_effect=[True, False],
        ), self.assertLogs("campaigns.services.battles", "WARNING"):
            result = battles.backfill_participants(
                self.campaign, fetch_esi=fetch, esi_sleep_seconds=0
            )
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(result, {"feed": 0, "esi": 0, "missing": 3})

    def test_rebuild_command_reclassifies_every_campaign(self):
        self._fight(1, 3, pilots=1)
        raws = {
            fk.killmail_id: fk.raw_killmail
            for fk in FeedKillmail.objects.all()
        }
        CampaignSideKillmail.objects.update(participants_recorded=False)
        battles.rebuild_feed_battles(self.campaign, hours=None)
        # The feed purged them: only ESI still has the mails.
        FeedKillmail.objects.all().delete()
        out = StringIO()
        with mock.patch(
            "campaigns.management.commands.rebuild_campaign_battles"
            ".fetch_esi_killmail",
            side_effect=lambda killmail_id, _hash: raws[killmail_id],
        ) as fetch, mock.patch("campaigns.services.battles.time.sleep"):
            call_command("rebuild_campaign_battles", "--all", stdout=out)
        self.assertEqual(fetch.call_count, 3)
        self.assertIn("war: ", out.getvalue())
        self.assertIn("'esi': 3", out.getvalue())
        self.assertEqual(CampaignBattle.objects.get().kind, BattleKind.KILLS)
        with self.assertRaises(CommandError):
            call_command("rebuild_campaign_battles", stdout=out)


class SplitSidesTestCase(TestCase):
    """``battles.split_sides`` on hand-written participant records."""

    @staticmethod
    def _mail(victim, attackers, allies=()):
        return {
            "victim_character_id": victim,
            "attacker_character_ids": list(attackers),
            "ally_character_ids": [
                pilot for pilot in [victim, *attackers] if pilot in allies
            ],
            "participants_recorded": True,
        }

    def _trade(self, ours, theirs, allies):
        """Each side kills each pilot of the other once."""
        return [self._mail(v, ours, allies) for v in theirs] + [
            self._mail(v, theirs, allies) for v in ours
        ]

    def test_five_a_side_is_a_battle(self):
        ours, theirs = range(1, 6), range(11, 16)
        found, against, allies = battles.split_sides(
            self._trade(ours, theirs, allies=set(ours))
        )
        self.assertEqual(found, set(ours))
        self.assertEqual(against, set(theirs))
        self.assertEqual(allies, set(ours))
        self.assertTrue(battles.is_battle(found, against))

    def test_four_against_six_is_kills(self):
        ours, theirs = range(1, 5), range(11, 17)
        found, against, _ = battles.split_sides(
            self._trade(ours, theirs, allies=set(ours))
        )
        self.assertEqual((len(found), len(against)), (4, 6))
        self.assertFalse(battles.is_battle(found, against))

    def test_npsi_fleet_counts_its_other_pilots_on_our_side(self):
        allies = {1, 2}
        fleet = [1, 2, 21, 22, 23, 24, 25]
        found, against, on_our_side = battles.split_sides(
            self._trade(fleet, range(11, 16), allies=allies)
        )
        self.assertEqual(found, set(fleet))
        self.assertEqual(on_our_side, allies)
        self.assertEqual(len(against), 5)

    def test_friendly_fire_keeps_both_on_our_side(self):
        ours, theirs = range(1, 6), range(11, 16)
        mails = self._trade(ours, theirs, allies=set(ours))
        mails.append(self._mail(1, [2], allies=set(ours)))
        found, against, _ = battles.split_sides(mails)
        self.assertEqual(found, set(ours))
        self.assertEqual(against, set(theirs))

    def test_a_third_party_on_both_sides_mails_keeps_the_sides_apart(self):
        # Pilot 99 whores on a kill of each side: the 6 v 6 stays a battle.
        ours, theirs = list(range(1, 7)), list(range(11, 17))
        mails = [self._mail(11, [*ours[:5], 99], allies=set(ours))]
        mails.append(self._mail(6, [*theirs[1:], 99], allies=set(ours)))
        mails += self._trade(ours, theirs, allies=set(ours))
        found, against, _ = battles.split_sides(mails)
        self.assertTrue(set(ours) <= found)
        self.assertTrue(set(theirs) <= against)
        self.assertFalse(found & against)
        self.assertTrue(battles.is_battle(found, against))

    def test_a_third_party_alone_with_each_side_keeps_the_sides_apart(self):
        # The only link between the sides' fleets is one pilot who helped both.
        ours, theirs = list(range(1, 6)), list(range(11, 16))
        mails = [
            self._mail(31, [*ours, 99], allies=set(ours)),
            self._mail(32, [*theirs, 99], allies=set(ours)),
            self._mail(99, [41], allies=set(ours)),
            self._mail(1, theirs, allies=set(ours)),
        ]
        found, against, _ = battles.split_sides(mails)
        self.assertTrue(set(ours) <= found)
        self.assertTrue(set(theirs) <= against)
        self.assertTrue(battles.is_battle(found, against))

    def test_allies_on_separate_mails_are_one_side(self):
        # Allies 1 and 2 never shared a mail, but both are ours.
        mails = [self._mail(11, [1], {1, 2}), self._mail(12, [2], {1, 2})]
        found, against, _ = battles.split_sides(mails)
        self.assertEqual(found, {1, 2})
        self.assertEqual(against, {11, 12})

    def test_third_party_fight_puts_the_bigger_side_first(self):
        found, against, allies = battles.split_sides(
            self._trade(range(1, 6), range(11, 18), allies=set())
        )
        self.assertEqual(found, set(range(11, 18)))
        self.assertEqual(against, set(range(1, 6)))
        self.assertEqual(allies, set())

    def test_unrecorded_or_empty_mails_have_no_sides(self):
        legacy = self._mail(11, [1, 2], {1, 2})
        legacy["participants_recorded"] = False
        self.assertEqual(battles.split_sides([legacy]), (set(), set(), set()))
        self.assertEqual(battles.split_sides([]), (set(), set(), set()))
        # An NPC kill: a victim and no player attacker.
        self.assertEqual(
            battles.split_sides([self._mail(11, [])]), (set(), set(), set())
        )


class BattleReportTestCase(TestCase):
    def setUp(self):
        self.campaign = make_campaign(slug="war", short_code="WAR")
        CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.ALLIANCE,
            side=PartySide.ALLY,
            alliance_id=ALLY,
            name="C A M E L O T",
        )

    def test_check_url(self):
        battle_reports.check_url(
            "https://br.evetools.org/br/6b0dbf11ef09ed58e1b0bff0"
        )
        battle_reports.check_url(
            "https://zkillboard.com/related/30003729/202611301800/"
        )
        with self.assertRaises(battle_reports.ReportError):
            battle_reports.check_url("https://example.com/br/1")

    def test_related_window(self):
        window = battle_reports.related_window(
            "https://zkillboard.com/related/30003729/202611301800/"
        )
        self.assertEqual(window.system_ids, [30003729])
        self.assertEqual(
            window.start, datetime(2026, 11, 30, 17, 0, tzinfo=dt_timezone.utc)
        )

    def test_parse_preview(self):
        with mock.patch(
            "campaigns.services.battle_reports.EveSolarSystem.objects"
        ) as systems:
            systems.filter.return_value.values_list.return_value = [
                ("KBP7-G", 30003729),
                ("XHQ-7V", XHQ),
            ]
            window = battle_reports.parse_preview(
                "KBP7-G (Providence), XHQ-7V (Providence)\n2026-11-30 18:23 ET"
            )
        self.assertEqual(window.system_ids, [30003729, XHQ])
        self.assertEqual(
            window.start, datetime(2026, 11, 30, 18, 8, tzinfo=dt_timezone.utc)
        )

    def test_unreadable_report_needs_a_zkillboard_link(self):
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://br.evetools.org/br/6b0dbf11ef09ed58e1b0bff0",
        )
        with mock.patch.object(
            battle_reports, "read_brtools_preview", return_value=None
        ):
            status = battle_reports.import_report(battle)
        self.assertEqual(status, BattleReportStatus.NEEDS_LINK)

    def test_crashed_import_is_unavailable(self):
        # pylint: disable-next=import-outside-toplevel
        from campaigns.tasks import import_campaign_battle_report

        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://zkillboard.com/related/30003730/202611301800/",
        )
        with mock.patch.object(
            battle_reports,
            "backfill_system_window",
            side_effect=RuntimeError("ESI 502"),
        ):
            with self.assertRaises(RuntimeError):
                import_campaign_battle_report(battle.id)
        battle.refresh_from_db()
        self.assertEqual(battle.report_status, BattleReportStatus.UNAVAILABLE)

    def test_zkill_not_answering_says_so(self):
        # pylint: disable-next=import-outside-toplevel
        from feed.helpers.zkill_backfill import ZkillUnavailable

        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://zkillboard.com/related/30003730/202611071800/",
        )
        with mock.patch.object(
            battle_reports,
            "backfill_system_window",
            side_effect=ZkillUnavailable("zkill", found=[]),
        ):
            status = battle_reports.import_report(battle, sleep_seconds=0)
        self.assertEqual(status, BattleReportStatus.UNAVAILABLE)

    def test_kills_found_before_zkill_stopped_still_count(self):
        # pylint: disable-next=import-outside-toplevel
        from feed.helpers.zkill_backfill import ZkillUnavailable

        _killmail(
            7,
            victim_alliance=ENEMY,
            attacker_alliances=[ALLY],
            system=XHQ,
            base=timezone.now() - timedelta(days=20),
        )
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://zkillboard.com/related/30003730/202611071800/",
        )
        with mock.patch.object(
            battle_reports,
            "backfill_system_window",
            side_effect=ZkillUnavailable("zkill", found=[7]),
        ):
            status = battle_reports.import_report(battle, sleep_seconds=0)
        self.assertEqual(status, BattleReportStatus.UNAVAILABLE)
        battle.refresh_from_db()
        self.assertEqual(battle.killmail_count, 1)

    def test_no_kills_is_failed(self):
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://zkillboard.com/related/30003730/202611071800/",
        )
        with mock.patch.object(
            battle_reports, "backfill_system_window", return_value=[]
        ):
            status = battle_reports.import_report(battle, sleep_seconds=0)
        self.assertEqual(status, BattleReportStatus.FAILED)

    def test_import_counts_kills_outside_the_campaign(self):
        moment = timezone.now() - timedelta(hours=2)
        _killmail(
            7,
            victim_alliance=ENEMY,
            attacker_alliances=[ALLY],
            system=XHQ,
            base=moment,
        )
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://zkillboard.com/related/30003730/202611301800/",
        )
        with mock.patch.object(
            battle_reports, "backfill_system_window", return_value=[7]
        ):
            status = battle_reports.import_report(battle, sleep_seconds=0)
        self.assertEqual(status, BattleReportStatus.IMPORTED)
        battle.refresh_from_db()
        self.assertEqual(battle.killmail_count, 1)
        self.assertEqual(battle.solar_system_id, XHQ)
        row = CampaignSideKillmail.objects.get(killmail_id=7)
        self.assertTrue(row.from_report)
        self.assertEqual(
            battles.war_totals(self.campaign)["isk_destroyed"], 100_000_000
        )

        # A rebuild never takes a report's kills back.
        battles.rebuild_feed_battles(self.campaign, hours=None)
        row.refresh_from_db()
        self.assertEqual(row.battle_id, battle.id)

        battle_reports.remove_report(battle)
        self.assertFalse(CampaignSideKillmail.objects.exists())

    def _report(self):
        return CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://zkillboard.com/related/30003730/202611301800/",
        )

    def test_report_battle_gets_its_sides(self):
        moment = timezone.now() - timedelta(hours=2)
        _killmail(
            7,
            victim_alliance=ENEMY,
            victim_character=ENEMY_PILOT,
            attacker_alliances=[ALLY] * 3,
            attacker_characters=[ALLY_PILOT + n for n in range(3)],
            system=XHQ,
            base=moment,
        )
        # Recorded earlier without who stood where.
        CampaignSideKillmail.objects.create(
            campaign=self.campaign,
            killmail_id=7,
            killmail_time=moment,
            solar_system_id=XHQ,
            outcome=SideOutcome.DESTROYED,
        )
        battle = self._report()
        with mock.patch.object(
            battle_reports, "backfill_system_window", return_value=[7]
        ):
            battle_reports.import_report(battle, sleep_seconds=0)
        battle.refresh_from_db()
        self.assertEqual(
            (battle.our_pilot_count, battle.their_pilot_count), (3, 1)
        )
        self.assertEqual(battle.kind, BattleKind.BATTLE)
        self.assertTrue(battle_views.sides_known(battle))

    def test_report_without_killmail_bodies_has_unknown_sides(self):
        moment = timezone.now() - timedelta(hours=2)
        feed = _killmail(
            7,
            victim_alliance=ENEMY,
            attacker_alliances=[ALLY],
            system=XHQ,
            base=moment,
        )
        CampaignSideKillmail.objects.create(
            campaign=self.campaign,
            killmail_id=7,
            killmail_time=moment,
            solar_system_id=XHQ,
            outcome=SideOutcome.DESTROYED,
            victim_side="",
        )
        FeedKillmail.objects.filter(id=feed.id).update(raw_killmail={})
        battle = self._report()
        with mock.patch.object(
            battle_reports, "backfill_system_window", return_value=[7]
        ), mock.patch.object(
            battle_reports, "fetch_esi_killmail", return_value=None
        ):
            battle_reports.import_report(battle, sleep_seconds=0)
        battle.refresh_from_db()
        self.assertEqual(battle.kind, BattleKind.BATTLE)
        self.assertFalse(battle_views.sides_known(battle))

    def test_report_sides_recount_after_a_backfill(self):
        moment = timezone.now() - timedelta(hours=2)
        _killmail(
            7,
            victim_alliance=ENEMY,
            victim_character=ENEMY_PILOT,
            attacker_alliances=[ALLY] * 2,
            attacker_characters=[ALLY_PILOT, ALLY_PILOT + 1],
            system=XHQ,
            base=moment,
        )
        battle = self._report()
        CampaignSideKillmail.objects.create(
            campaign=self.campaign,
            battle=battle,
            killmail_id=7,
            killmail_time=moment,
            solar_system_id=XHQ,
            outcome=SideOutcome.DESTROYED,
        )
        battles.refresh_battle(battle)
        self.assertEqual(battle.our_pilot_count, 0)
        battles.backfill_participants(self.campaign)
        battles.refresh_report_battles(self.campaign)
        battle.refresh_from_db()
        self.assertEqual(
            (battle.our_pilot_count, battle.their_pilot_count), (2, 1)
        )

    def test_import_leaves_out_systems_no_ally_fought_in(self):
        moment = timezone.now() - timedelta(hours=2)
        _killmail(
            7,
            victim_alliance=ENEMY,
            attacker_alliances=[ALLY],
            system=XHQ,
            base=moment,
        )
        # Brought in by the report only, in a system no ally was in.
        _killmail(
            8,
            victim_alliance=GOONS,
            attacker_alliances=[ENEMY],
            system=KBP,
            base=moment,
        )
        # In the campaign's scope already, no ally on it either.
        in_scope = _killmail(
            9, victim_alliance=GOONS, attacker_alliances=[ENEMY], base=moment
        )
        battles.record_feed_killmail(self.campaign, in_scope)
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://br.evetools.org/br/0123456789abcdef01234567",
        )
        window = battle_reports.ReportWindow(
            [XHQ, KBP, KAMELA], moment - timedelta(hours=1), moment
        )
        with mock.patch.object(
            battle_reports, "read_brtools_preview", return_value=window
        ), mock.patch.object(
            battle_reports,
            "backfill_system_window",
            side_effect=[[7], [8], [9]],
        ):
            status = battle_reports.import_report(battle, sleep_seconds=0)
        self.assertEqual(status, BattleReportStatus.IMPORTED)
        battle.refresh_from_db()
        self.assertEqual(battle.system_ids, [XHQ])
        self.assertEqual(battle.killmail_count, 1)
        self.assertEqual(battle.isk_destroyed, 100_000_000)
        self.assertFalse(
            CampaignSideKillmail.objects.filter(killmail_id=8).exists()
        )
        self.assertIsNone(
            CampaignSideKillmail.objects.get(killmail_id=9).battle_id
        )

    def test_removing_a_report_keeps_kills_in_scope(self):
        feed_killmail = _killmail(
            8, victim_alliance=ENEMY, attacker_alliances=[ALLY]
        )
        attribute_feed_killmail(feed_killmail)
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://zkillboard.com/related/30003069/202611301800/",
        )
        with mock.patch.object(
            battle_reports, "backfill_system_window", return_value=[8]
        ):
            battle_reports.import_report(battle, sleep_seconds=0)
        row = CampaignSideKillmail.objects.get(killmail_id=8)
        self.assertEqual(row.battle_id, battle.id)
        self.assertFalse(row.from_report)

        battle_reports.remove_report(battle)
        row.refresh_from_db()
        # Back to the feed: one kill of ours is listed under kills.
        self.assertEqual(row.battle.source, BattleSource.FEED)
        self.assertEqual(row.battle.kind, BattleKind.KILLS)


class BattleEndpointsTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign(slug="war", short_code="WAR")
        self.admin = User.objects.create_superuser(username="admin")
        self.member = User.objects.create(username="member")

    def test_war_and_battles_read(self):
        response = self.client.get(
            "/api/campaigns/war/war", **auth_headers(self.admin)
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["can_add_report"])
        response = self.client.get(
            "/api/campaigns/war/battles", **auth_headers(self.admin)
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def _battle(self, anchor, *, minute=0, **fields):
        return CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.FEED,
            anchor_killmail_id=anchor,
            started_at=datetime(
                2026, 11, 30, 18, minute, tzinfo=dt_timezone.utc
            ),
            solar_system_id=KAMELA,
            system_ids=[KAMELA],
            killmail_count=1,
            **fields,
        )

    def _ids(self, query=""):
        response = self.client.get(f"/api/campaigns/war/battles{query}")
        self.assertEqual(response.status_code, 200)
        return [row["id"] for row in response.json()]

    def test_battles_filter_by_kind_and_third_party(self):
        battle = self._battle(
            1, minute=3, our_pilot_count=7, their_pilot_count=5, npsi=True
        )
        kills = self._battle(
            2,
            minute=2,
            kind=BattleKind.KILLS,
            our_pilot_count=2,
            their_pilot_count=1,
        )
        third = self._battle(3, minute=1, third_party=True)

        response = self.client.get("/api/campaigns/war/battles")
        rows = response.json()
        self.assertEqual([row["id"] for row in rows], [battle.id])
        self.assertEqual(rows[0]["kind"], "battle")
        self.assertTrue(rows[0]["npsi"])
        self.assertFalse(rows[0]["third_party"])
        self.assertEqual(rows[0]["our_pilot_count"], 7)
        self.assertEqual(rows[0]["their_pilot_count"], 5)

        kill_rows = self.client.get(
            "/api/campaigns/war/battles?kind=kills"
        ).json()
        self.assertEqual([row["id"] for row in kill_rows], [kills.id])
        self.assertEqual(kill_rows[0]["kind"], "kills")
        self.assertEqual(self._ids("?third_party=true"), [battle.id, third.id])
        self.assertEqual(
            self.client.get(
                "/api/campaigns/war/battles?kind=nope"
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.get("/api/campaigns/war/war").json()["battles"], 1
        )

    def test_battles_page_by_offset_in_a_stable_order(self):
        # Two share a start: the id breaks the tie.
        first = self._battle(1, minute=5)
        tied = [self._battle(2, minute=3), self._battle(3, minute=3)]
        last = self._battle(4, minute=1)
        self._battle(5, minute=9, kind=BattleKind.KILLS)
        order = [first.id, tied[1].id, tied[0].id, last.id]

        self.assertEqual(self._ids(), order)
        self.assertEqual(self._ids("?limit=2"), order[:2])
        self.assertEqual(self._ids("?limit=2&offset=2"), order[2:])
        self.assertEqual(self._ids("?limit=2&offset=4"), [])
        self.assertEqual(self._ids("?limit=2&offset=-3"), order[:2])

    def test_battle_links_brtools_for_its_busiest_system(self):
        CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.FEED,
            anchor_killmail_id=1,
            started_at=datetime(2026, 11, 30, 18, 41, tzinfo=dt_timezone.utc),
            ended_at=datetime(2026, 11, 30, 20, 5, tzinfo=dt_timezone.utc),
            solar_system_id=XHQ,
            system_ids=[XHQ, KAMELA],
            killmail_count=3,
        )
        response = self.client.get(
            "/api/campaigns/war/battles", **auth_headers(self.admin)
        )
        [battle] = response.json()
        self.assertEqual(
            battle["brtools_url"],
            "https://br.evetools.org/related/30003730/202611301800",
        )
        self.assertNotIn("zkillboard_url", battle)

    def test_battle_links_brtools_once_per_system_at_its_start_hour(self):
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.FEED,
            anchor_killmail_id=1,
            started_at=datetime(2026, 11, 30, 18, 41, tzinfo=dt_timezone.utc),
            ended_at=datetime(2026, 11, 30, 20, 5, tzinfo=dt_timezone.utc),
            solar_system_id=XHQ,
            system_ids=[XHQ, KAMELA],
            killmail_count=5,
        )
        for killmail_id, system, hour, minute in (
            (1, XHQ, 18, 41),
            (2, XHQ, 19, 5),
            (3, XHQ, 19, 40),
            (4, KAMELA, 20, 1),
            (5, KAMELA, 20, 5),
        ):
            CampaignSideKillmail.objects.create(
                campaign=self.campaign,
                killmail_id=killmail_id,
                killmail_time=datetime(
                    2026, 11, 30, hour, minute, tzinfo=dt_timezone.utc
                ),
                solar_system_id=system,
                battle=battle,
            )
        response = self.client.get(
            "/api/campaigns/war/battles", **auth_headers(self.admin)
        )
        [row] = response.json()
        self.assertEqual(
            [link["url"] for link in row["brtools_links"]],
            [
                f"https://br.evetools.org/related/{XHQ}/202611301800",
                f"https://br.evetools.org/related/{KAMELA}/202611302000",
            ],
        )
        self.assertEqual(
            [link["solar_system_id"] for link in row["brtools_links"]],
            [XHQ, KAMELA],
        )
        self.assertEqual(row["brtools_url"], row["brtools_links"][0]["url"])
        # XHQ was fought 18:41-19:40: a link for each hour, from 18:00.
        xhq, kamela = row["systems"]
        self.assertEqual(
            [link["url"] for link in xhq["links"]],
            [
                f"https://br.evetools.org/related/{XHQ}/202611301800",
                f"https://br.evetools.org/related/{XHQ}/202611301900",
            ],
        )
        self.assertEqual(len(kamela["links"]), 1)

    def test_system_fought_over_three_hours_links_each_hour(self):
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.FEED,
            anchor_killmail_id=1,
            started_at=datetime(2026, 11, 30, 18, 17, tzinfo=dt_timezone.utc),
            ended_at=datetime(2026, 11, 30, 20, 40, tzinfo=dt_timezone.utc),
            solar_system_id=XHQ,
            system_ids=[XHQ],
            killmail_count=2,
        )
        for killmail_id, hour, minute in ((1, 18, 17), (2, 20, 40)):
            CampaignSideKillmail.objects.create(
                campaign=self.campaign,
                killmail_id=killmail_id,
                killmail_time=datetime(
                    2026, 11, 30, hour, minute, tzinfo=dt_timezone.utc
                ),
                solar_system_id=XHQ,
                battle=battle,
            )
        [row] = self.client.get(
            "/api/campaigns/war/battles", **auth_headers(self.admin)
        ).json()
        self.assertEqual(
            [link["hour"][11:16] for link in row["systems"][0]["links"]],
            ["18:00", "19:00", "20:00"],
        )
        self.assertEqual(
            row["brtools_url"],
            f"https://br.evetools.org/related/{XHQ}/202611301800",
        )

    def test_battle_lists_each_system_with_its_own_numbers(self):
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.FEED,
            anchor_killmail_id=1,
            started_at=datetime(2026, 11, 30, 18, 41, tzinfo=dt_timezone.utc),
            ended_at=datetime(2026, 11, 30, 20, 5, tzinfo=dt_timezone.utc),
            solar_system_id=KAMELA,
            system_ids=[KAMELA, XHQ],
            ally_alliance_ids=[ALLY],
            killmail_count=3,
        )
        for killmail_id, system, hour, minute, isk, allies in (
            (1, XHQ, 18, 41, 100, [ALLY]),
            (2, KAMELA, 20, 1, 400, []),
            (3, KAMELA, 20, 5, 500, [ALLY]),
        ):
            CampaignSideKillmail.objects.create(
                campaign=self.campaign,
                killmail_id=killmail_id,
                killmail_time=datetime(
                    2026, 11, 30, hour, minute, tzinfo=dt_timezone.utc
                ),
                solar_system_id=system,
                isk_value=isk,
                ally_alliance_ids=allies,
                battle=battle,
            )
        response = self.client.get(
            "/api/campaigns/war/battles", **auth_headers(self.admin)
        )
        [row] = response.json()
        self.assertEqual(
            [
                (
                    system["solar_system_id"],
                    system["started_at"][:16],
                    system["isk_destroyed"],
                    [ally["alliance_id"] for ally in system["allies"]],
                    system["brtools_url"],
                )
                for system in row["systems"]
            ],
            [
                (
                    XHQ,
                    "2026-11-30T18:41",
                    100,
                    [ALLY],
                    f"https://br.evetools.org/related/{XHQ}/202611301800",
                ),
                (
                    KAMELA,
                    "2026-11-30T20:01",
                    900,
                    [ALLY],
                    f"https://br.evetools.org/related/{KAMELA}/202611302000",
                ),
            ],
        )

    def test_battle_system_without_kills_falls_back_to_the_battle(self):
        started = datetime(2026, 11, 30, 18, 41, tzinfo=dt_timezone.utc)
        CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            started_at=started,
            solar_system_id=XHQ,
            system_ids=[XHQ],
            ally_alliance_ids=[ALLY],
        )
        response = self.client.get(
            "/api/campaigns/war/battles", **auth_headers(self.admin)
        )
        [system] = response.json()[0]["systems"]
        self.assertEqual(system["solar_system_id"], XHQ)
        self.assertEqual(system["started_at"][:16], "2026-11-30T18:41")
        self.assertEqual(system["isk_destroyed"], 0)
        self.assertEqual(system["allies"], [])
        self.assertEqual(
            system["brtools_url"],
            f"https://br.evetools.org/related/{XHQ}/202611301800",
        )

    def test_battle_rows_cost_the_same_queries_for_more_battles(self):
        def add(anchor):
            battle = CampaignBattle.objects.create(
                campaign=self.campaign,
                source=BattleSource.FEED,
                anchor_killmail_id=anchor,
                started_at=datetime(
                    2026, 11, 30, 18, anchor, tzinfo=dt_timezone.utc
                ),
                solar_system_id=XHQ,
                system_ids=[XHQ, KAMELA],
                ally_alliance_ids=[ALLY],
                killmail_count=1,
            )
            CampaignSideKillmail.objects.create(
                campaign=self.campaign,
                killmail_id=anchor,
                killmail_time=battle.started_at,
                solar_system_id=KAMELA,
                battle=battle,
            )

        def count():
            rows = list(battles.visible_battles(self.campaign))
            with CaptureQueriesContext(connection) as queries:
                battle_views.battle_rows_for(rows, self.campaign, self.admin)
            return len(queries)

        add(1)
        one = count()
        add(2)
        add(3)
        self.assertEqual(count(), one)

    def test_add_report_needs_coordinator(self):
        url = "/api/campaigns/war/battles/reports"
        body = {"url": "https://zkillboard.com/related/30003069/202611301800/"}
        response = self.client.post(
            url,
            body,
            content_type="application/json",
            **auth_headers(self.member),
        )
        self.assertEqual(response.status_code, 403)

        with mock.patch(
            "campaigns.tasks.import_campaign_battle_report.delay"
        ) as delay, self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                url,
                body,
                content_type="application/json",
                **auth_headers(self.admin),
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "report")
        delay.assert_called_once()

        bad = self.client.post(
            url,
            {"url": "https://example.com/x"},
            content_type="application/json",
            **auth_headers(self.admin),
        )
        self.assertEqual(bad.status_code, 400)

    def test_remove_report(self):
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://zkillboard.com/related/30003069/202611301800/",
        )
        refused = self.client.delete(
            f"/api/campaigns/war/battles/{battle.id}",
            **auth_headers(self.member),
        )
        self.assertEqual(refused.status_code, 403)
        self.assertTrue(CampaignBattle.objects.exists())

        response = self.client.delete(
            f"/api/campaigns/war/battles/{battle.id}",
            **auth_headers(self.admin),
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(CampaignBattle.objects.exists())
