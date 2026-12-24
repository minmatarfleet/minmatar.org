"""A campaign battle's /brs report (services/battle_report_link.py): made
from the battle's systems and time on first open, with its sides named from
the campaign's parties."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.db.models import signals
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from battlereports.models import BattleReport, BattleReportStatus
from battlereports.tests.test_battle_reports import member
from campaigns.models import (
    CampaignBattle,
    CampaignParty,
    PartyKind,
    PartySide,
)
from campaigns.services import battle_report_link, battle_views
from campaigns.services.disclosure import GENERIC_NAME
from campaigns.tests.helpers import KAMELA, KOURMONEN, make_campaign
from campaigns.tests.test_battles import ALLY, ENEMY, GOONS
from eveuniverse.models import EveConstellation, EveRegion, EveSolarSystem

BASE = "/api/campaigns/war/battles"
FLEET, BUILD = 99011978, 99012009
ENEMY_FRIEND = 99010240
LINKNET, ESCALATE = 99011416, 99009758
INITIATIVE = 1900696668


def row(killmail_id, victim, attackers):
    """``victim`` and each attacker are (character, alliance)."""
    return {
        "id": killmail_id,
        "t": "2026-12-13T16:44:00Z",
        "system": KAMELA,
        "ship": 587,
        "isk": 100,
        "pod": False,
        "n": len(attackers),
        "victim": {
            "character": victim[0],
            "corporation": 98000001,
            "alliance": victim[1],
        },
        "attackers": [
            [c, 98000002, a, 587, 10, i == 0]
            for i, (c, a) in enumerate(attackers)
        ],
    }


def pilots(alliance, first, count):
    return [(first + n, alliance) for n in range(count)]


def parties(campaign):
    for alliance_id, side in (
        (FLEET, PartySide.ALLY),
        (ALLY, PartySide.ALLY),
        (ENEMY, PartySide.ENEMY),
        (ENEMY_FRIEND, PartySide.ENEMY),
        (GOONS, PartySide.THIRD_PARTY),
    ):
        CampaignParty.objects.create(
            campaign=campaign,
            kind=PartyKind.ALLIANCE,
            side=side,
            alliance_id=alliance_id,
            name=str(alliance_id),
        )


GROUP_NAMES = {
    "groups": {
        str(FLEET): "Minmatar Fleet Alliance",
        str(ENEMY): "Curatores Veritatis Alliance",
        str(ENEMY_FRIEND): "The Curatores Veritatis Auxiliary",
        str(LINKNET): "LinkNet",
        str(ESCALATE): "Escalate.",
        str(INITIATIVE): "The Initiative.",
    }
}


def seed_systems(*system_ids):
    region = EveRegion.objects.create(id=10000030, name="Heimatar")
    constellation = EveConstellation.objects.create(
        id=20000300, name="C", eve_region=region
    )
    for system_id in system_ids:
        EveSolarSystem.objects.create(
            id=system_id,
            name=f"System-{system_id}",
            eve_constellation=constellation,
            security_status=0.1,
        )


class SourcesTests(TestCase):
    def test_systems_and_time_become_six_hour_fights(self):
        seed_systems(KAMELA, KOURMONEN)
        start = timezone.now() - timedelta(hours=20)
        battle = CampaignBattle(
            started_at=start,
            ended_at=start + timedelta(hours=7),
            system_ids=[KAMELA, KOURMONEN],
            solar_system_id=KAMELA,
        )
        fights = battle_report_link.report_sources(battle)["fights"]
        self.assertEqual(len(fights), 2)
        self.assertEqual(fights[0]["systems"], [KAMELA, KOURMONEN])
        self.assertEqual(
            fights[0]["start"],
            (start - battle_report_link.PADDING).isoformat(),
        )
        self.assertEqual(fights[0]["end"], fights[1]["start"])
        self.assertEqual(
            fights[1]["end"],
            (
                start + timedelta(hours=7) + battle_report_link.PADDING
            ).isoformat(),
        )

    def test_keeps_within_the_reports_system_caps(self):
        seed_systems(*range(30000001, 30000008))
        start = timezone.now() - timedelta(days=2)
        battle = CampaignBattle(
            started_at=start,
            ended_at=start + timedelta(hours=20),
            system_ids=list(range(30000001, 30000008)),
        )
        fights = battle_report_link.report_sources(battle)["fights"]
        self.assertEqual(len(fights[0]["systems"]), 5)
        self.assertLessEqual(sum(len(f["systems"]) for f in fights), 10)


class CampaignSidesTests(TestCase):
    def setUp(self):
        super().setUp()
        self.campaign = make_campaign(slug="war", short_code="WAR")
        parties(self.campaign)

    def battle(self, npsi=False):
        return CampaignBattle.objects.create(
            campaign=self.campaign,
            started_at=timezone.now(),
            ended_at=timezone.now(),
            npsi=npsi,
        )

    def test_unlisted_groups_are_third_parties_never_ours(self):
        ours = pilots(FLEET, 1, 4) + pilots(BUILD, 10, 2)
        allies = pilots(ALLY, 20, 3)
        enemies = pilots(ENEMY, 30, 6) + pilots(ENEMY_FRIEND, 40, 2)
        # LinkNet shoots the enemy beside us, Escalate. shoots us.
        rows = [
            row(1, enemies[0], ours + allies + pilots(LINKNET, 50, 3)),
            row(2, ours[0], enemies + pilots(ESCALATE, 60, 2)),
            row(3, allies[0], enemies[:3]),
        ]
        sides = battle_report_link.campaign_sides(
            rows, GROUP_NAMES, self.battle()
        )
        self.assertEqual(
            [side["name"] for side in sides],
            [
                "Minmatar Fleet",
                "Allies",
                "Curatores Veritatis Alliance bloc",
                "LinkNet (third party)",
                "Escalate. (third party)",
            ],
        )
        self.assertEqual(set(sides[0]["groups"]), {FLEET, BUILD})
        self.assertEqual(sides[1]["groups"], [ALLY])
        self.assertEqual(set(sides[2]["groups"]), {ENEMY, ENEMY_FRIEND})

    def test_an_npsi_battle_names_the_fleet_we_flew_with(self):
        host = pilots(INITIATIVE, 70, 8)
        enemies = pilots(ENEMY, 30, 6)
        rows = [
            row(1, enemies[0], [(1, FLEET)] + host),
            row(2, host[0], enemies),
            row(3, host[1], pilots(LINKNET, 50, 2)),
        ]
        sides = battle_report_link.campaign_sides(
            rows, GROUP_NAMES, self.battle(npsi=True)
        )
        names = [side["name"] for side in sides]
        self.assertEqual(
            names[:3],
            [
                "Minmatar Fleet",
                "The Initiative. (NPSI)",
                "Curatores Veritatis Alliance",
            ],
        )
        self.assertEqual(sides[1]["groups"], [INITIATIVE])


@patch("fleets.helpers.fights.collect.resolve_entity_names", dict)
class OpenReportApiTests(TestCase):
    def setUp(self):
        super().setUp()
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        self.campaign = make_campaign(slug="war", short_code="WAR")
        parties(self.campaign)
        seed_systems(KAMELA)
        start = timezone.now() - timedelta(hours=3)
        self.battle = CampaignBattle.objects.create(
            campaign=self.campaign,
            started_at=start,
            ended_at=start + timedelta(minutes=40),
            solar_system_id=KAMELA,
            system_ids=[KAMELA],
        )
        self.client = Client()
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}

    def open(self):
        with patch("battlereports.tasks.build_battle_report.delay") as delay:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    f"{BASE}/{self.battle.id}/report", **self.auth
                )
        return response, delay

    def test_first_open_makes_the_report_and_later_opens_reuse_it(self):
        member(self.user)
        response, delay = self.open()
        self.assertEqual(response.status_code, 201, response.content)
        slug = response.json()["slug"]
        self.assertEqual(response.json()["status"], BattleReportStatus.PENDING)
        report = BattleReport.objects.get(slug=slug)
        delay.assert_called_once_with(report.id)
        self.assertEqual(report.sources["fights"][0]["systems"], [KAMELA])
        self.assertIsNone(report.created_by)

        again, delay = self.open()
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["slug"], slug)
        delay.assert_not_called()

        self.battle.refresh_from_db()
        listed = battle_views.battle_rows_for(
            [self.battle], self.campaign, self.user
        )
        self.assertEqual(listed[0]["battle_report_slug"], slug)

    def listed_titles(self, q=""):
        BattleReport.objects.update(status=BattleReportStatus.READY)
        response = Client().get("/api/brs", {"q": q}, **self.auth)
        self.assertEqual(response.status_code, 200, response.content)
        return [report["title"] for report in response.json()]

    def test_report_title_follows_disclosure_when_made(self):
        member(self.user)
        self.campaign.undisclosed = True
        self.campaign.save()
        battle_report_link.open_report(self.battle)
        generic = f"{GENERIC_NAME} · System-{KAMELA}"
        self.assertEqual(self.listed_titles(), [generic])
        self.assertEqual(self.listed_titles(self.campaign.name), [])

        self.campaign.undisclosed = False
        self.campaign.save()
        self.assertEqual(
            self.listed_titles(), [f"{self.campaign.name} · System-{KAMELA}"]
        )

    def test_report_title_follows_disclosure_when_it_changes(self):
        member(self.user)
        report, _ = battle_report_link.open_report(self.battle)
        named = f"{self.campaign.name} · System-{KAMELA}"
        self.assertEqual(self.listed_titles(), [named])

        BattleReport.objects.filter(id=report.id).update(title="Staff title")
        self.campaign.undisclosed = True
        self.campaign.save(update_fields=["undisclosed"])
        self.assertEqual(
            self.listed_titles(), [f"{GENERIC_NAME} · System-{KAMELA}"]
        )

    def test_staff_title_stays_on_other_saves_and_on_disclosing(self):
        member(self.user)
        self.campaign.undisclosed = True
        self.campaign.save()
        report, _ = battle_report_link.open_report(self.battle)
        BattleReport.objects.filter(id=report.id).update(title="Staff title")
        self.campaign.save()
        self.assertEqual(self.listed_titles(), ["Staff title"])
        self.campaign.undisclosed = False
        self.campaign.save()
        self.assertEqual(self.listed_titles(), ["Staff title"])

    def test_making_one_takes_the_battle_report_feature(self):
        response, delay = self.open()
        self.assertEqual(response.status_code, 403)
        delay.assert_not_called()
        self.assertFalse(BattleReport.objects.exists())

    def test_anyone_on_the_tab_opens_one_that_exists(self):
        report = BattleReport.objects.create(status=BattleReportStatus.READY)
        self.battle.battle_report = report
        self.battle.save()
        response, _ = self.open()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["slug"], report.slug)

    def test_a_battle_still_going_waits(self):
        member(self.user)
        self.battle.ended_at = timezone.now() - timedelta(minutes=5)
        self.battle.save()
        response, delay = self.open()
        self.assertEqual(response.status_code, 400)
        self.assertIn("still going", response.json()["detail"])
        delay.assert_not_called()

    def test_past_the_reports_reach_is_refused(self):
        member(self.user)
        self.battle.started_at = timezone.now() - timedelta(days=100)
        self.battle.ended_at = self.battle.started_at + timedelta(hours=1)
        self.battle.save()
        response, _ = self.open()
        self.assertEqual(response.status_code, 400)
        self.assertIn("90 days", response.json()["detail"])
        self.assertFalse(BattleReport.objects.exists())

    def test_campaign_reports_build_a_few_at_a_time(self):
        member(self.user)
        for _ in range(battle_report_link.MAX_BUILDING):
            report = BattleReport.objects.create(
                status=BattleReportStatus.PENDING
            )
            CampaignBattle.objects.create(
                campaign=self.campaign,
                started_at=self.battle.started_at,
                ended_at=self.battle.ended_at,
                battle_report=report,
            )
        response, delay = self.open()
        self.assertEqual(response.status_code, 429)
        delay.assert_not_called()

    def test_another_campaigns_battle_is_not_found(self):
        member(self.user)
        other = make_campaign(slug="other", short_code="OTH")
        self.battle.campaign = other
        self.battle.save()
        response, _ = self.open()
        self.assertEqual(response.status_code, 404)

    def test_the_build_names_the_sides_once(self):
        member(self.user)
        self.open()
        report = BattleReport.objects.get()
        report.killmails = [
            row(1, (30, ENEMY), [(1, FLEET), (2, FLEET)]),
            row(2, (1, FLEET), [(30, ENEMY), (31, ENEMY)]),
        ]
        report.names = GROUP_NAMES
        report.status = BattleReportStatus.READY
        report.save()
        self.assertTrue(battle_report_link.name_sides(report))
        report.refresh_from_db()
        self.assertEqual(
            [side["name"] for side in report.sides],
            ["Minmatar Fleet", "Curatores Veritatis Alliance"],
        )
        # A rebuild keeps the sides staff may have edited since.
        report.sides[0]["name"] = "Us"
        report.save()
        self.assertFalse(battle_report_link.name_sides(report))
        report.refresh_from_db()
        self.assertEqual(report.sides[0]["name"], "Us")


class NamingFailureTests(TestCase):
    def test_a_naming_error_leaves_the_report_built(self):
        # pylint: disable-next=import-outside-toplevel
        from battlereports.services import build

        report = BattleReport.objects.create(status=BattleReportStatus.READY)
        with patch(
            "campaigns.services.battle_report_link.name_sides",
            side_effect=RuntimeError("boom"),
        ), self.assertLogs("battlereports.services.build", "ERROR"):
            build.name_campaign_sides(report)
        report.refresh_from_db()
        self.assertEqual(report.status, BattleReportStatus.READY)
