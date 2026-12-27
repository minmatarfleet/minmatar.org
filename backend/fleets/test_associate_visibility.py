"""Without fleets.view_alliance (associates), a pilot sees only the fleets
of their own tribe groups (docs/tribes/tribe-publishing.md)."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.db import connection
from django.db.models import signals
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

import factory

from app.testing import make_token
from campaigns.models import (
    CampaignCoordinator,
    CampaignParty,
    PartySide,
)
from campaigns.tests.helpers import make_campaign
from capabilities.endpoints.get_roles import get_roles
from discord.models import DiscordGuild
from eveonline.models import EveCharacter, EveCorporation, EvePlayer
from feed.models import FeedEvent, FeedEventFleetLink
from fleets.helpers.visibility import (
    limited_to_own_groups,
    outside_own_groups,
    visible_fleets_q,
)
from fleets.helpers.voice_options import clear_voice_options
from fleets.models import (
    EveFleetAudience,
    EveFleet,
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetInvite,
    EveFleetInviteWave,
    EveFleetMiningSegment,
)
from fleets.test_fleet_results_srp import row
from fleets.test_group_fleets import GroupFleetTestBase
from fleets.test_group_fleets import setUpModule, tearDownModule
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import AffiliationType, PilotFeature, UserAffiliation
from srp.endpoints.resolve.post_resolve_killmail import (
    resolve_killmail_for_srp,
)
from tribes.models import TribeGroupCorporationFollow
from tribes.tests.publishing_fixtures import (
    add_member,
    associates,
    make_tribe_group,
    make_user,
)

__all__ = ["setUpModule", "tearDownModule"]


class AssociateVisibilityTests(GroupFleetTestBase):
    def setUp(self):
        super().setUp()
        affiliations = {}
        with factory.django.mute_signals(signals.post_save):
            for priority, name in enumerate(
                ("Alliance", "Militia", "Associate")
            ):
                affiliations[name] = AffiliationType.objects.create(
                    name=name,
                    group=Group.objects.create(name=name),
                    priority=priority,
                )
        SyncCommand().handle()
        self.associate = make_user("associate")
        add_member(self.group, self.associate)
        self.lone = make_user("lone_associate")
        self.line = make_user("line_pilot")
        self.militia = make_user("militia_pilot")
        for user, name in (
            (self.associate, "Associate"),
            (self.lone, "Associate"),
            (self.line, "Alliance"),
            (self.militia, "Militia"),
        ):
            self.affiliate(user, affiliations[name])
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        # The voice options live for the whole process and expire after a
        # minute: ones an earlier test loaded could expire between a warm-up
        # and the counted request, adding 2 queries to the count (#3649).
        clear_voice_options()
        self.addCleanup(clear_voice_options)
        self.other_group = make_tribe_group(
            "Titans",
            "capitals.titans",
            role_id=None,
            allow_open_fleets=True,
        )

    def affiliate(self, user, affiliation):
        with factory.django.mute_signals(signals.post_save):
            UserAffiliation.objects.create(user=user, affiliation=affiliation)

    def listed(self, user) -> set[int]:
        response = self.call("get", "/v3?fleet_filter=upcoming", user)
        self.assertEqual(response.status_code, 200, response.content)
        return {fleet["id"] for fleet in response.json()}

    def status(self, user, fleet, suffix="") -> int:
        return self.call("get", f"/{fleet.id}{suffix}", user).status_code

    def assert_visible(self, user, fleet):
        self.assertIn(fleet.id, self.listed(user))
        self.assertEqual(self.status(user, fleet), 200)

    def assert_hidden(self, user, fleet):
        self.assertNotIn(fleet.id, self.listed(user))
        self.assertEqual(self.status(user, fleet), 404)

    def test_own_group_fleet_is_visible(self):
        self.assert_visible(self.associate, self.group_fleet())

    def test_own_fleet_is_visible(self):
        fleet = self.alliance_fleet(created_by=self.associate)
        self.assert_visible(self.associate, fleet)

    def test_alliance_fleet_is_hidden(self):
        self.assert_hidden(self.associate, self.alliance_fleet())

    def test_another_groups_open_fleet_is_hidden(self):
        fleet = self.group_fleet(
            host_group=self.other_group, open_to_alliance=True
        )
        self.assert_hidden(self.associate, fleet)

    def test_another_groups_members_only_fleet_is_not_named(self):
        fleet = self.group_fleet(host_group=self.other_group)
        self.assert_hidden(self.associate, fleet)

    def test_associate_in_no_group_sees_nothing(self):
        self.group_fleet(open_to_alliance=True)
        self.alliance_fleet()
        self.assertEqual(self.listed(self.lone), set())

    def test_invited_private_fleet_opens(self):
        fleet = self.alliance_fleet(invite_only=True)
        wave = EveFleetInviteWave.objects.create(eve_fleet=fleet, number=1)
        EveFleetInvite.objects.create(
            eve_fleet=fleet,
            wave=wave,
            user=self.associate,
            answer=EveFleetInvite.ANSWER_IN,
            answered_at=timezone.now(),
        )
        self.assert_visible(self.associate, fleet)

    def test_invite_to_a_normal_fleet_opens_it(self):
        fleet = self.alliance_fleet()
        wave = EveFleetInviteWave.objects.create(eve_fleet=fleet, number=1)
        EveFleetInvite.objects.create(
            eve_fleet=fleet, wave=wave, user=self.associate
        )
        self.assert_visible(self.associate, fleet)

    def test_uninvited_private_fleet_of_own_group_is_not_listed(self):
        # The API refuses this combination; the list must not rely on that.
        fleet = self.group_fleet(invite_only=True)
        self.assertNotIn(fleet.id, self.listed(self.associate))

    def test_alliance_pilot_on_leave_is_not_limited(self):
        EvePlayer.objects.update_or_create(
            user=self.line, defaults={"community_status": "on_leave"}
        )
        clear_feature_cache()
        self.assertFalse(limited_to_own_groups(self.line))

    def test_srp_candidates_leave_out_hidden_fleets(self):
        own = self.group_fleet()
        self.alliance_fleet()
        details = SimpleNamespace(
            timestamp=own.start_time,
            killmail_id=1,
            victim_character=SimpleNamespace(
                character_id=1, character_name="Pilot", user_id=None
            ),
            ship=SimpleNamespace(id=1, name="Rifter"),
            solar_system_id=None,
            items=[],
        )
        module = "srp.endpoints.resolve.post_resolve_killmail"
        with (
            patch(f"{module}.require_feature", return_value=None),
            patch(
                f"{module}.require_current_srp_onboarding", return_value=None
            ),
            patch(f"{module}.killmail_details_or_error", return_value=details),
        ):
            response = resolve_killmail_for_srp(
                SimpleNamespace(user=self.associate),
                SimpleNamespace(external_killmail_link="", fleet_id=None),
            )
        self.assertEqual([f.id for f in response.candidate_fleets], [own.id])

    def test_a_fleet_they_flew_in_stays_visible(self):
        fleet = self.alliance_fleet()
        with factory.django.mute_signals(signals.post_save):
            character = EveCharacter.objects.create(
                character_id=990001,
                character_name="Flyer",
                user=self.associate,
            )
        instance = EveFleetInstance.objects.create(id=1, eve_fleet=fleet)
        EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character.character_id,
            character_name=character.character_name,
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=587,
            ship_name="Rifter",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            squad_id=1,
            wing_id=1,
        )
        # The upcoming list leaves out started fleets: check the list filter.
        listed = EveFleet.objects.filter(visible_fleets_q(self.associate))
        self.assertIn(fleet, listed)
        self.assertEqual(self.status(self.associate, fleet), 200)
        self.assert_hidden(self.lone, fleet)

    def test_sign_up_routes_of_a_hidden_fleet_are_404(self):
        fleet = self.alliance_fleet()
        self.assertEqual(self.status(self.associate, fleet, "/roles"), 404)
        response = self.call(
            "post",
            f"/{fleet.id}/role-volunteers",
            self.associate,
            {"character_id": 1, "role": "logi_anchor"},
        )
        self.assertEqual(response.status_code, 404)

    def test_metrics_leave_out_hidden_fleets(self):
        own = self.group_fleet(open_to_alliance=True)
        other = self.alliance_fleet()

        def listed(user):
            response = self.call("get", "/metrics", user)
            self.assertEqual(response.status_code, 200, response.content)
            return {row["fleet_id"] for row in response.json()}

        self.assertEqual(listed(self.associate), {own.id})
        self.assertEqual(listed(self.line), {own.id, other.id})

    def with_card(self, fleet):
        instance = EveFleetInstance.objects.create(
            id=7000000 + fleet.id, eve_fleet=fleet
        )
        event = FeedEvent.objects.create(
            kind=FeedEvent.Kind.FLEET_KILLS,
            occurred_at=timezone.now(),
            title="Fleet kills",
            payload={"killmails": [row(fleet.id, "kill", 3001, 644, 100)]},
            rollup_code="fleet_kills",
        )
        FeedEventFleetLink.objects.create(
            feed_event=event, fleet_instance_id=instance.id
        )
        return fleet

    def results(self, user, fleets):
        ids = ",".join(str(fleet.id) for fleet in fleets)
        response = self.call("get", f"/results?fleet_ids={ids}", user)
        self.assertEqual(response.status_code, 200, response.content)
        return {row["fleet_id"] for row in response.json()}

    def test_results_leave_out_hidden_fleets(self):
        own = self.with_card(self.group_fleet(open_to_alliance=True))
        other = self.with_card(self.alliance_fleet())

        self.assertEqual(self.results(self.associate, [own, other]), {own.id})
        self.assertEqual(
            self.results(self.line, [own, other]), {own.id, other.id}
        )

    def test_results_give_a_members_only_fleet_to_its_members_alone(self):
        members_only = self.with_card(self.group_fleet(open_to_alliance=False))

        for member in (self.member, self.associate):
            self.assertEqual(
                self.results(member, [members_only]), {members_only.id}
            )
        for outsider in (self.line, self.lone):
            self.assertEqual(self.results(outsider, [members_only]), set())

    def test_results_give_a_private_fleet_only_to_those_who_see_it(self):
        private = self.with_card(
            self.alliance_fleet(invite_only=True, created_by=self.member)
        )

        self.assertEqual(self.results(self.member, [private]), {private.id})
        for outsider in (self.line, self.associate, self.lone):
            self.assertEqual(self.results(outsider, [private]), set())

    def test_results_cost_a_limited_pilot_no_query_per_fleet(self):
        def mined(fleet):
            self.with_card(fleet)
            member = EveFleetInstanceMember.objects.create(
                eve_fleet_instance=EveFleetInstance.objects.get(
                    eve_fleet=fleet
                ),
                character_id=2001,
                character_name="Miner",
                ship_type_id=32880,
                ship_name="Venture",
                solar_system_id=30002097,
                solar_system_name="Dal",
                squad_id=1,
                wing_id=1,
            )
            EveFleetMiningSegment.objects.create(
                member=member,
                status=EveFleetMiningSegment.STATUS_CLOSED,
                started_at=timezone.now(),
                since_date=timezone.now().date(),
                start_totals={},
                latest_totals={"999999": 5},
            )
            return fleet

        def queries(fleets):
            with CaptureQueriesContext(connection) as context:
                self.results(self.associate, fleets)
            return len(context)

        fleets = [mined(self.group_fleet(open_to_alliance=True))]
        queries(fleets)  # fills the feature cache
        one = queries(fleets)
        fleets += [
            mined(self.group_fleet(open_to_alliance=True)),
            mined(self.alliance_fleet()),
            mined(self.alliance_fleet(created_by=self.associate)),
        ]
        self.assertEqual(queries(fleets), one)

    def test_campaign_fleets_tab_leaves_out_hidden_fleets(self):
        with factory.django.mute_signals(signals.post_save):
            campaign = make_campaign(visibility="public")
        own = self.group_fleet(campaign=campaign)
        other = self.alliance_fleet(campaign=campaign)

        def listed(user):
            response = Client().get(
                f"/api/campaigns/{campaign.slug}/fleets",
                HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
            )
            self.assertEqual(response.status_code, 200, response.content)
            return {row["id"] for row in response.json()}

        self.assertEqual(listed(self.associate), {own.id})
        self.assertEqual(listed(self.line), {own.id, other.id})

    def finished_fleet(self, fleet, instance_id, pilots):
        """A finished run of the fleet that brought this many Rifters."""
        with factory.django.mute_signals(signals.post_save):
            instance = EveFleetInstance.objects.create(
                id=instance_id,
                eve_fleet=fleet,
                end_time=timezone.now(),
            )
        EveFleetInstance.objects.filter(pk=instance.pk).update(
            start_time=timezone.now() - timedelta(days=1)
        )
        for number in range(pilots):
            EveFleetInstanceMember.objects.create(
                eve_fleet_instance=instance,
                character_id=instance_id * 100 + number,
                character_name=f"Pilot {number}",
                role="squad_member",
                role_name="Squad Member",
                ship_type_id=587,
                ship_name="Rifter",
                solar_system_id=30002537,
                solar_system_name="Amamake",
                squad_id=1,
                wing_id=1,
            )

    def test_role_guides_list_own_fleets_past_the_top_five(self):
        own = self.group_fleet(open_to_alliance=True)
        self.finished_fleet(own, 1, pilots=1)
        for number in range(2, 7):
            self.finished_fleet(self.alliance_fleet(), number, pilots=2)

        def listed(user):
            _, body = get_roles(SimpleNamespace(user=user), "", "587")
            return [row["fleet_id"] for row in body["fleets"]]

        self.assertNotIn(own.id, listed(self.line))
        self.assertEqual(listed(self.associate), [own.id])

    def test_limit_check_costs_an_unlimited_pilot_few_queries(self):
        fleet = self.alliance_fleet()
        clear_feature_cache()
        self.status(self.line, fleet)
        with self.assertNumQueries(14):
            self.status(self.line, fleet)

    def test_alliance_pilots_are_unchanged(self):
        alliance = self.alliance_fleet()
        opened = self.group_fleet(
            host_group=self.other_group, open_to_alliance=True
        )
        self.assert_visible(self.line, alliance)
        self.assert_visible(self.line, opened)

    def test_militia_pilots_are_limited_like_associates(self):
        self.assertTrue(limited_to_own_groups(self.militia))
        self.assert_hidden(self.militia, self.alliance_fleet())

    def ally_campaign(self, user):
        """A disclosed campaign with the user's character as an ally."""
        with factory.django.mute_signals(signals.post_save):
            campaign = make_campaign(visibility="public")
            character = EveCharacter.objects.create(
                character_id=990100 + user.pk,
                character_name=f"Ally {user.pk}",
                user=user,
            )
        CampaignParty.objects.create(
            campaign=campaign,
            side=PartySide.ALLY,
            character_id=character.character_id,
            name=character.character_name,
        )
        return campaign

    def test_an_allied_pilot_sees_the_campaigns_fleets(self):
        campaign = self.ally_campaign(self.associate)
        fleet = self.alliance_fleet(campaign=campaign)
        self.assert_visible(self.associate, fleet)
        response = Client().get(
            f"/api/campaigns/{campaign.slug}/fleets",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.associate)}",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([row["id"] for row in response.json()], [fleet.id])

    def test_an_allied_pilot_does_not_see_a_members_only_group_fleet(self):
        campaign = self.ally_campaign(self.associate)
        fleet = self.group_fleet(
            host_group=self.other_group, campaign=campaign
        )
        self.assert_hidden(self.associate, fleet)
        response = Client().get(
            f"/api/campaigns/{campaign.slug}/fleets",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.associate)}",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), [])
        self.assertTrue(outside_own_groups(self.associate, fleet))

    def test_a_campaign_coordinator_sees_the_campaigns_fleets(self):
        with factory.django.mute_signals(signals.post_save):
            campaign = make_campaign(visibility="public")
            character = EveCharacter.objects.create(
                character_id=990900,
                character_name="Coordinator",
                user=self.lone,
            )
        CampaignCoordinator.objects.create(
            campaign=campaign, character_id=character.character_id
        )
        fleet = self.alliance_fleet(campaign=campaign)
        self.assert_visible(self.lone, fleet)

    def test_a_pilot_in_no_campaign_still_sees_nothing_of_it(self):
        campaign = self.ally_campaign(self.associate)
        fleet = self.alliance_fleet(campaign=campaign)
        self.assert_hidden(self.lone, fleet)

    def test_a_campaigns_private_fleet_stays_hidden_from_its_allies(self):
        campaign = self.ally_campaign(self.associate)
        fleet = self.alliance_fleet(campaign=campaign, invite_only=True)
        self.assert_hidden(self.associate, fleet)

    def test_pilot_without_affiliation_is_unchanged(self):
        self.assert_visible(
            make_user("unaffiliated", perms=("view_evefleet",)),
            self.alliance_fleet(),
        )

    def test_unwired_feature_limits_nobody(self):
        PilotFeature.objects.get(
            code="fleets.view_alliance"
        ).affiliations.clear()
        clear_feature_cache()
        self.assert_visible(self.lone, self.group_fleet(open_to_alliance=True))

    def test_strategic_fc_is_unchanged(self):
        strategic = make_user("strategic", perms=("manage_any_fleet",))
        self.affiliate(
            strategic, AffiliationType.objects.get(name="Associate")
        )
        self.assert_visible(strategic, self.alliance_fleet())

    def follow(self, user, **changes):
        """The user's main joins a corporation that follows the group."""
        corporation = EveCorporation.objects.create(
            corporation_id=98838663,
            name="M-EXC",
            discord_guild=DiscordGuild.objects.create(guild_id=4100, name="M"),
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
            alliance=associates(),
        )
        with factory.django.mute_signals(signals.post_save):
            character = EveCharacter.objects.create(
                character_id=990002,
                character_name="Corp Miner",
                corporation_id=corporation.corporation_id,
                user=user,
            )
        EvePlayer.objects.update_or_create(
            user=user, defaults={"primary_character": character}
        )
        fields = {"status": TribeGroupCorporationFollow.STATUS_APPROVED}
        fields.update(changes)
        TribeGroupCorporationFollow.objects.create(
            tribe_group=self.group,
            corporation=corporation,
            channel_id=880000111,
            **fields,
        )

    def test_fleet_forwarded_to_their_corporation_is_visible(self):
        self.follow(self.lone)
        self.assert_visible(self.lone, self.group_fleet(open_to_alliance=True))

    def test_followed_groups_members_only_fleet_stays_hidden(self):
        self.follow(self.lone)
        self.assert_hidden(self.lone, self.group_fleet())

    def test_follow_shows_no_other_groups_fleet(self):
        self.follow(self.lone)
        self.assert_hidden(
            self.lone,
            self.group_fleet(
                host_group=self.other_group, open_to_alliance=True
            ),
        )

    def test_unapproved_follow_shows_nothing(self):
        self.follow(
            self.lone, status=TribeGroupCorporationFollow.STATUS_REQUESTED
        )
        self.assert_hidden(self.lone, self.group_fleet(open_to_alliance=True))

    def test_follow_that_stopped_forwarding_shows_nothing(self):
        self.follow(self.lone)
        EveCorporation.objects.filter(corporation_id=98838663).update(
            discord_guild=None
        )
        self.assert_hidden(self.lone, self.group_fleet(open_to_alliance=True))

    def test_community_figures_need_a_community_affiliation(self):
        stranger = make_user("stranger")
        for path in ("/metrics", "/commander-metrics", "/commanders"):
            self.assertEqual(
                self.call("get", path, stranger).status_code, 403, path
            )
            for member in (self.line, self.militia, self.associate):
                self.assertEqual(
                    self.call("get", path, member).status_code, 200, path
                )

    def test_metrics_keep_to_the_viewers_audience(self):
        closed_audience = EveFleetAudience.objects.create(
            name="Leadership", hidden=True
        )
        with factory.django.mute_signals(signals.post_save):
            leadership = Group.objects.create(name="Leadership")
        closed_audience.groups.add(leadership)
        closed = self.alliance_fleet(audience=closed_audience)
        open_fleet = self.alliance_fleet()
        response = self.call("get", "/metrics", self.line)
        self.assertEqual(response.status_code, 200, response.content)
        ids = {row["fleet_id"] for row in response.json()}
        self.assertIn(open_fleet.id, ids)
        self.assertNotIn(closed.id, ids)

    def test_srp_candidates_leave_out_private_and_members_only_fleets(self):
        shown = self.alliance_fleet()
        private = self.alliance_fleet(invite_only=True)
        members_only = self.group_fleet(open_to_alliance=False)
        details = SimpleNamespace(
            timestamp=shown.start_time,
            killmail_id=1,
            victim_character=SimpleNamespace(
                character_id=1, character_name="Pilot", user_id=None
            ),
            ship=SimpleNamespace(id=1, name="Rifter"),
            solar_system_id=None,
            items=[],
        )
        module = "srp.endpoints.resolve.post_resolve_killmail"
        with (
            patch(f"{module}.require_feature", return_value=None),
            patch(
                f"{module}.require_current_srp_onboarding", return_value=None
            ),
            patch(f"{module}.killmail_details_or_error", return_value=details),
        ):
            response = resolve_killmail_for_srp(
                SimpleNamespace(user=self.line),
                SimpleNamespace(external_killmail_link="", fleet_id=None),
            )
        ids = {f.id for f in response.candidate_fleets}
        self.assertIn(shown.id, ids)
        self.assertNotIn(private.id, ids)
        self.assertNotIn(members_only.id, ids)
