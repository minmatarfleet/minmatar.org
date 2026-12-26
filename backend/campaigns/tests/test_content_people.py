"""The Overview's news (attach, detach, pin) and the People tab."""

from django.contrib.auth.models import User
from django.test import Client, TestCase

from campaigns.models import CampaignRole, CampaignRoleKind, CampaignRoleMember
from campaigns.tests.helpers import (
    auth_headers,
    make_pilot,
    grant,
    make_campaign,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncPilotFeaturesCommand,
)
from groups.models import PilotFeature
from posts.models import EvePost
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

BASE = "/api/campaigns/test-push"


def _post(user, title, state="published", campaign=None):
    return EvePost.objects.create(
        title=title,
        slug=title.lower().replace(" ", "-"),
        seo_description=title,
        content=title,
        state=state,
        user=user,
        campaign=campaign,
    )


class CampaignContentTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign()
        self.author = User.objects.create(username="author")
        self.manager = User.objects.create(username="director")
        grant(self.manager, "view_campaign", "change_campaign")
        self.member = User.objects.create(username="member")
        grant(self.member, "view_campaign")
        self.creator = User.objects.create(username="creator")
        grant(self.creator, "view_campaign")

        tribe = Tribe.objects.create(
            name="Pulse", slug="pulse", chief=self.manager
        )
        thinkspeak = TribeGroup.objects.create(
            tribe=tribe, name="Thinkspeak", code="pulse.thinkspeak"
        )
        SyncPilotFeaturesCommand().handle()
        PilotFeature.objects.get(code="campaigns.content").tribe_groups.set(
            [thinkspeak]
        )
        TribeGroupMembership.objects.create(
            user=self.creator,
            tribe_group=thinkspeak,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        clear_feature_cache()

    def test_thinkspeak_attaches_and_pins(self):
        post = _post(self.author, "Fall of B-WPLZ")
        response = self.client.post(
            f"{BASE}/content",
            {"post_id": post.id},
            content_type="application/json",
            **auth_headers(self.creator),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["post_id"] for row in response.json()["attached"]], [post.id]
        )
        post.refresh_from_db()
        self.assertEqual(post.campaign_id, self.campaign.id)

        response = self.client.put(
            f"{BASE}/content/pin",
            {"post_id": post.id},
            content_type="application/json",
            **auth_headers(self.creator),
        )
        self.assertEqual(response.json()["pinned_post_id"], post.id)
        detail = self.client.get(BASE, **auth_headers(self.creator)).json()
        self.assertEqual(detail["pinned_post_id"], post.id)
        self.assertTrue(detail["can_manage_content"])

    def test_member_without_feature_is_refused(self):
        post = _post(self.author, "Not mine to attach")
        response = self.client.post(
            f"{BASE}/content",
            {"post_id": post.id},
            content_type="application/json",
            **auth_headers(self.member),
        )
        self.assertEqual(response.status_code, 403)
        detail = self.client.get(BASE, **auth_headers(self.member)).json()
        self.assertFalse(detail["can_manage_content"])

    def test_thinkspeak_cannot_curate_hidden_campaigns(self):
        """A draft or undisclosed campaign is 404 to a curator who is not
        its manager, so attaching never puts its slug on a public post."""
        for field, value in (
            ("status", "draft"),
            ("undisclosed", True),
        ):
            setattr(self.campaign, field, value)
            self.campaign.save()
            response = self.client.get(
                f"{BASE}/content", **auth_headers(self.creator)
            )
            self.assertEqual(response.status_code, 404, field)
            response = self.client.get(
                f"{BASE}/content", **auth_headers(self.manager)
            )
            self.assertEqual(response.status_code, 200, field)
            self.campaign.refresh_from_db()
            self.campaign.status = "active"
            self.campaign.undisclosed = False
            self.campaign.save()

    def test_attached_hides_posts_the_curator_cannot_read(self):
        hidden = _post(self.author, "Group eyes only", campaign=self.campaign)
        hidden.members_only = True
        hidden.save(update_fields=["members_only"])
        shown = _post(self.author, "Published", campaign=self.campaign)
        response = self.client.get(
            f"{BASE}/content", **auth_headers(self.creator)
        )
        self.assertEqual(
            [row["post_id"] for row in response.json()["attached"]],
            [shown.id],
        )

    def test_drafts_and_other_campaigns_cannot_be_attached(self):
        draft = _post(self.author, "Draft piece", state="draft")
        other = make_campaign(slug="other-push", short_code="OTH")
        taken = _post(self.author, "Elsewhere", campaign=other)
        for post in (draft, taken):
            response = self.client.post(
                f"{BASE}/content",
                {"post_id": post.id},
                content_type="application/json",
                **auth_headers(self.manager),
            )
            self.assertEqual(response.status_code, 400)

    def test_pin_needs_an_attached_post_and_detach_unpins(self):
        loose = _post(self.author, "Loose post")
        response = self.client.put(
            f"{BASE}/content/pin",
            {"post_id": loose.id},
            content_type="application/json",
            **auth_headers(self.manager),
        )
        self.assertEqual(response.status_code, 400)

        attached = _post(self.author, "Attached post", campaign=self.campaign)
        self.client.put(
            f"{BASE}/content/pin",
            {"post_id": attached.id},
            content_type="application/json",
            **auth_headers(self.manager),
        )
        response = self.client.delete(
            f"{BASE}/content/{attached.id}", **auth_headers(self.manager)
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["pinned_post_id"])
        attached.refresh_from_db()
        self.assertIsNone(attached.campaign_id)

    def test_candidates_are_unattached_published_posts(self):
        free = _post(self.author, "Free post")
        _post(self.author, "Draft post", state="draft")
        _post(self.author, "Already here", campaign=self.campaign)
        response = self.client.get(
            f"{BASE}/content", **auth_headers(self.manager)
        )
        self.assertEqual(
            [row["post_id"] for row in response.json()["candidates"]],
            [free.id],
        )

    def test_members_only_group_posts_stay_hidden(self):
        hidden = _post(self.author, "Group eyes only")
        hidden.members_only = True
        hidden.save(update_fields=["members_only"])
        response = self.client.get(
            f"{BASE}/content", **auth_headers(self.creator)
        )
        self.assertNotIn(
            hidden.id,
            [row["post_id"] for row in response.json()["candidates"]],
        )
        response = self.client.post(
            f"{BASE}/content",
            {"post_id": hidden.id},
            content_type="application/json",
            **auth_headers(self.creator),
        )
        self.assertEqual(response.status_code, 400)


class CampaignPeopleTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign()
        for kind, name in (
            (CampaignRoleKind.COORDINATOR, "Coord Pilot"),
            (CampaignRoleKind.FC, "Fleet Boss"),
            (CampaignRoleKind.DIPLOMAT, "Smooth Talker"),
        ):
            role = CampaignRole.objects.create(
                campaign=self.campaign, kind=kind
            )
            CampaignRoleMember.objects.create(
                role=role,
                source=CampaignRoleMember.Source.SITE,
                character_id=hash(name) % 10_000_000,
                character_name=name,
                alliance_name="Minmatar Fleet Alliance",
            )
        self.outsider = User.objects.create(username="outsider")
        grant(self.outsider, "view_campaign")

    def _kinds(self, user):
        response = self.client.get(f"{BASE}/people", **auth_headers(user))
        self.assertEqual(response.status_code, 200)
        body = response.json()
        return body["is_member"], {
            group["kind"]: [p["character_name"] for p in group["people"]]
            for group in body["groups"]
        }

    def test_non_members_only_see_diplomats(self):
        member, groups = self._kinds(self.outsider)
        self.assertFalse(member)
        self.assertEqual(groups, {"diplomat": ["Smooth Talker"]})

    def test_alliance_pilots_see_coordinators_and_fcs(self):
        pilot, _ = make_pilot("pilot", 9_100_001)
        grant(pilot, "view_campaign")
        member, groups = self._kinds(pilot)
        self.assertTrue(member)
        self.assertEqual(groups["coordinator"], ["Coord Pilot"])
        self.assertEqual(groups["fc"], ["Fleet Boss"])
        self.assertEqual(groups["diplomat"], ["Smooth Talker"])
