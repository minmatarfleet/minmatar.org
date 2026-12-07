"""War totals by side, battles, and battle reports (services/battles.py)."""

from datetime import datetime, timedelta, timezone as dt_timezone
from unittest import mock

from django.contrib.auth.models import User
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from campaigns.models import (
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
):
    moment = (base or timezone.now() - timedelta(hours=1)) + timedelta(
        minutes=minutes
    )
    attackers = [
        {
            "character_id": 5000 + killmail_id * 10 + index,
            "alliance_id": alliance_id,
            "final_blow": index == 0,
        }
        for index, alliance_id in enumerate(attacker_alliances)
    ]
    raw = {
        "killmail_id": killmail_id,
        "killmail_time": moment.isoformat(),
        "solar_system_id": system,
        "victim": {
            "character_id": 9000 + killmail_id,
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

    def _fight(self, start_id, count, minutes_apart=5, offset=0):
        for index in range(count):
            attribute_feed_killmail(
                _killmail(
                    start_id + index,
                    victim_alliance=ENEMY if index % 2 else ALLY,
                    attacker_alliances=[ALLY] if index % 2 else [ENEMY],
                    minutes=offset + index * minutes_apart,
                    base=timezone.now() - timedelta(hours=6),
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
        self.assertEqual(battles.war_totals(self.campaign)["battles"], 2)

    def test_rebuild_is_stable_and_drops_small_fights(self):
        self._fight(1, 4)
        self._fight(100, 2, offset=120)
        battles.rebuild_feed_battles(self.campaign)
        battles.rebuild_feed_battles(self.campaign)
        self.assertEqual(
            list(
                CampaignBattle.objects.values_list(
                    "anchor_killmail_id", flat=True
                )
            ),
            [1],
        )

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

    def test_too_few_kills_once_other_systems_are_left_out(self):
        _one_constellation(KAMELA, KBP)
        self._fight(1, 2)
        self._record(
            70, system=KBP, victim=GOONS, attackers=[ENEMY], minutes=3
        )
        result = battles.rebuild_feed_battles(self.campaign)
        self.assertEqual(result["battles"], 0)
        self.assertFalse(CampaignBattle.objects.exists())

    def test_side_alliances_put_ours_first(self):
        sides = battles.side_alliances(self.campaign)
        self.assertEqual(
            sides["ally"][0].alliance_id, MINMATAR_FLEET_ALLIANCE_ID
        )
        self.assertEqual([p.alliance_id for p in sides["enemy"]], [ENEMY])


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
        self.assertIsNone(row.battle_id)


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

    def test_battle_links_brtools_once_per_system_at_its_busiest_hour(self):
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
                f"https://br.evetools.org/related/{XHQ}/202611301900",
                f"https://br.evetools.org/related/{KAMELA}/202611302000",
            ],
        )
        self.assertEqual(
            [link["solar_system_id"] for link in row["brtools_links"]],
            [XHQ, KAMELA],
        )
        self.assertEqual(row["brtools_url"], row["brtools_links"][0]["url"])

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
