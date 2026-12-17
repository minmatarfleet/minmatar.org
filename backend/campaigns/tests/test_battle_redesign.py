"""The Battles tab redesign: ISK we destroyed, mixed sides, third parties
beside our fights, the undisclosed phase, filters and stats, and system
names (services/battles.py, services/battle_views.py)."""

from datetime import datetime, timedelta, timezone as dt_timezone
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from campaigns.constants import battle_size
from campaigns.models import (
    BattleKind,
    BattleSource,
    CampaignBattle,
    CampaignParty,
    CampaignSideKillmail,
    CampaignSystem,
    PartyKind,
    PartySide,
    SideOutcome,
    SystemGoal,
    SystemRole,
)
from campaigns.services import battle_views, battles
from campaigns.tests.helpers import (
    KAMELA,
    KOURMONEN,
    auth_headers,
    make_campaign,
)
from campaigns.tests.test_battles import (
    ALLY,
    ALLY_PILOT,
    ENEMY,
    ENEMY_PILOT,
    GOON_PILOT,
    GOONS,
    KBP,
    XHQ,
    _killmail,
    _one_constellation,
)
from eveuniverse.models import EveSolarSystem

BASE = "/api/campaigns/war"


def _parties(campaign):
    for alliance_id, side, name in (
        (ALLY, PartySide.ALLY, "C A M E L O T"),
        (ENEMY, PartySide.ENEMY, "Curatores Veritatis Alliance"),
        (GOONS, PartySide.THIRD_PARTY, "Goonswarm Federation"),
    ):
        CampaignParty.objects.create(
            campaign=campaign,
            kind=PartyKind.ALLIANCE,
            side=side,
            alliance_id=alliance_id,
            name=name,
        )


class BattleFieldsTestCase(TestCase):
    def setUp(self):
        self.campaign = make_campaign(slug="war", short_code="WAR")
        _parties(self.campaign)
        self.sides = battles.Sides(self.campaign)
        self.base = timezone.now() - timedelta(hours=6)

    def _mail(
        self,
        killmail_id,
        *,
        victim,
        attackers,
        minutes,
        system=KAMELA,
        isk=100_000_000,
    ):
        """``victim`` and ``attackers`` are (character, alliance)."""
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
                isk=isk,
                base=self.base,
            ),
            sides=self.sides,
        )

    def _two_sided(self, start_id=1, minutes=0, pilots=5):
        allies = [(ALLY_PILOT + n, ALLY) for n in range(pilots)]
        enemies = [(ENEMY_PILOT + n, ENEMY) for n in range(pilots)]
        self._mail(
            start_id,
            victim=enemies[0],
            attackers=allies,
            minutes=minutes,
            isk=300_000_000,
        )
        self._mail(
            start_id + 1,
            victim=allies[0],
            attackers=enemies,
            minutes=minutes + 1,
            isk=50_000_000,
        )
        return allies, enemies

    def test_isk_ours_leaves_out_third_party_kills_and_our_losses(self):
        self._two_sided()
        # Next to us, a third party kills an enemy.
        self._mail(
            3,
            victim=(ENEMY_PILOT + 9, ENEMY),
            attackers=[(GOON_PILOT, GOONS)],
            minutes=2,
            isk=1_000_000_000,
        )
        battles.rebuild_feed_battles(self.campaign)
        battle = CampaignBattle.objects.get(third_party=False)
        self.assertEqual(battle.isk_ours, 300_000_000)
        self.assertEqual(battle.isk_destroyed, 1_350_000_000)
        self.assertEqual(battle.allied_count, 5)

    def test_clean_two_sided_fight_is_not_mixed(self):
        self._two_sided()
        battles.rebuild_feed_battles(self.campaign)
        self.assertFalse(CampaignBattle.objects.get().mixed_sides)

    def test_a_third_party_on_the_mails_makes_it_mixed(self):
        allies, _ = self._two_sided()
        self._mail(
            3, victim=allies[1], attackers=[(GOON_PILOT, GOONS)], minutes=2
        )
        battles.rebuild_feed_battles(self.campaign)
        self.assertTrue(
            CampaignBattle.objects.get(third_party=False).mixed_sides
        )

    def test_allies_shooting_allies_with_others_makes_it_mixed(self):
        allies, enemies = self._two_sided()
        # An ally killed by enemies with another ally on the attacker list.
        self._mail(
            3, victim=allies[1], attackers=[enemies[1], allies[2]], minutes=2
        )
        battles.rebuild_feed_battles(self.campaign)
        self.assertTrue(CampaignBattle.objects.get().mixed_sides)

    def test_third_party_battle_beside_ours_points_at_it(self):
        _one_constellation(KAMELA, KBP)
        allies, _ = self._two_sided(minutes=0)
        # Our fight moves next door and goes on there for an hour.
        for index in range(4):
            self._mail(
                20 + index,
                victim=(ENEMY_PILOT + 10 + index, ENEMY),
                attackers=allies,
                minutes=20 + index * 15,
                system=KBP,
            )
        goons = [(GOON_PILOT + n, GOONS) for n in range(5)]
        others = [(ENEMY_PILOT + 30 + n, ENEMY) for n in range(5)]
        # Back in Kamela, 45 minutes on, a third party's brawl: its own
        # battle, beside ours.
        for index, victim in enumerate(others):
            self._mail(
                50 + index, victim=victim, attackers=goons, minutes=45 + index
            )
        for index, victim in enumerate(goons):
            self._mail(
                60 + index, victim=victim, attackers=others, minutes=50 + index
            )
        battles.rebuild_feed_battles(self.campaign)
        ours = CampaignBattle.objects.get(third_party=False)
        third = CampaignBattle.objects.get(third_party=True)
        self.assertEqual(third.near_battle_id, ours.id)
        self.assertIsNone(ours.near_battle_id)

    def test_third_party_battle_two_hours_later_is_not_beside_ours(self):
        self._two_sided(minutes=0)
        goons = [(GOON_PILOT + n, GOONS) for n in range(5)]
        enemies = [(ENEMY_PILOT + 20 + n, ENEMY) for n in range(5)]
        for index, victim in enumerate(enemies):
            self._mail(
                50 + index, victim=victim, attackers=goons, minutes=150 + index
            )
        for index, victim in enumerate(goons):
            self._mail(
                60 + index,
                victim=victim,
                attackers=enemies,
                minutes=155 + index,
            )
        battles.rebuild_feed_battles(self.campaign)
        third = CampaignBattle.objects.get(third_party=True)
        self.assertIsNone(third.near_battle_id)

    def test_report_before_the_campaign_starts_is_undisclosed_phase(self):
        self.campaign.start_at = datetime(2026, 11, 29, tzinfo=dt_timezone.utc)
        self.campaign.save()
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT,
            report_url="https://br.evetools.org/br/abc",
            started_at=datetime(2026, 11, 7, 18, 1, tzinfo=dt_timezone.utc),
        )
        [row] = battle_views.battle_rows_for([battle], self.campaign, None)
        self.assertTrue(row["undisclosed_phase"])
        battle.started_at = datetime(2026, 11, 30, 18, tzinfo=dt_timezone.utc)
        [row] = battle_views.battle_rows_for([battle], self.campaign, None)
        self.assertFalse(row["undisclosed_phase"])

    def test_size_tiers(self):
        self.assertEqual(battle_size(999_999_999), "small")
        self.assertEqual(battle_size(1_000_000_000), "medium")
        self.assertEqual(battle_size(10_000_000_000), "large")
        self.assertEqual(battle_size(109_500_000_000), "huge")


class SystemNamesTestCase(TestCase):
    def test_unknown_system_queues_one_load(self):
        with mock.patch("campaigns.tasks.load_battle_systems") as task:
            with self.captureOnCommitCallbacks(execute=True):
                queued = battles.queue_missing_systems([30001232, 30001232])
        self.assertEqual(queued, [30001232])
        task.delay.assert_called_once_with([30001232])

    def test_known_system_queues_nothing(self):
        _one_constellation(KAMELA)
        with mock.patch("campaigns.tasks.load_battle_systems") as task:
            with self.captureOnCommitCallbacks(execute=True):
                queued = battles.queue_missing_systems([KAMELA])
        self.assertEqual(queued, [])
        task.delay.assert_not_called()

    def test_load_reads_only_missing_systems_from_esi(self):
        _one_constellation(KAMELA)
        client = mock.Mock()
        loaded = battles.load_systems([KAMELA, 30001232], client=client)
        self.assertEqual(loaded, 1)
        client.get_solar_system.assert_called_once_with(30001232)

    def test_battle_lists_a_loaded_system_by_name(self):
        _one_constellation(30001232)
        EveSolarSystem.objects.filter(id=30001232).update(name="7MD-S1")
        campaign = make_campaign(slug="war", short_code="WAR")
        battle = CampaignBattle.objects.create(
            campaign=campaign,
            anchor_killmail_id=1,
            started_at=timezone.now(),
            solar_system_id=30001232,
            system_ids=[30001232],
            killmail_count=1,
        )
        [row] = battle_views.battle_rows_for([battle], campaign, None)
        self.assertEqual(row["solar_system_name"], "7MD-S1")


class BattleListApiTestCase(TestCase):
    """GET /battles filters and sorts; GET /battles/stats agrees with it."""

    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign(slug="war", short_code="WAR")
        _parties(self.campaign)
        self.admin = User.objects.create_superuser(username="admin")
        day = datetime(2026, 12, 12, tzinfo=dt_timezone.utc)
        self.campaign.start_at = day - timedelta(days=10)
        self.campaign.save()
        self.big = self._battle(
            1,
            day + timedelta(hours=19),
            isk=109_500_000_000,
            pilots=540,
            systems=[XHQ, KBP],
            allies=[ALLY],
            report=False,
        )
        self.npsi = self._battle(
            2,
            day + timedelta(hours=15),
            isk=210_000_000,
            pilots=24,
            systems=[KBP],
            allies=[ALLY],
            npsi=True,
        )
        self.report = self._battle(
            3,
            day - timedelta(days=1),
            isk=5_000_000_000,
            pilots=19,
            systems=[KAMELA],
            allies=[MINMATAR],
            report=True,
        )
        self.third = self._battle(
            4,
            day + timedelta(hours=20),
            isk=0,
            isk_all=900_000_000,
            pilots=30,
            systems=[XHQ],
            third_party=True,
        )

    def _battle(
        self,
        anchor,
        started_at,
        *,
        isk,
        pilots,
        systems,
        allies=(),
        isk_all=None,
        npsi=False,
        report=False,
        third_party=False,
    ):
        battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            source=BattleSource.REPORT if report else BattleSource.FEED,
            anchor_killmail_id=None if report else anchor,
            report_url=(
                f"https://br.evetools.org/br/{anchor}" if report else ""
            ),
            started_at=started_at,
            ended_at=started_at + timedelta(minutes=30),
            solar_system_id=systems[0],
            system_ids=systems,
            ally_alliance_ids=list(allies),
            killmail_count=1,
            pilot_count=pilots,
            isk_ours=isk,
            isk_destroyed=isk_all if isk_all is not None else isk * 2,
            npsi=npsi,
            third_party=third_party,
            kind=BattleKind.BATTLE,
        )
        for index, system in enumerate(systems):
            CampaignSideKillmail.objects.create(
                campaign=self.campaign,
                battle=battle,
                killmail_id=anchor * 100 + index,
                killmail_time=started_at,
                solar_system_id=system,
                outcome=(
                    SideOutcome.OTHER if third_party else SideOutcome.DESTROYED
                ),
                participants_recorded=True,
            )
        return battle

    def _ids(self, query=""):
        response = self.client.get(
            f"{BASE}/battles{query}", **auth_headers(self.admin)
        )
        self.assertEqual(response.status_code, 200, response.content)
        return [row["id"] for row in response.json()]

    def _stats(self, query=""):
        response = self.client.get(
            f"{BASE}/battles/stats{query}", **auth_headers(self.admin)
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_default_lists_our_battles_newest_first(self):
        self.assertEqual(
            self._ids(), [self.big.id, self.npsi.id, self.report.id]
        )

    def test_show(self):
        self.assertEqual(self._ids("?show=third_party"), [self.third.id])
        self.assertEqual(self._ids("?show=all")[0], self.third.id)
        # The old parameter still means "all".
        self.assertEqual(
            self._ids("?third_party=true"), self._ids("?show=all")
        )

    def test_size_with_system_day_and_flags(self):
        self.assertEqual(
            self._ids("?size=medium"), [self.big.id, self.report.id]
        )
        self.assertEqual(self._ids("?size=huge"), [self.big.id])
        self.assertEqual(
            self._ids(f"?with_alliance={MINMATAR}"), [self.report.id]
        )
        self.assertEqual(
            self._ids(f"?with_alliance={MINMATAR}&with_alliance={ALLY}"),
            [self.big.id, self.npsi.id, self.report.id],
        )
        self.assertEqual(
            self._ids(f"?system={KBP}"), [self.big.id, self.npsi.id]
        )
        self.assertEqual(self._ids("?day=2026-12-11"), [self.report.id])
        self.assertEqual(self._ids("?npsi=true"), [self.npsi.id])
        self.assertEqual(self._ids("?report=true"), [self.report.id])
        self.assertEqual(self._ids("?multi_system=true"), [self.big.id])

    def test_sort(self):
        self.assertEqual(
            self._ids("?sort=isk"), [self.big.id, self.report.id, self.npsi.id]
        )
        self.assertEqual(
            self._ids("?sort=pilots"),
            [self.big.id, self.npsi.id, self.report.id],
        )

    def test_rows_carry_the_new_fields(self):
        response = self.client.get(
            f"{BASE}/battles", **auth_headers(self.admin)
        )
        big = response.json()[0]
        self.assertEqual(big["isk_ours"], 109_500_000_000)
        self.assertEqual(big["size"], "huge")
        self.assertTrue(big["sides_known"])
        self.assertFalse(big["undisclosed_phase"])
        self.assertIn("links", big["systems"][0])
        self.assertIn("isk_ours", big["systems"][0])

    def test_stats_match_the_list(self):
        stats = self._stats()
        self.assertEqual(stats["battles"], len(self._ids()))
        self.assertEqual(
            stats["isk_ours"], 109_500_000_000 + 210_000_000 + 5_000_000_000
        )
        self.assertEqual(
            [row["id"] for row in stats["largest"]],
            [self.big.id, self.report.id, self.npsi.id],
        )
        facets = stats["facets"]
        self.assertEqual(
            facets["show"], {"ours": 3, "third_party": 1, "all": 4}
        )
        self.assertEqual(facets["size"]["all"], 3)
        self.assertEqual(
            facets["size"]["medium"], len(self._ids("?size=medium"))
        )
        self.assertEqual(facets["npsi"], 1)
        self.assertEqual(facets["report"], 1)
        self.assertEqual(facets["multi_system"], 1)
        by_alliance = {
            row["alliance_id"]: row["count"] for row in facets["alliances"]
        }
        self.assertEqual(by_alliance, {ALLY: 2, MINMATAR: 1})
        by_system = {
            row["solar_system_id"]: row["count"] for row in facets["systems"]
        }
        self.assertEqual(by_system[KBP], len(self._ids(f"?system={KBP}")))

    def test_stats_follow_the_filters(self):
        stats = self._stats("?size=huge")
        self.assertEqual(stats["battles"], 1)
        self.assertEqual(stats["isk_ours"], 109_500_000_000)
        # Each facet counts with the other filters applied.
        self.assertEqual(stats["facets"]["size"]["all"], 3)
        self.assertEqual(stats["facets"]["npsi"], 0)

    def test_stats_days_split_ours_and_third_parties(self):
        days = {row["day"]: row for row in self._stats()["days"]}
        self.assertEqual(
            days["2026-12-12"]["isk_ours"], 109_500_000_000 + 210_000_000
        )
        self.assertEqual(days["2026-12-12"]["isk_third_party"], 900_000_000)
        self.assertEqual(days["2026-12-11"]["battles"], 1)

    def test_list_and_stats_cost_the_same_queries_for_more_battles(self):
        def count(path):
            with CaptureQueriesContext(connection) as queries:
                self.client.get(f"{BASE}/{path}", **auth_headers(self.admin))
            return len(queries)

        before = (count("battles?size=medium"), count("battles/stats"))
        for anchor in range(10, 14):
            self._battle(
                anchor,
                datetime(2026, 12, 5, anchor, tzinfo=dt_timezone.utc),
                isk=2_000_000_000,
                pilots=50,
                systems=[XHQ],
                allies=[ALLY],
            )
        self.assertEqual(
            (count("battles?size=medium"), count("battles/stats")), before
        )


MINMATAR = 99011978


@override_settings(DEBUG=True)
class SeedBattlesCommandTestCase(TestCase):
    """`seed_campaign_battles` gives a dev campaign one battle per case the
    Battles tab draws differently, and `--reset` replaces only those."""

    def setUp(self):
        self.campaign = make_campaign(slug="seeded", short_code="SED")
        CampaignSystem.objects.create(
            campaign=self.campaign,
            solar_system_id=KOURMONEN,
            name="Kourmonen",
            goal=SystemGoal.HOLD,
            role=SystemRole.PRIMARY,
        )

    def _seed(self, *args):
        call_command(
            "seed_campaign_battles",
            "--slug",
            "seeded",
            *args,
            stdout=StringIO(),
        )

    def test_seeds_each_case(self):
        self._seed()
        seeded = CampaignBattle.objects.filter(campaign=self.campaign)
        # No Catch in the test database: five of the six.
        self.assertEqual(seeded.count(), 5)
        self.assertTrue(seeded.filter(mixed_sides=True).exists())
        near = seeded.get(third_party=True)
        self.assertIsNotNone(near.near_battle)
        self.assertTrue(
            seeded.filter(started_at__lt=self.campaign.start_at).exists()
        )
        unknown = seeded.get(source="report", pilot_count=140)
        self.assertFalse(battle_views.sides_known(unknown))
        longest = seeded.get(isk_ours=52_300_000_000)
        rows = battle_views.battle_rows_for([longest], self.campaign, None)[0]
        self.assertEqual(len(rows["systems"][0]["links"]), 3)
        stats = battle_views.battle_stats(
            self.campaign, battle_views.BattleFilters()
        )
        pre_start = seeded.filter(
            third_party=False, started_at__lt=self.campaign.start_at
        )
        self.assertEqual(stats["undisclosed_battles"], pre_start.count())
        self.assertEqual(
            stats["undisclosed_isk_ours"],
            sum(battle.isk_ours for battle in pre_start),
        )

    def test_reset_replaces_only_the_seeded_battles(self):
        kept = CampaignBattle.objects.create(campaign=self.campaign)
        self._seed()
        self._seed("--reset")
        self.assertEqual(
            CampaignBattle.objects.filter(campaign=self.campaign).count(), 6
        )
        self.assertTrue(CampaignBattle.objects.filter(id=kept.id).exists())

    def test_needs_the_campaign(self):
        with self.assertRaises(CommandError):
            call_command(
                "seed_campaign_battles", "--slug", "missing", stdout=StringIO()
            )

    @override_settings(DEBUG=False)
    def test_refuses_without_debug(self):
        with self.assertRaises(CommandError):
            self._seed()
        self.assertFalse(
            CampaignBattle.objects.filter(campaign=self.campaign).exists()
        )
        self._seed("--allow-non-debug")
        self.assertTrue(
            CampaignBattle.objects.filter(campaign=self.campaign).exists()
        )
