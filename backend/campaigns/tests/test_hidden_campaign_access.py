"""A hidden campaign answers its unseen members like an unknown one, takes
attachments only from people who may see it, and gives role holders who were
shared none of the plan the same page anyone else gets."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone

from campaigns.helpers import resolve_attachable_campaign
from campaigns.models import CampaignCoordinator, CampaignStatus
from campaigns.tests.helpers import auth_headers, grant, make_campaign
from eveonline.models import EveCharacter
from structures.models import EveStructureTimer

BASE = "/api/campaigns"


class HiddenCampaignTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        now = timezone.now()
        self.campaign = make_campaign(
            slug="quiet-push",
            short_code="QP",
            name="Quiet Push",
            status=CampaignStatus.SCHEDULED,
            start_at=now + timedelta(days=3),
            end_at=now + timedelta(days=30),
            undisclosed=True,
        )
        self.member = User.objects.create(username="member")
        grant(self.member, "view_campaign")
        self.manager = User.objects.create(username="manager")
        grant(self.manager, "view_campaign", "change_campaign")

    def _get(self, slug, user):
        return self.client.get(
            f"{BASE}/{slug}/discord-links", **auth_headers(user)
        )

    def test_hidden_and_unknown_slugs_answer_alike(self):
        hidden = self._get(self.campaign.slug, self.member)
        unknown = self._get("no-such-campaign", self.member)
        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(hidden.status_code, unknown.status_code)

    def test_the_manager_still_finds_it(self):
        self.assertNotEqual(
            self._get(self.campaign.slug, self.manager).status_code, 404
        )

    def test_attaching_to_a_hidden_campaign_reads_as_unknown(self):
        hidden = resolve_attachable_campaign(self.campaign.id, self.member)
        unknown = resolve_attachable_campaign(999999, self.member)
        self.assertEqual(hidden[0], 400)
        self.assertEqual(
            hidden[1].detail.replace(str(self.campaign.id), "N"),
            unknown[1].detail.replace("999999", "N"),
        )
        self.assertEqual(
            resolve_attachable_campaign(self.campaign.id, self.manager),
            self.campaign,
        )

    def test_refusal_never_names_the_slug(self):
        self.campaign.status = CampaignStatus.COMPLETED
        self.campaign.save(update_fields=["status"])
        status, body = resolve_attachable_campaign(
            self.campaign.id, self.manager
        )
        self.assertEqual(status, 400)
        self.assertNotIn(self.campaign.slug, body.detail)

    def test_a_role_holder_with_nothing_shared_gets_the_public_page(self):
        pilot = User.objects.create(username="it-pilot")
        EveCharacter.objects.create(
            character_id=7001, character_name="IT Pilot", user=pilot
        )
        CampaignCoordinator.objects.create(
            campaign=self.campaign,
            character_id=7001,
            character_name="IT Pilot",
        )
        self.campaign.coordinator_scopes = []
        self.campaign.save(update_fields=["coordinator_scopes"])
        detail = self.client.get(
            f"{BASE}/{self.campaign.slug}", **auth_headers(pilot)
        ).json()
        self.assertEqual(detail.get("coordinator_scopes"), [])
        for held_back in ("systems", "structures", "fittings", "parties"):
            self.assertEqual(detail[held_back], [], held_back)
        self.assertEqual(detail["commander_order_text"], "")
        self.assertEqual(detail["totals"]["kills"], 0)


class TimerAttachTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign(slug="open-push", short_code="OP")
        self.manager = User.objects.create(username="manager")
        grant(self.manager, "view_campaign", "change_campaign")

    def test_a_timer_the_caller_cannot_see_is_not_found(self):
        stranger = User.objects.create(username="someone-else")
        timer = EveStructureTimer.objects.create(
            name="Their keepstar",
            type="keepstar",
            state="armor",
            timer=timezone.now() + timedelta(hours=5),
            system_name="Kamela",
            created_by=stranger,
        )
        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/structures/timers",
            {"timer_id": timer.id},
            content_type="application/json",
            **auth_headers(self.manager),
        )
        self.assertEqual(response.status_code, 404)
