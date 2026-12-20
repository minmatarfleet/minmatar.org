"""Every access rule in voice.access."""

from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from campaigns.models import (
    CampaignParty,
    CampaignStatus,
    PartyKind,
    PartySide,
)
from campaigns.tests.helpers import make_campaign
from groups.helpers.feature_access import clear_feature_cache
from groups.models import UserCommunityStatus
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCorporation
from tribes.models import Tribe, TribeGroup
from voice import channels
from voice.access import (
    REASON_BANNED,
    REASON_NO_ACCESS,
    standing_access,
    voice_record,
)
from voice.models import VoiceBan, VoiceGrant, VoiceIdentity
from voice.tests.helpers import VoiceTestCase


class StandingAccessTest(VoiceTestCase):
    def test_alliance_and_associate_join_the_community(self):
        for affiliation in ("Alliance", "Associate"):
            with self.subTest(affiliation=affiliation):
                _, character = self.pilot(f"p_{affiliation}", affiliation)
                record = voice_record(character.character_id)
                self.assertTrue(record.admitted)
                self.assertEqual(
                    record.server_groups, [channels.GROUP_COMMUNITY]
                )
                self.assertEqual(record.branches, {})

    def test_militia_guest_and_unknown_pilots_are_refused(self):
        _, militia = self.pilot("militia", "Militia")
        _, guest = self.pilot("guest", "Guest")
        for character_id in (militia.character_id, guest.character_id, 777):
            with self.subTest(character_id=character_id):
                record = voice_record(character_id)
                self.assertFalse(record.admitted)
                self.assertEqual(record.reason, REASON_NO_ACCESS)

    def test_on_leave_members_lose_community_access(self):
        user, character = self.pilot("leave", "Alliance")
        UserCommunityStatus.objects.create(user=user, status="on_leave")
        clear_feature_cache()
        self.assertFalse(voice_record(character.character_id).admitted)

    def test_only_the_accounts_main_gets_in(self):
        user, main = self.pilot("main", "Alliance")
        alt = self.alt(user, "alt")
        self.assertTrue(voice_record(main.character_id).admitted)
        record = voice_record(alt.character_id)
        self.assertFalse(record.admitted)
        self.assertEqual(record.reason, "not_main")
        # Fleet grants on the alt don't help either.
        fleet = self.fleet(user)
        self.lease(fleet)
        VoiceGrant.objects.create(
            character_id=alt.character_id,
            fleet=fleet,
            source=VoiceGrant.SOURCE_IN_FLEET,
        )
        self.assertFalse(voice_record(alt.character_id).admitted)

    def test_a_character_without_a_site_account_is_its_own_main(self):
        _, guest = self.pilot("guest", user=False)
        fleet = self.fleet()
        self.lease(fleet)
        VoiceGrant.objects.create(
            character_id=guest.character_id,
            fleet=fleet,
            source=VoiceGrant.SOURCE_VOLUNTEER,
        )
        self.assertTrue(voice_record(guest.character_id).admitted)

    def test_ban_beats_everything(self):
        user, character = self.pilot("banned", "Alliance")
        self.join(self.fc_group, user)
        fleet = self.fleet(user)
        self.lease(fleet)
        VoiceBan.objects.create(character_id=character.character_id)
        record = voice_record(character.character_id)
        self.assertFalse(record.admitted)
        self.assertTrue(record.banned)
        self.assertEqual(record.reason, REASON_BANNED)
        self.assertEqual(record.branches, {})
        self.assertEqual(record.server_groups, [])

    def test_a_ban_follows_the_account_to_its_other_characters(self):
        user, main = self.pilot("banned_main", "Alliance")
        alt = self.alt(user, "clean_alt")
        VoiceBan.objects.create(character_id=alt.character_id)
        set_primary_character(user, alt)
        record = voice_record(alt.character_id)
        self.assertFalse(record.admitted)
        self.assertTrue(record.banned)
        self.assertTrue(voice_record(main.character_id).banned)

    def test_expired_or_lifted_bans_no_longer_apply(self):
        _, character = self.pilot("was_banned", "Alliance")
        VoiceBan.objects.create(
            character_id=character.character_id,
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        VoiceBan.objects.create(
            character_id=character.character_id, lifted_at=timezone.now()
        )
        self.assertTrue(voice_record(character.character_id).admitted)

    def test_display_name_carries_the_corporation_ticker(self):
        _, character = self.pilot("O'Neil Test", "Alliance", ticker="FL33T")
        self.assertEqual(
            voice_record(character.character_id).display_name,
            "[FL33T] O'Neil Test",
        )

    def test_guest_ticker_comes_from_their_sign_in_corporation(self):
        corp = EveCorporation.objects.create(
            corporation_id=98000001, name="Guest corp", ticker="NPSI"
        )
        VoiceIdentity.objects.create(
            character_id=91234567,
            character_name="Visiting Pilot",
            corporation_id=corp.corporation_id,
        )
        self.assertEqual(
            voice_record(91234567).display_name, "[NPSI] Visiting Pilot"
        )

    def test_voice_admins_are_superusers_only_by_default(self):
        user, character = self.pilot("plain", "Alliance")
        self.assertNotIn(
            channels.GROUP_VOICEADMIN,
            voice_record(character.character_id).server_groups,
        )
        user.is_superuser = True
        user.save()
        clear_feature_cache()
        self.assertIn(
            channels.GROUP_VOICEADMIN,
            voice_record(character.character_id).server_groups,
        )


class FleetAccessTest(VoiceTestCase):
    def setUp(self):
        super().setUp()
        self.fc_user, self.fc_char = self.pilot("fc", "Alliance")
        self.fleet_ = self.fleet(self.fc_user)

    def grant(self, character, **kw):
        return VoiceGrant.objects.create(
            character_id=character.character_id, fleet=self.fleet_, **kw
        )

    def test_a_grant_counts_only_while_the_fleet_holds_a_branch(self):
        _, neutral = self.pilot("npsi neutral", user=False)
        self.grant(neutral, source=VoiceGrant.SOURCE_IN_FLEET)
        self.assertFalse(voice_record(neutral.character_id).admitted)
        self.lease(self.fleet_, branch=2)
        record = voice_record(neutral.character_id)
        self.assertTrue(record.admitted)
        self.assertEqual(list(record.branches), ["2"])
        self.assertEqual(record.branches["2"].groups, [channels.GROUP_FLEET])
        self.assertEqual(record.branches["2"].placement, channels.MAINLINE)
        self.assertEqual(record.preferred_branch, 2)
        self.assertEqual(record.server_groups, [])

    def test_expired_grants_give_nothing(self):
        _, neutral = self.pilot("gone", user=False)
        self.lease(self.fleet_)
        self.grant(
            neutral,
            source=VoiceGrant.SOURCE_IN_FLEET,
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        self.assertFalse(voice_record(neutral.character_id).admitted)

    def test_commanders_sit_in_command_and_hear_capitals(self):
        self.lease(self.fleet_)
        self.grant(
            self.fc_char,
            source=VoiceGrant.SOURCE_CREATOR,
            role=VoiceGrant.ROLE_COMMANDER,
        )
        branch = voice_record(self.fc_char.character_id).branches["1"]
        self.assertEqual(
            branch.groups,
            [
                channels.GROUP_FLEET,
                channels.GROUP_COMMANDERS,
                channels.GROUP_CAPITALS,
            ],
        )
        self.assertEqual(branch.placement, channels.COMMAND)
        self.assertTrue(branch.commander)

    def test_standing_fcs_command_every_mumble_fleet(self):
        user, character = self.pilot("roaming fc", "Alliance")
        self.join(self.fc_group, user)
        self.lease(self.fleet_, branch=1)
        self.lease(self.fleet(self.fc_user), branch=3)
        record = voice_record(character.character_id)
        self.assertEqual(sorted(record.branches), ["1", "3"])
        self.assertTrue(all(b.commander for b in record.branches.values()))
        # Not part of either fleet, and two are running: they pick.
        self.assertIsNone(record.preferred_branch)

    def test_capitals_tribe_is_on_standby_in_every_branch(self):
        user, character = self.pilot("dread pilot", "Alliance")
        self.join(self.capitals_group, user)
        self.lease(self.fleet_)
        branch = voice_record(character.character_id).branches["1"]
        self.assertEqual(
            branch.groups, [channels.GROUP_FLEET, channels.GROUP_CAPITALS]
        )
        # Placement never reveals capitals.
        self.assertEqual(branch.placement, channels.MAINLINE)

    def test_capital_pilot_keeps_capitals_after_group_moves_tribe(self):
        user, character = self.pilot("moved dread pilot", "Alliance")
        self.join(self.capitals_group, user)
        combat = Tribe.objects.create(name="Combat", slug="combat")
        self.capitals_group.tribe = combat
        self.capitals_group.save()
        self.fc_group.tribe = combat
        self.fc_group.save()
        self.assertTrue(standing_access(user)["capitals"])
        self.lease(self.fleet_)
        branch = voice_record(character.character_id).branches["1"]
        self.assertIn(channels.GROUP_CAPITALS, branch.groups)

    def test_non_capital_group_in_same_tribe_gets_no_capitals(self):
        combat = Tribe.objects.create(name="Combat", slug="combat")
        self.capitals_group.tribe = combat
        self.capitals_group.save()
        fishermen = TribeGroup.objects.create(
            tribe=combat, name="Fishermen", code="pulse.fishermen"
        )
        user, _ = self.pilot("hunter", "Alliance")
        self.join(fishermen, user)
        self.assertFalse(standing_access(user)["capitals"])

    def test_placement_logistics_then_wing_mapping_then_mainline(self):
        lease = self.lease(self.fleet_)
        lease.wing_channels = {"55": channels.AUXILIARY[0]}
        lease.save()
        _, logi = self.pilot("logi", user=False)
        _, scout = self.pilot("scout", user=False)
        _, line = self.pilot("line", user=False)
        self.grant(
            logi, source=VoiceGrant.SOURCE_IN_FLEET, logistics=True, wing_id=55
        )
        self.grant(scout, source=VoiceGrant.SOURCE_IN_FLEET, wing_id=55)
        self.grant(line, source=VoiceGrant.SOURCE_IN_FLEET, wing_id=66)
        self.assertEqual(
            voice_record(logi.character_id).branches["1"].placement,
            channels.LOGISTICS,
        )
        self.assertEqual(
            voice_record(scout.character_id).branches["1"].placement,
            channels.AUXILIARY[0],
        )
        self.assertEqual(
            voice_record(line.character_id).branches["1"].placement,
            channels.MAINLINE,
        )

    def test_the_fleet_a_pilot_is_part_of_wins_placement(self):
        user, character = self.pilot("fc and pilot", "Alliance")
        self.join(self.fc_group, user)
        other = self.fleet(self.fc_user)
        self.lease(self.fleet_, branch=1)
        self.lease(other, branch=2)
        VoiceGrant.objects.create(
            character_id=character.character_id,
            fleet=other,
            source=VoiceGrant.SOURCE_VOLUNTEER,
        )
        self.assertEqual(
            voice_record(character.character_id).preferred_branch, 2
        )

    def test_campaign_allies_join_that_campaigns_fleets_only(self):
        campaign = make_campaign(status=CampaignStatus.ACTIVE)
        self.fleet_.campaign = campaign
        self.fleet_.save()
        self.lease(self.fleet_)
        _, ally = self.pilot("ally", user=False)
        _, faction_only = self.pilot("faction", user=False)
        CampaignParty.objects.create(
            campaign=campaign,
            kind=PartyKind.CHARACTER,
            side=PartySide.ALLY,
            character_id=ally.character_id,
            name="ally",
        )
        CampaignParty.objects.create(
            campaign=campaign,
            kind=PartyKind.FACTION,
            side=PartySide.ALLY,
            faction_id=500002,
            name="Minmatar Republic",
        )
        self.assertIn("1", voice_record(ally.character_id).branches)
        self.assertFalse(voice_record(faction_only.character_id).admitted)
        campaign.status = CampaignStatus.COMPLETED
        campaign.save()
        self.assertFalse(voice_record(ally.character_id).admitted)

    def test_enemy_parties_never_get_in(self):
        campaign = make_campaign(status=CampaignStatus.ACTIVE)
        self.fleet_.campaign = campaign
        self.fleet_.save()
        self.lease(self.fleet_)
        _, enemy = self.pilot("enemy", user=False)
        CampaignParty.objects.create(
            campaign=campaign,
            kind=PartyKind.CHARACTER,
            side=PartySide.ENEMY,
            character_id=enemy.character_id,
            name="enemy",
        )
        self.assertFalse(voice_record(enemy.character_id).admitted)


class CampaignAllyCommunityTest(VoiceTestCase):
    """Allies of an active campaign get community voice like members."""

    def ally_party(self, campaign, **kw):
        defaults = {"kind": PartyKind.CHARACTER, "side": PartySide.ALLY}
        defaults.update(kw)
        return CampaignParty.objects.create(
            campaign=campaign, name="party", **defaults
        )

    def test_an_ally_joins_the_community_without_a_fleet(self):
        campaign = make_campaign(status=CampaignStatus.ACTIVE)
        _, ally = self.pilot("ally", user=False)
        self.ally_party(campaign, character_id=ally.character_id)
        record = voice_record(ally.character_id)
        self.assertTrue(record.admitted)
        self.assertEqual(record.server_groups, [channels.GROUP_COMMUNITY])
        self.assertEqual(record.branches, {})

    def test_an_allied_corporation_or_alliance_counts(self):
        campaign = make_campaign(status=CampaignStatus.ACTIVE)
        _, corp_ally = self.pilot("corp ally", user=False, ticker="CRP")
        self.ally_party(
            campaign,
            kind=PartyKind.CORPORATION,
            corporation_id=corp_ally.corporation_id,
        )
        self.assertTrue(voice_record(corp_ally.character_id).admitted)

        _, guest = self.pilot("alliance ally", user=False)
        VoiceIdentity.objects.create(
            character_id=guest.character_id,
            character_name="alliance ally",
            alliance_id=99_000_123,
        )
        self.ally_party(
            campaign, kind=PartyKind.ALLIANCE, alliance_id=99_000_123
        )
        self.assertIn(
            channels.GROUP_COMMUNITY,
            voice_record(guest.character_id).server_groups,
        )

    def test_a_site_guest_ally_gets_in(self):
        _, guest = self.pilot("site guest", "Guest")
        self.assertFalse(voice_record(guest.character_id).admitted)
        campaign = make_campaign(status=CampaignStatus.ACTIVE)
        self.ally_party(campaign, character_id=guest.character_id)
        self.assertTrue(voice_record(guest.character_id).admitted)

    def test_only_active_campaigns_count(self):
        _, ally = self.pilot("ally", user=False)
        for status in (
            CampaignStatus.DRAFT,
            CampaignStatus.SCHEDULED,
            CampaignStatus.PAUSED,
            CampaignStatus.COMPLETED,
            CampaignStatus.ARCHIVED,
        ):
            with self.subTest(status=status):
                campaign = make_campaign(
                    status=status, slug=f"c-{status}", short_code=status[:3]
                )
                self.ally_party(campaign, character_id=ally.character_id)
                self.assertFalse(voice_record(ally.character_id).admitted)

    def test_enemies_third_parties_and_factions_stay_out(self):
        campaign = make_campaign(status=CampaignStatus.ACTIVE)
        _, enemy = self.pilot("enemy", user=False)
        _, third = self.pilot("third", user=False)
        _, faction = self.pilot("faction", user=False)
        self.ally_party(
            campaign, side=PartySide.ENEMY, character_id=enemy.character_id
        )
        self.ally_party(
            campaign,
            side=PartySide.THIRD_PARTY,
            character_id=third.character_id,
        )
        self.ally_party(campaign, kind=PartyKind.FACTION, faction_id=500002)
        for character in (enemy, third, faction):
            with self.subTest(character=character.character_name):
                self.assertFalse(voice_record(character.character_id).admitted)

    def test_a_banned_ally_or_an_alt_stays_out(self):
        campaign = make_campaign(status=CampaignStatus.ACTIVE)
        user, main = self.pilot("main", "Guest")
        alt = self.alt(user, "alt")
        _, banned = self.pilot("banned", user=False)
        for character in (alt, banned):
            self.ally_party(campaign, character_id=character.character_id)
        VoiceBan.objects.create(character_id=banned.character_id)
        self.assertFalse(voice_record(alt.character_id).admitted)
        self.assertFalse(voice_record(banned.character_id).admitted)
        self.assertFalse(voice_record(main.character_id).admitted)


class CampaignAllyRepublishTest(VoiceTestCase):
    """Ally and campaign status changes republish voice records."""

    def setUp(self):
        super().setUp()
        _, self.ally = self.pilot("ally", user=False)
        self.identity(self.ally)

    def republished(self, change) -> bool:
        with patch(
            "voice.signals.publish_all_identities"
        ) as task, self.captureOnCommitCallbacks(execute=True):
            change()
        return task.apply_async.called

    def test_adding_or_removing_an_ally_of_an_active_campaign(self):
        campaign = make_campaign(status=CampaignStatus.ACTIVE)
        party = {}

        def add():
            party["row"] = CampaignParty.objects.create(
                campaign=campaign,
                kind=PartyKind.CHARACTER,
                side=PartySide.ALLY,
                character_id=self.ally.character_id,
                name="ally",
            )

        self.assertTrue(self.republished(add))
        self.assertTrue(self.republished(party["row"].delete))

    def test_parties_of_an_inactive_campaign_change_nothing(self):
        campaign = make_campaign(status=CampaignStatus.DRAFT)
        self.assertFalse(
            self.republished(
                lambda: CampaignParty.objects.create(
                    campaign=campaign,
                    kind=PartyKind.CHARACTER,
                    side=PartySide.ALLY,
                    character_id=self.ally.character_id,
                    name="ally",
                )
            )
        )

    def test_a_campaign_with_allies_starting_or_ending(self):
        campaign = make_campaign(status=CampaignStatus.SCHEDULED)
        CampaignParty.objects.create(
            campaign=campaign,
            kind=PartyKind.CHARACTER,
            side=PartySide.ALLY,
            character_id=self.ally.character_id,
            name="ally",
        )

        def set_status(status):
            def change():
                campaign.status = status
                campaign.save()

            return change

        self.assertTrue(self.republished(set_status(CampaignStatus.ACTIVE)))
        # Saving an active campaign again changes no access.
        self.assertFalse(self.republished(set_status(CampaignStatus.ACTIVE)))
        self.assertTrue(self.republished(set_status(CampaignStatus.COMPLETED)))

    def test_a_campaign_without_allies_starting_republishes_nothing(self):
        campaign = make_campaign(status=CampaignStatus.SCHEDULED)
        campaign.status = CampaignStatus.ACTIVE
        self.assertFalse(self.republished(campaign.save))
