"""The Overview's structure losses and active pilots (services/theatre.py)."""

from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import timezone

from campaigns.models import (
    CampaignParty,
    CampaignSideKillmail,
    PartyKind,
    PartySide,
    SideOutcome,
)
from campaigns.services import battles, theatre
from campaigns.services.attribution import attribute_feed_killmail
from campaigns.tests.helpers import KAMELA, make_campaign
from feed.models import FeedKillmail

ALLY = 99012464
ENEMY = 1988009451
ENEMY_CORP = 98000001
BRAVE = 99003214
FORTIZAR = 35833
RIFTER = 587


def _feed_mail(killmail_id, victim, attackers, *, days=0, isk=1_000_000):
    moment = timezone.now() - timedelta(days=days, minutes=5)
    return FeedKillmail.objects.create(
        killmail_id=killmail_id,
        hash="h",
        killmail_time=moment,
        solar_system_id=KAMELA,
        raw_killmail={
            "killmail_id": killmail_id,
            "killmail_time": moment.isoformat(),
            "solar_system_id": KAMELA,
            "victim": victim,
            "attackers": attackers,
        },
        zkb_meta={"totalValue": isk},
    )


class TheatreTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.campaign = make_campaign(slug="war", short_code="WAR")
        self.parties = {}
        for kind, entity, side, name in (
            (PartyKind.ALLIANCE, ALLY, PartySide.ALLY, "C A M E L O T"),
            (PartyKind.ALLIANCE, ENEMY, PartySide.ENEMY, "CVA"),
            (PartyKind.ALLIANCE, BRAVE, PartySide.THIRD_PARTY, "Brave"),
        ):
            self.parties[entity] = CampaignParty.objects.create(
                campaign=self.campaign,
                kind=kind,
                side=side,
                alliance_id=entity,
                name=name,
            )

    def test_score_keeps_each_pilots_affiliation_once(self):
        raw = {
            "victim": {
                "character_id": 2,
                "corporation_id": 20,
                "alliance_id": ENEMY,
                "ship_type_id": RIFTER,
            },
            "attackers": [
                {"character_id": 1, "corporation_id": 10, "alliance_id": ALLY},
                {"character_id": 1, "corporation_id": 10, "alliance_id": ALLY},
                {"corporation_id": 1000125},
            ],
        }
        fields = battles.score(raw, battles.Sides(self.campaign))
        self.assertEqual(
            fields["pilots"], [[1, 10, ALLY, 0], [2, 20, ENEMY, 0]]
        )
        self.assertEqual(fields["victim_ship_type_id"], RIFTER)
        self.assertFalse(fields["is_structure"])

    def test_structure_losses_say_who_killed_them(self):
        structure = {"corporation_id": 20, "alliance_id": ENEMY}
        attribute_feed_killmail(
            _feed_mail(
                1,
                {**structure, "ship_type_id": FORTIZAR},
                [{"character_id": 1, "alliance_id": ALLY}],
                isk=13_000_000_000,
            )
        )
        attribute_feed_killmail(
            _feed_mail(
                2,
                {**structure, "ship_type_id": 47513},  # 'Draccous' Fortizar
                [{"character_id": 3, "alliance_id": BRAVE}],
            )
        )
        # Not a structure, and a structure of ours: neither is listed.
        attribute_feed_killmail(
            _feed_mail(
                3,
                {"character_id": 4, "alliance_id": ENEMY, "ship_type_id": 587},
                [{"character_id": 1, "alliance_id": ALLY}],
            )
        )
        attribute_feed_killmail(
            _feed_mail(
                4,
                {"alliance_id": ALLY, "ship_type_id": FORTIZAR},
                [{"character_id": 2, "alliance_id": ENEMY}],
            )
        )
        rows = theatre.structure_losses(self.campaign, limit=5)
        self.assertEqual(
            [(row["killmail_id"], row["killed_by"]) for row in rows],
            [(2, "third_party"), (1, "us")],
        )
        self.assertEqual(rows[1]["isk_value"], 13_000_000_000)
        self.assertEqual(
            rows[1]["zkillboard_url"], "https://zkillboard.com/kill/1/"
        )

    def _side_mail(self, killmail_id, pilots, *, days=0):
        CampaignSideKillmail.objects.create(
            campaign=self.campaign,
            killmail_id=killmail_id,
            killmail_time=timezone.now() - timedelta(days=days),
            solar_system_id=KAMELA,
            outcome=SideOutcome.DESTROYED,
            pilots=pilots,
        )

    def test_active_pilots_count_each_pilot_once_per_party_and_side(self):
        CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.CORPORATION,
            side=PartySide.ENEMY,
            corporation_id=ENEMY_CORP,
            name="A corp in CVA",
        )
        self._side_mail(1, [[1, 10, ALLY, 0], [2, 20, ENEMY, 0]])
        self._side_mail(
            2, [[1, 10, ALLY, 0], [3, ENEMY_CORP, ENEMY, 0], [4, 40, 7, 0]]
        )
        self._side_mail(3, [[5, 50, BRAVE, 0]])
        # Older than the window.
        self._side_mail(4, [[6, 60, ALLY, 0]], days=31)

        counts = theatre.compute_active_pilots(self.campaign)

        self.assertEqual(
            counts["sides"], {"ally": 1, "enemy": 2, "third_party": 1}
        )
        by_party = {
            row["party_id"]: row["pilots"] for row in counts["parties"]
        }
        # The corporation party is more specific than its alliance.
        corp = CampaignParty.objects.get(corporation_id=ENEMY_CORP)
        self.assertEqual(by_party[corp.id], 1)
        self.assertEqual(by_party[self.parties[ENEMY].id], 1)
        self.assertEqual(by_party[self.parties[ALLY].id], 1)
        self.assertEqual(by_party[self.parties[BRAVE].id], 1)

    def test_endpoints(self):
        client = Client()
        response = client.get("/api/campaigns/war/structure-losses")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

        self._side_mail(1, [[1, 10, ALLY, 0]])
        # Eager Celery fills the cache while the request queues it.
        response = client.get("/api/campaigns/war/active-pilots")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["ready"])
        self.assertEqual(body["sides"]["ally"], 1)
        self.assertEqual(body["days"], 30)

    def _structure_loss(self, killmail_id, minutes):
        CampaignSideKillmail.objects.create(
            campaign=self.campaign,
            killmail_id=killmail_id,
            killmail_time=timezone.now() - timedelta(minutes=minutes),
            solar_system_id=KAMELA,
            outcome=SideOutcome.DESTROYED,
            is_structure=True,
            victim_side=PartySide.ENEMY,
            victim_ship_type_id=FORTIZAR,
            victim_alliance_id=ENEMY,
        )

    def test_structure_losses_page_with_offset(self):
        # 30 losses, newest first: killmail 1 is the newest.
        for killmail_id in range(1, 31):
            self._structure_loss(killmail_id, minutes=killmail_id)
        client = Client()
        path = "/api/campaigns/war/structure-losses"

        first = client.get(path, {"limit": 25}).json()
        self.assertEqual(
            [row["killmail_id"] for row in first], list(range(1, 26))
        )
        rest = client.get(path, {"limit": 25, "offset": 25}).json()
        self.assertEqual(
            [row["killmail_id"] for row in rest], list(range(26, 31))
        )
        self.assertEqual(
            client.get(path, {"limit": 25, "offset": 30}).json(), []
        )
        # A page is at most 25, and a negative offset reads as the start.
        self.assertEqual(len(client.get(path, {"limit": 99}).json()), 25)
        self.assertEqual(
            client.get(path, {"limit": 1, "offset": -5}).json()[0][
                "killmail_id"
            ],
            1,
        )

    def test_undisclosed_campaign_is_refused_to_outsiders(self):
        self.campaign.undisclosed = True
        self.campaign.save(update_fields=["undisclosed"])
        client = Client()
        for path in ("structure-losses", "active-pilots"):
            response = client.get(f"/api/campaigns/war/{path}")
            self.assertIn(response.status_code, (403, 404), path)

    def test_active_pilots_not_ready_until_counted(self):
        with mock.patch.object(
            theatre.ACTIVE_PILOTS, "enqueue", lambda **params: None
        ):
            response = Client().get("/api/campaigns/war/active-pilots")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["ready"])
