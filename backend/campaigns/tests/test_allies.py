"""Allies: pilots of an alliance or corporation on a campaign's Ally side
read it as alliance members do, once it is disclosed."""

import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone

from campaigns.models import (
    CampaignParty,
    CampaignStatus,
    PartyKind,
    PartySide,
)
from campaigns.services import disclosure
from campaigns.tests.helpers import (
    KAMELA,
    auth_headers,
    grant,
    make_campaign,
)
from eveonline.models import EveCharacter
from feed.models import FeedMonitoredSystem

BASE = "/api/campaigns"
ALLY_ALLIANCE = 99000001
ALLY_CORPORATION = 98000001
ENEMY_ALLIANCE = 1988009451


class AllyAccessTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        now = timezone.now()
        self.campaign = make_campaign(
            slug="joint-push",
            short_code="JP",
            name="Joint Push",
            status=CampaignStatus.ACTIVE,
            start_at=now - timedelta(days=3),
            end_at=now + timedelta(days=30),
        )
        CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.ALLIANCE,
            side=PartySide.ALLY,
            alliance_id=ALLY_ALLIANCE,
            name="Friendly Alliance",
        )
        CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.ALLIANCE,
            side=PartySide.ENEMY,
            alliance_id=ENEMY_ALLIANCE,
            name="Enemy Alliance",
        )
        self.ally = self._pilot("ally", 7001, alliance_id=ALLY_ALLIANCE)
        self.enemy = self._pilot("enemy", 7002, alliance_id=ENEMY_ALLIANCE)
        self.stranger = self._pilot("stranger", 7003, alliance_id=99000999)

    def _pilot(self, name, character_id, alliance_id=None, corporation_id=1):
        user = User.objects.create(username=name)
        EveCharacter.objects.create(
            character_id=character_id,
            character_name=name.title(),
            corporation_id=corporation_id,
            alliance_id=alliance_id,
            user=user,
        )
        return user

    def _get(self, path, user):
        return self.client.get(f"{BASE}{path}", **auth_headers(user))

    def test_ally_alliance_pilot_reads_the_campaign(self):
        response = self._get(f"/{self.campaign.slug}", self.ally)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["name"], "Joint Push")
        self.assertTrue(body["viewer_ally"])
        self.assertEqual(body["viewer_role"], disclosure.MEMBER)

    def test_ally_reads_sub_resources(self):
        for path in ("week", "roster", "leaderboard", "killmails"):
            response = self._get(f"/{self.campaign.slug}/{path}", self.ally)
            self.assertEqual(response.status_code, 200, path)

    def test_ally_list_holds_only_their_campaign(self):
        make_campaign(
            slug="ours-only",
            short_code="OO",
            name="Ours Only",
            status=CampaignStatus.ACTIVE,
        )
        response = self._get("", self.ally)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["slug"] for row in response.json()], [self.campaign.slug]
        )

    def test_ally_corporation_pilot_reads_the_campaign(self):
        CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.CORPORATION,
            side=PartySide.ALLY,
            corporation_id=ALLY_CORPORATION,
            name="Friendly Corp",
        )
        pilot = self._pilot("corp-ally", 7004, corporation_id=ALLY_CORPORATION)
        response = self._get(f"/{self.campaign.slug}", pilot)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["viewer_ally"])

    def test_enemy_and_stranger_are_refused(self):
        for user in (self.enemy, self.stranger):
            # The detail answers anyone with the public name and dates only.
            response = self._get(f"/{self.campaign.slug}", user)
            self.assertEqual(response.status_code, 200, user.username)
            self.assertTrue(response.json()["redacted"], user.username)
            self.assertFalse(response.json()["viewer_ally"], user.username)
            response = self._get(f"/{self.campaign.slug}/roster", user)
            self.assertEqual(response.status_code, 403, user.username)
            self.assertEqual(self._get("", user).status_code, 403)

    def test_allied_faction_does_not_open_the_campaign(self):
        CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.FACTION,
            side=PartySide.ALLY,
            faction_id=500002,
            name="Minmatar Republic",
        )
        EveCharacter.objects.filter(user=self.stranger).update(
            faction_id=500002
        )
        response = self._get(f"/{self.campaign.slug}", self.stranger)
        self.assertTrue(response.json()["redacted"])
        self.assertFalse(response.json()["viewer_ally"])
        response = self._get(f"/{self.campaign.slug}/roster", self.stranger)
        self.assertEqual(response.status_code, 403)

    def test_undisclosed_campaign_is_hidden_from_allies(self):
        self.campaign.undisclosed = True
        self.campaign.save(update_fields=["undisclosed"])
        self.assertEqual(
            self._get(f"/{self.campaign.slug}", self.ally).status_code, 404
        )
        self.assertEqual(
            self._get(f"/{self.campaign.public_key}", self.ally).status_code,
            403,
        )
        self.assertEqual(self._get("", self.ally).status_code, 403)
        self.assertFalse(disclosure.is_ally(self.ally, self.campaign))

    def test_alliance_member_is_not_marked_ally(self):
        member = self._pilot("member", 7005, alliance_id=99011978)
        grant(member, "view_campaign")
        response = self._get(f"/{self.campaign.slug}", member)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["viewer_ally"])

    def test_ally_flag_is_off_for_a_member_whose_corp_is_also_allied(self):
        CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.CORPORATION,
            side=PartySide.ALLY,
            corporation_id=ALLY_CORPORATION,
            name="Friendly Corp",
        )
        member = self._pilot("both", 7006, corporation_id=ALLY_CORPORATION)
        grant(member, "view_campaign")
        response = self._get(f"/{self.campaign.slug}", member)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["viewer_ally"])

    def _add_timer(self, user, campaign_id):
        FeedMonitoredSystem.objects.update_or_create(
            solar_system_id=KAMELA,
            defaults={"name": "Kamela", "is_active": True},
        )
        return self.client.post(
            "/api/structures/timers",
            json.dumps(
                {
                    "selected_item_window": "",
                    "structure_name": "Mercenary Den",
                    "location": "Kamela",
                    "timer": (
                        timezone.now() + timedelta(hours=20)
                    ).isoformat(),
                    "corporation_name": "Enemy Corp",
                    "state": "armor",
                    "type": "mercenary_den",
                    "campaign_id": campaign_id,
                }
            ),
            content_type="application/json",
            **auth_headers(user),
        )

    def test_ally_adds_a_timer_to_the_campaign_without_a_role(self):
        response = self._add_timer(self.ally, self.campaign.id)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["campaign_id"], self.campaign.id)
        self.assertTrue(
            self._get(f"/{self.campaign.slug}", self.ally).json()[
                "can_add_timer"
            ]
        )

    def test_ally_cannot_add_a_timer_outside_the_campaign(self):
        self.assertEqual(self._add_timer(self.ally, None).status_code, 403)

    def test_stranger_cannot_add_a_timer(self):
        self.assertEqual(
            self._add_timer(self.stranger, self.campaign.id).status_code, 403
        )

    def test_unknown_system_is_refused_and_leaves_no_timer(self):
        from structures.models import (  # pylint: disable=C0415
            EveStructureTimer,
        )

        response = self.client.post(
            "/api/structures/timers",
            json.dumps(
                {
                    "selected_item_window": "",
                    "structure_name": "Mercenary Den",
                    "location": "Nowhere",
                    "timer": (
                        timezone.now() + timedelta(hours=20)
                    ).isoformat(),
                    "corporation_name": "Enemy Corp",
                    "state": "armor",
                    "type": "mercenary_den",
                    "campaign_id": self.campaign.id,
                }
            ),
            content_type="application/json",
            **auth_headers(self.ally),
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("unknown solar system", response.json()["detail"])
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_finished_campaign_takes_no_timer_from_an_ally(self):
        self.campaign.status = CampaignStatus.COMPLETED
        self.campaign.save(update_fields=["status"])
        self.assertEqual(
            self._add_timer(self.ally, self.campaign.id).status_code, 403
        )
