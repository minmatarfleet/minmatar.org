"""API smoke tests: permissions, shapes and the enlistment round trip."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.db import connection
from django.db.models import signals
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

import factory
from esi.models import Scope, Token

from campaigns.models import (
    CampaignEnlistment,
    CampaignEnlistmentCharacter,
    CampaignEvent,
    CampaignFitting,
    CampaignKillmail,
    CampaignParticipantDay,
    CampaignStatus,
    CampaignSystem,
    CampaignSystemSnapshot,
    KillmailOutcome,
    SystemGoal,
    SystemRole,
)
from campaigns.endpoints import serializers
from campaigns.services import advantage, plan, stats
from campaigns.services.attribution import attribute_feed_killmail
from campaigns.helpers import campaign_week_start, day_bounds, week_bounds
from campaigns.tests.helpers import (
    KAMELA,
    KOURMONEN,
    auth_headers,
    enlist,
    grant,
    make_campaign,
    make_feed_killmail,
)
from eveonline.models import EveCharacter, EveCorporation, EvePlayer
from eveonline.endpoints.characters._helpers import build_character_response
from eveonline.scopes import (
    BASIC_SCOPES,
    CAMPAIGN_SCOPES,
    FACTION_WARFARE_SCOPES,
)
from fittings.models import EveFitting
from fleets.models import EveFleet

BASE = "/api/campaigns"


class CampaignApiTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign()
        self.user, self.character = enlist(self.campaign, "pilot", 3001)
        grant(
            self.user,
            "view_campaign",
            "add_campaignenlistment",
            "add_campaignevent",
        )
        self.staff = User.objects.create(username="staff", is_superuser=True)

    def test_listing_requires_permission(self):
        """An anonymous visitor is told no, not handed an empty list."""
        response = self.client.get(f"{BASE}")
        self.assertEqual(response.status_code, 403)

    def test_a_pilot_without_the_feature_is_refused(self):
        outsider = User.objects.create(username="outsider")
        response = self.client.get(f"{BASE}", **auth_headers(outsider))
        self.assertEqual(response.status_code, 403)

    def test_staff_can_list_campaigns(self):
        response = self.client.get(f"{BASE}", **auth_headers(self.staff))
        self.assertEqual(response.status_code, 200)
        slugs = [row["slug"] for row in response.json()]
        self.assertIn(self.campaign.slug, slugs)

    def test_detail_carries_totals_and_systems(self):
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}", **auth_headers(self.staff)
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["short_code"], "TST")
        self.assertIn("totals", body)
        self.assertEqual(
            [system["name"] for system in body["systems"]], ["Kamela"]
        )
        self.assertIn("fittings", body)
        self.assertEqual(body["fittings"], [])
        self.assertNotIn("my_points", body)
        self.assertNotIn("my_rank", body)

    def test_detail_includes_role_labelled_fittings(self):
        fitting = EveFitting.objects.create(
            name="Campaign Thrasher",
            ship_id=16240,
            description="Campaign fit",
            eft_format="[Thrasher, Campaign Thrasher]\n",
        )
        CampaignFitting.objects.create(
            campaign=self.campaign,
            fitting=fitting,
            role_label="Hunter",
            srp_eligible=True,
            order=1,
        )
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}", **auth_headers(self.staff)
        )
        self.assertEqual(response.status_code, 200)
        rows = response.json()["fittings"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["fitting_id"], fitting.id)
        self.assertEqual(rows[0]["role_label"], "Hunter")
        self.assertTrue(rows[0]["srp_eligible"])

    def test_draft_campaigns_are_hidden_from_ordinary_pilots(self):
        self.campaign.status = CampaignStatus.DRAFT
        self.campaign.save()
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}", **auth_headers(self.user)
        )
        self.assertEqual(response.status_code, 404)

    def test_readiness_lists_every_character_with_its_state(self):
        response = self.client.get(
            f"{BASE}/readiness", **auth_headers(self.user)
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total"], 1)
        row = body["characters"][0]
        self.assertEqual(row["character_name"], "Pilot")
        # No token at all, so it counts for nothing and needs one action.
        self.assertEqual(row["state"], "lapsed")

    def test_readiness_names_each_character_corporation(self):
        """#3418: the corporation column showed a bare logo with no name."""
        EveCorporation.objects.create(corporation_id=98000001, name="Rattini")
        self.character.corporation_id = 98000001
        self.character.save()

        response = self.client.get(
            f"{BASE}/readiness", **auth_headers(self.user)
        )
        row = response.json()["characters"][0]
        self.assertEqual(row["corporation_id"], 98000001)
        self.assertEqual(row["corporation_name"], "Rattini")

    def test_readiness_unknown_corporation_has_no_name(self):
        self.character.corporation_id = 98000002
        self.character.save()

        response = self.client.get(
            f"{BASE}/readiness", **auth_headers(self.user)
        )
        self.assertEqual(
            response.json()["characters"][0]["corporation_name"], ""
        )

    def test_notification_scope_is_enough_to_count(self):
        """Structure search is a Basic scope. Campaigns do not use it."""
        token = Token.objects.create(
            user=self.user,
            character_id=self.character.character_id,
            character_name=self.character.character_name,
        )
        for scope_name in CAMPAIGN_SCOPES:
            scope, _ = Scope.objects.get_or_create(name=scope_name)
            token.scopes.add(scope)
        self.character.token = token
        self.character.save()

        response = self.client.get(
            f"{BASE}/readiness", **auth_headers(self.user)
        )
        row = response.json()["characters"][0]
        self.assertEqual(row["state"], "ready")
        self.assertEqual(row["action_url"], "")

        # The detail page counts the same character as tracked. That used to
        # read a stat column nothing wrote, so it was always 0.
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}", **auth_headers(self.user)
        )
        self.assertEqual(response.json()["characters_tracked"], 1)

    def test_a_basic_token_without_notifications_still_needs_an_update(self):
        token = Token.objects.create(
            user=self.user,
            character_id=self.character.character_id,
            character_name=self.character.character_name,
        )
        for scope_name in BASIC_SCOPES:
            scope, _ = Scope.objects.get_or_create(name=scope_name)
            token.scopes.add(scope)
        self.character.token = token
        self.character.save()

        response = self.client.get(
            f"{BASE}/readiness", **auth_headers(self.user)
        )
        row = response.json()["characters"][0]
        self.assertEqual(row["state"], "needs_update")
        self.assertIn("token_type=FactionWarfare", row["action_url"])

    def _token_with(self, scope_names):
        token = Token.objects.create(
            user=self.user,
            character_id=self.character.character_id,
            character_name=self.character.character_name,
        )
        for scope_name in scope_names:
            scope, _ = Scope.objects.get_or_create(name=scope_name)
            token.scopes.add(scope)
        self.character.token = token
        self.character.esi_token_level = "Basic"
        self.character.save()

    def test_readiness_flags_the_refresh_the_account_page_flags(self):
        """#3414: campaign-ready but outdated reads "Needs refresh" on both pages."""
        self._token_with(CAMPAIGN_SCOPES)

        response = self.client.get(
            f"{BASE}/readiness", **auth_headers(self.user)
        )
        row = response.json()["characters"][0]
        self.assertEqual(row["state"], "ready")
        self.assertNotEqual(row["refresh_labels"], [])
        self.assertIn(
            f"character_id={self.character.character_id}", row["refresh_url"]
        )
        self.assertNotIn("token_type=", row["refresh_url"])

        self.character.tag_count = 1
        account_row = build_character_response(self.character, None)
        self.assertIn("SCOPES_OUTDATED", account_row.flags)

    def test_readiness_has_no_refresh_for_an_up_to_date_token(self):
        self._token_with([*BASIC_SCOPES, *FACTION_WARFARE_SCOPES])

        response = self.client.get(
            f"{BASE}/readiness", **auth_headers(self.user)
        )
        row = response.json()["characters"][0]
        self.assertEqual(row["state"], "ready")
        self.assertEqual(row["refresh_labels"], [])
        self.assertEqual(row["refresh_url"], "")

        self.character.tag_count = 1
        account_row = build_character_response(self.character, None)
        self.assertNotIn("SCOPES_OUTDATED", account_row.flags)

    def test_readiness_queries_do_not_grow_per_character(self):
        self._token_with(CAMPAIGN_SCOPES)

        def count_queries():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(
                    f"{BASE}/readiness", **auth_headers(self.user)
                )
            self.assertEqual(response.status_code, 200)
            return len(queries), response.json()["total"]

        one, total = count_queries()
        self.assertEqual(total, 1)
        for character_id in (3101, 3102):
            token = Token.objects.create(
                user=self.user,
                character_id=character_id,
                character_name=f"Alt {character_id}",
            )
            token.scopes.add(*self.character.token.scopes.all())
            EveCharacter.objects.create(
                character_id=character_id,
                character_name=f"Alt {character_id}",
                user=self.user,
                token=token,
                esi_token_level="Basic",
            )
        three, total = count_queries()
        self.assertEqual(total, 3)
        self.assertEqual(three, one)

    def test_readiness_route_is_not_swallowed_by_the_slug_route(self):
        """``/readiness`` must not resolve as a campaign called readiness."""
        response = self.client.get(
            f"{BASE}/readiness", **auth_headers(self.user)
        )
        self.assertIn("characters", response.json())

    def test_a_pilot_can_enlist_and_leave(self):
        newcomer = User.objects.create(username="newcomer")
        grant(newcomer, "view_campaign", "add_campaignenlistment")
        EveCharacter.objects.create(
            character_id=3002, character_name="Newcomer", user=newcomer
        )

        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/enlist",
            data={"source": "web"},
            content_type="application/json",
            **auth_headers(newcomer),
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["enlisted"])
        self.assertEqual(body["characters_included"], 1)
        # No campaign token yet, so we say so rather than silently dropping it.
        self.assertEqual(body["characters_missing_scopes"], ["Newcomer"])

        enlistment = CampaignEnlistment.objects.get(
            campaign=self.campaign, user=newcomer
        )
        self.assertEqual(enlistment.periods.count(), 1)

        response = self.client.delete(
            f"{BASE}/{self.campaign.slug}/enlist", **auth_headers(newcomer)
        )
        self.assertEqual(response.status_code, 200)
        enlistment.refresh_from_db()
        self.assertEqual(enlistment.status, "left")
        self.assertIsNotNone(enlistment.periods.first().left_at)

    def test_re_enlisting_keeps_stored_notify_choices(self):
        """The web client still sends notify_* defaults; nothing reads them,
        so the API ignores them instead of overwriting what is stored."""
        newcomer = User.objects.create(username="returning")
        grant(newcomer, "view_campaign", "add_campaignenlistment")
        url = f"{BASE}/{self.campaign.slug}/enlist"
        body = {
            "source": "web",
            "notify_gang_forming": True,
            "notify_standing_fleet": True,
            "notify_activity_nearby": False,
        }
        response = self.client.post(
            url,
            data=body,
            content_type="application/json",
            **auth_headers(newcomer),
        )
        self.assertEqual(response.status_code, 200)
        enlistment = CampaignEnlistment.objects.get(
            campaign=self.campaign, user=newcomer
        )
        # New enlistments get the same defaults as before.
        self.assertTrue(enlistment.notify_gang_forming)
        self.assertTrue(enlistment.notify_standing_fleet)
        self.assertFalse(enlistment.notify_activity_nearby)

        CampaignEnlistment.objects.filter(pk=enlistment.pk).update(
            notify_gang_forming=False, notify_activity_nearby=True
        )
        response = self.client.post(
            url,
            data=body,
            content_type="application/json",
            **auth_headers(newcomer),
        )
        self.assertEqual(response.status_code, 200)
        enlistment.refresh_from_db()
        self.assertFalse(enlistment.notify_gang_forming)
        self.assertTrue(enlistment.notify_activity_nearby)

    def test_excluding_a_character_closes_its_inclusion_period(self):
        response = self.client.delete(
            f"{BASE}/{self.campaign.slug}/characters/3001",
            **auth_headers(self.user),
        )
        self.assertEqual(response.status_code, 200)
        row = CampaignEnlistmentCharacter.objects.get(character=self.character)
        self.assertIsNotNone(row.included_until)

    def test_re_enlisting_after_excluding_a_character_does_not_break(self):
        """A character can be excluded and re-included many times.

        Each cycle opens a new inclusion period, so anything that assumes one
        row per character falls over the second time round.
        """
        url = f"{BASE}/{self.campaign.slug}/characters/3001"
        for _ in range(2):
            self.assertEqual(
                self.client.delete(url, **auth_headers(self.user)).status_code,
                200,
            )
            self.assertEqual(
                self.client.put(url, **auth_headers(self.user)).status_code,
                200,
            )

        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/enlist",
            data={"source": "web"},
            content_type="application/json",
            **auth_headers(self.user),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["characters_included"], 1)

        open_rows = CampaignEnlistmentCharacter.objects.filter(
            enlistment__campaign=self.campaign,
            character=self.character,
            included_until__isnull=True,
        )
        self.assertEqual(open_rows.count(), 1)

    def test_reporting_advantage_records_a_reading(self):
        system = self.campaign.systems.first()
        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/systems/{system.id}/advantage",
            data={"our_pct": 40.0, "enemy_pct": 15.0},
            content_type="application/json",
            **auth_headers(self.user),
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["accepted"])
        self.assertEqual(body["net_pct"], 25.0)
        self.assertNotIn("points", body)

    def test_the_week_carries_its_position_and_my_contribution(self):
        plan.propose_week(self.campaign)
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/week", **auth_headers(self.user)
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("week_index", body)
        self.assertIn("week_count", body)
        self.assertIn("day_index", body)
        self.assertEqual(len(body["targets"]), 1)
        self.assertEqual(body["targets"][0]["my_complexes"], 0)
        self.assertNotIn("points", body["summary"])

    def test_the_week_reports_opening_and_current_contest(self):
        """Start is the last snapshot before Thursday 11:00 UTC; now is the latest.

        A system with no pre-week reading falls back to its first snapshot
        inside the week. Ops-theater systems are not contest progress.
        """
        window_start = week_bounds(campaign_week_start())[0]
        system = self.campaign.systems.get()
        held = CampaignSystem.objects.create(
            campaign=self.campaign,
            solar_system_id=KOURMONEN,
            name="Kourmonen",
            goal=SystemGoal.HOLD,
            role=SystemRole.SECONDARY,
        )
        CampaignSystem.objects.create(
            campaign=self.campaign,
            solar_system_id=30003070,
            name="Ops Only",
            goal=SystemGoal.RECON,
            role=SystemRole.SUPPORT,
            is_fw_objective=False,
        )

        def _snap(system, when, victory_points, contested, occupier=None):
            CampaignSystemSnapshot.objects.create(
                campaign_system=system,
                captured_at=when,
                victory_points=victory_points,
                victory_points_threshold=5000,
                contested_percent=contested,
                occupier_faction_id=occupier,
            )

        # In-week snapshots sit between the week's start and now: a fixed
        # offset such as +2 days is still in the future early in the week.
        elapsed = timezone.now() - window_start

        def _in_week(fraction):
            return window_start + elapsed * fraction

        _snap(system, window_start - timedelta(hours=3), 1000, 20.0)
        _snap(system, _in_week(0.1), 1100, 22.5)
        _snap(system, _in_week(0.9), 1400, 35.256)
        _snap(held, _in_week(0.2), 400, 12.0, 500002)
        _snap(held, _in_week(0.5), 380, 9.5, 500003)

        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/week", **auth_headers(self.user)
        )
        self.assertEqual(response.status_code, 200)
        progress = {row["system"]: row for row in response.json()["progress"]}
        self.assertEqual(set(progress), {"Kamela", "Kourmonen"})

        kamela = progress["Kamela"]
        self.assertEqual(kamela["contested_start"], 20.0)
        self.assertEqual(kamela["contested_now"], 35.26)
        self.assertEqual(kamela["victory_points_start"], 1000)
        self.assertEqual(kamela["victory_points_now"], 1400)
        self.assertIsNone(kamela["advantage_our_start"])
        self.assertIsNone(kamela["advantage_our_now"])
        self.assertIsNone(kamela["flipped"])

        kourmonen = progress["Kourmonen"]
        self.assertEqual(kourmonen["contested_start"], 12.0)
        self.assertEqual(kourmonen["contested_now"], 9.5)
        self.assertEqual(kourmonen["victory_points_start"], 400)
        self.assertEqual(kourmonen["victory_points_now"], 380)
        self.assertIsNone(kourmonen["advantage_our_start"])
        self.assertIsNone(kourmonen["advantage_our_now"])
        # Ours when the week opened, theirs now.
        self.assertEqual(kourmonen["flipped"], "lost")

    def test_fleets_lists_campaign_fleets_with_their_impact(self):
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            fleet = EveFleet.objects.create(
                type="strategic",
                description="Kamela push",
                start_time=timezone.now() - timedelta(hours=1),
                campaign=self.campaign,
                created_by=self.user,
            )
            EveFleet.objects.create(
                type="strategic",
                description="Unrelated",
                start_time=timezone.now(),
                created_by=self.user,
            )
        CampaignKillmail.objects.create(
            campaign=self.campaign,
            killmail_id=9001,
            killmail_time=timezone.now(),
            solar_system_id=KAMELA,
            outcome=KillmailOutcome.KILL,
            isk_value=50_000_000,
            fleet=fleet,
        )
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/fleets", **auth_headers(self.user)
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual([row["description"] for row in body], ["Kamela push"])
        self.assertEqual(body[0]["kills"], 1)
        self.assertEqual(body[0]["isk_destroyed"], 50_000_000)
        self.assertFalse(body[0]["is_live"])

    def test_fleets_leave_out_private_fleets_the_viewer_was_not_invited_to(
        self,
    ):
        other = User.objects.create(username="other-fc")
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            EveFleet.objects.create(
                type="strategic",
                description="Open push",
                start_time=timezone.now() - timedelta(hours=2),
                campaign=self.campaign,
                created_by=other,
            )
            EveFleet.objects.create(
                type="strategic",
                description="Invite only push",
                start_time=timezone.now() - timedelta(hours=1),
                campaign=self.campaign,
                created_by=other,
                invite_only=True,
            )
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/fleets", **auth_headers(self.user)
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["description"] for row in response.json()], ["Open push"]
        )

    def test_the_leaderboard_names_the_pilots_main_character(self):
        EvePlayer.objects.create(
            user=self.user, nickname="pilot", primary_character=self.character
        )
        CampaignParticipantDay.objects.create(
            campaign=self.campaign,
            user=self.user,
            day=timezone.now().date(),
            kills=2,
            active=True,
        )
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/leaderboard?period=all",
            **auth_headers(self.user),
        )
        self.assertEqual(response.status_code, 200)
        row = response.json()[0]
        self.assertEqual(row["character_id"], self.character.character_id)
        self.assertEqual(row["character_name"], self.character.character_name)
        self.assertEqual(row["value"], 2)
        self.assertNotIn("points", row)

        scored = self.client.get(
            f"{BASE}/{self.campaign.slug}/leaderboard?metric=points&period=all",
            **auth_headers(self.user),
        )
        self.assertEqual(scored.status_code, 200)
        self.assertNotIn("points", scored.json()[0])
        self.assertEqual(scored.json()[0]["value"], 2)

    def test_the_fc_board_lists_only_pilots_who_led(self):
        member = User.objects.create(username="line_member")
        today = timezone.now().date()
        CampaignParticipantDay.objects.create(
            campaign=self.campaign, user=self.user, day=today, fleets_led=3
        )
        CampaignParticipantDay.objects.create(
            campaign=self.campaign, user=member, day=today, fleets_attended=4
        )
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/leaderboard?metric=fcs&period=all",
            **auth_headers(self.user),
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual([row["user_id"] for row in body], [self.user.id])
        self.assertEqual(body[0]["value"], 3)

    def _pilot_in(self, username, character_id, corporation_id):
        user, character = enlist(self.campaign, username, character_id)
        character.corporation_id = corporation_id
        character.save()
        EvePlayer.objects.create(
            user=user, nickname=username, primary_character=character
        )
        return user

    def test_the_corporation_board_sums_each_metric_by_main_corporation(self):
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            EveCorporation.objects.create(corporation_id=1, name="Big")
            EveCorporation.objects.create(corporation_id=2, name="Small")
        today = timezone.now().date()
        big_a = self._pilot_in("big_a", 4001, 1)
        big_b = self._pilot_in("big_b", 4002, 1)
        small = self._pilot_in("small", 4003, 2)
        no_main, _ = enlist(self.campaign, "no_main", 4005)
        # Kill boards read the mails: big_a and big_b share two of Big's
        # three kills, which count once each for the corporation.
        for killmail_id, attacker_ids in (
            (701, [4001, 4002]),
            (702, [4002, 4001]),
            (703, [4001]),
            (704, [4003]),
            (705, [4005]),
            (706, [4005]),
            (707, [4005]),
            (708, [4005]),
        ):
            attribute_feed_killmail(
                make_feed_killmail(
                    killmail_id,
                    victim_character_id=9999,
                    attacker_ids=attacker_ids,
                )
            )
        for user, kills, complexes, advantage_generated, fleets_led in (
            (big_a, 3, 0, 4.0, 0),
            (big_b, 2, 1, 0.0, 0),
            (small, 1, 5, 0.0, 2),
            (no_main, 4, 0, 0.0, 0),
        ):
            CampaignParticipantDay.objects.create(
                campaign=self.campaign,
                user=user,
                day=today,
                kills=kills,
                complexes=complexes,
                advantage_generated=advantage_generated,
                fleets_led=fleets_led,
            )

        def board(metric):
            response = self.client.get(
                f"{BASE}/{self.campaign.slug}/leaderboard/corporations"
                f"?metric={metric}&period=all",
                **auth_headers(self.user),
            )
            self.assertEqual(response.status_code, 200)
            return [
                (
                    row["rank"],
                    row["corporation_name"],
                    row["pilots"],
                    row["value"],
                )
                for row in response.json()
            ]

        self.assertEqual(
            board("kills"),
            [(1, "", 1, 4), (2, "Big", 2, 3), (3, "Small", 1, 1)],
        )
        self.assertEqual(
            board("isk"),
            [
                (1, "", 1, 200_000_000),
                (2, "Big", 2, 150_000_000),
                (3, "Small", 1, 50_000_000),
            ],
        )
        self.assertEqual(
            board("sites"), [(1, "Small", 1, 5), (2, "Big", 1, 1)]
        )
        self.assertEqual(board("advantage"), [(1, "Big", 1, 4)])
        self.assertEqual(board("fcs"), [(1, "Small", 1, 2)])

    def test_the_corporation_board_honours_the_period(self):
        old_day = campaign_week_start() - timedelta(days=10)
        self.campaign.start_at = day_bounds(old_day)[0]
        self.campaign.save()
        self._pilot_in("old_hand", 4004, 1)
        for killmail_id in (711, 712, 713, 714):
            attribute_feed_killmail(
                make_feed_killmail(
                    killmail_id,
                    victim_character_id=9999,
                    attacker_ids=[4004],
                    killmail_time=day_bounds(old_day)[0] + timedelta(hours=1),
                )
            )
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/leaderboard/corporations?period=week",
            **auth_headers(self.user),
        )
        self.assertEqual(response.json(), [])
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/leaderboard/corporations?period=all",
            **auth_headers(self.user),
        )
        self.assertEqual(response.json()[0]["value"], 4)

    def test_leaderboard_and_timeline_respond(self):
        for path in ("/leaderboard", "/timeline", "/killmails", "/sites"):
            response = self.client.get(
                f"{BASE}/{self.campaign.slug}{path}",
                **auth_headers(self.staff),
            )
            self.assertEqual(response.status_code, 200, path)
            self.assertIsInstance(response.json(), list)

    def test_forming_a_gang_puts_it_on_the_right_now_strip(self):
        EvePlayer.objects.create(
            user=self.user, nickname="pilot", primary_character=self.character
        )
        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/gangs",
            data={"ships": "Thrashers", "note": "Kamela roam"},
            content_type="application/json",
            **auth_headers(self.user),
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["formed"])

        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/now", **auth_headers(self.staff)
        )
        gangs = response.json()["gangs_forming"]
        self.assertEqual(len(gangs), 1)
        self.assertEqual(gangs[0]["ships"], "Thrashers")
        # The main's in-game name, never the web login.
        self.assertEqual(gangs[0]["started_by"], "Pilot")

    def test_a_stale_gang_drops_off_the_strip(self):
        CampaignEvent.objects.create(
            campaign=self.campaign,
            kind=CampaignEvent.Kind.GANG_FORMED,
            occurred_at=timezone.now() - timedelta(hours=5),
            title="Old gang",
            is_active=True,
        )
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/now", **auth_headers(self.staff)
        )
        self.assertEqual(response.json()["gangs_forming"], [])

    def test_roster_reports_coverage_for_every_hour(self):
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/roster", **auth_headers(self.staff)
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["coverage"]), 24)

    def test_roster_rolls_pilots_up_by_primary_corporation(self):
        today = timezone.now().date()

        def pilot(user_id, corporation_id, name, kills, last_active_day):
            return {
                "user_id": user_id,
                "corporation_id": corporation_id,
                "corporation_name": name,
                "characters_included": 2,
                "last_active_day": last_active_day,
                "kills": kills,
                "losses": 1,
                "isk_destroyed": 1000,
                "complexes": 3,
                "advantage_sites": 0,
                "fleets_attended": 1,
            }

        rows = serializers.roster_corporations(
            [
                pilot(1, None, "", 9, today),
                pilot(2, 2, "Small", 50, None),
                pilot(3, 1, "Big", 2, today - timedelta(days=30)),
                pilot(4, 1, "Big", 2, today - timedelta(days=1)),
            ],
            today,
            # Both Big pilots were on mail 11 and in fleet 5.
            mails_by_user={
                1: {20: 7},
                2: {30: 1},
                3: {10: 100, 11: 100},
                4: {11: 100, 12: 100},
            },
            fleets_by_user={3: {5}, 4: {5, 6}},
        )

        self.assertEqual([row["corporation_id"] for row in rows], [1, 2, None])
        big = rows[0]
        self.assertEqual(big["pilots"], 2)
        self.assertEqual(big["active_pilots"], 1)
        self.assertEqual(big["kills"], 3)
        self.assertEqual(big["isk_destroyed"], 300)
        self.assertEqual(big["fleets_attended"], 2)
        self.assertEqual(big["losses"], 2)
        self.assertEqual(big["complexes"], 6)
        self.assertEqual(big["characters_included"], 4)
        self.assertEqual(big["last_active_day"], today - timedelta(days=1))
        self.assertIsNone(rows[1]["last_active_day"])
        self.assertEqual(rows[1]["fleets_attended"], 0)

    def test_roster_corporation_kills_match_the_corporation_board(self):
        """Two alts of one pilot and a corp mate on one kill: the roster's
        corporation row says one kill, like the board next to it."""
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            EveCorporation.objects.create(corporation_id=1, name="Big")
        big_a = self._pilot_in("big_a", 4001, 1)
        self._pilot_in("big_b", 4002, 1)
        alt = EveCharacter.objects.create(
            character_id=4011, character_name="Big A Alt", user=big_a
        )
        CampaignEnlistmentCharacter.objects.create(
            enlistment=CampaignEnlistment.objects.get(
                campaign=self.campaign, user=big_a
            ),
            character=alt,
            included_from=self.campaign.start_at,
        )
        attribute_feed_killmail(
            make_feed_killmail(
                711,
                victim_character_id=9999,
                attacker_ids=[4001, 4011, 4002],
            )
        )
        stats.materialise_recent(self.campaign)
        stats.rebuild_stats(self.campaign)

        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/roster", **auth_headers(self.staff)
        )
        big = next(
            row
            for row in response.json()["corporations"]
            if row["corporation_id"] == 1
        )
        self.assertEqual(big["kills"], 1)
        self.assertEqual(big["isk_destroyed"], 50_000_000)
        board = self.client.get(
            f"{BASE}/{self.campaign.slug}/leaderboard/corporations"
            "?metric=kills&period=all",
            **auth_headers(self.user),
        ).json()
        self.assertEqual(board[0]["value"], big["kills"])

    def test_roster_carries_the_corporation_roll_up(self):
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/roster", **auth_headers(self.staff)
        )
        corporations = response.json()["corporations"]
        self.assertEqual(
            sum(row["pilots"] for row in corporations),
            len(response.json()["pilots"]),
        )


class CampaignAccessTests(TestCase):
    """Every read is as sensitive as the campaign it belongs to."""

    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign()
        self.outsider = User.objects.create(username="outsider")
        self.member, _ = enlist(self.campaign, "member", 7001)
        grant(self.member, "view_campaign", "add_campaignenlistment")

    def _subresources(self):
        return [
            "/now",
            "/week",
            "/orders",
            "/systems",
            "/leaderboard",
            "/leaderboard/corporations",
            "/killmails",
            "/sites",
            "/timeline",
            "/roster",
        ]

    def test_an_anonymous_visitor_cannot_read_any_sub_resource(self):
        for path in self._subresources():
            response = self.client.get(f"{BASE}/{self.campaign.slug}{path}")
            self.assertEqual(response.status_code, 403, path)

    def test_a_pilot_without_the_feature_cannot_read_them_either(self):
        for path in self._subresources():
            response = self.client.get(
                f"{BASE}/{self.campaign.slug}{path}",
                **auth_headers(self.outsider),
            )
            self.assertEqual(response.status_code, 403, path)

    def test_a_pilot_with_the_feature_can(self):
        for path in self._subresources():
            response = self.client.get(
                f"{BASE}/{self.campaign.slug}{path}",
                **auth_headers(self.member),
            )
            self.assertEqual(response.status_code, 200, path)

    def test_anyone_gets_the_public_page_without_the_feature(self):
        self.campaign.tagline = "Take Kamela"
        self.campaign.save()
        for headers in ({}, auth_headers(self.outsider)):
            response = self.client.get(
                f"{BASE}/{self.campaign.slug}", **headers
            )
            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertTrue(body["redacted"])
            self.assertFalse(body["undisclosed"])
            self.assertEqual(body["name"], self.campaign.name)
            self.assertEqual(body["tagline"], "Take Kamela")
            self.assertEqual(body["systems"], [])
            self.assertEqual(body["parties"], [])

    def test_the_feature_still_gets_the_full_page(self):
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}", **auth_headers(self.member)
        )
        self.assertFalse(response.json()["redacted"])

    def test_a_public_campaign_is_readable_without_the_feature(self):
        self.campaign.visibility = "public"
        self.campaign.save()
        response = self.client.get(f"{BASE}/{self.campaign.slug}/roster")
        self.assertEqual(response.status_code, 200)

    def test_a_negative_page_size_is_clamped_not_crashed(self):
        for limit in (-1, 0, 10_000_000):
            response = self.client.get(
                f"{BASE}/{self.campaign.slug}/killmails?limit={limit}",
                **auth_headers(self.member),
            )
            self.assertEqual(response.status_code, 200, limit)


class CampaignWriteGuardTests(TestCase):
    """Holding a feature is not the same as being in the campaign."""

    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign()
        self.member, _ = enlist(self.campaign, "member", 7101)
        grant(
            self.member,
            "view_campaign",
            "add_campaignenlistment",
            "add_campaignevent",
        )
        self.bystander = User.objects.create(username="bystander")
        grant(
            self.bystander,
            "view_campaign",
            "add_campaignenlistment",
            "add_campaignevent",
        )
        self.system = self.campaign.systems.first()

    def test_a_non_participant_cannot_report_advantage(self):
        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/systems/{self.system.id}/advantage",
            data={"our_pct": 40.0, "enemy_pct": 10.0},
            content_type="application/json",
            **auth_headers(self.bystander),
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "not_enlisted")

    def test_a_non_participant_cannot_form_a_gang(self):
        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/gangs",
            data={"ships": "Thrashers"},
            content_type="application/json",
            **auth_headers(self.bystander),
        )
        self.assertEqual(response.status_code, 403)

    def test_a_participant_can(self):
        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/gangs",
            data={"ships": "Thrashers"},
            content_type="application/json",
            **auth_headers(self.member),
        )
        self.assertEqual(response.status_code, 200)

    def test_a_finished_campaign_accepts_no_writes(self):
        self.campaign.status = CampaignStatus.COMPLETED
        self.campaign.save()
        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/gangs",
            data={"ships": "Thrashers"},
            content_type="application/json",
            **auth_headers(self.member),
        )
        self.assertEqual(response.status_code, 409)

    def test_oversized_gang_text_is_rejected_not_a_500(self):
        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/gangs",
            data={"ships": "T" * 400},
            content_type="application/json",
            **auth_headers(self.member),
        )
        self.assertEqual(response.status_code, 422)

    def test_an_out_of_range_digest_hour_is_rejected(self):
        response = self.client.post(
            f"{BASE}/{self.campaign.slug}/enlist",
            data={"digest_hour": 99999},
            content_type="application/json",
            **auth_headers(self.member),
        )
        self.assertEqual(response.status_code, 422)

    def test_readiness_refuses_an_offsite_redirect(self):
        response = self.client.get(
            f"{BASE}/readiness?redirect_url=https://evil.example/x",
            **auth_headers(self.member),
        )
        self.assertEqual(response.status_code, 200)
        for row in response.json()["characters"]:
            self.assertNotIn("evil.example", row["action_url"])


class AdvantageConsensusTests(TestCase):
    """One pilot, one vote."""

    def setUp(self):
        self.campaign = make_campaign()
        self.system = self.campaign.systems.first()
        self.loud, _ = enlist(self.campaign, "loud", 7301)
        self.quiet, _ = enlist(self.campaign, "quiet", 7302)

    def test_repeating_a_reading_does_not_outvote_the_alliance(self):
        advantage.record_reading(self.system, self.quiet, 20.0, 10.0)
        for _ in range(20):
            advantage.record_reading(self.system, self.loud, 40.0, 10.0)

        _, state_row = advantage.record_reading(
            self.system, self.loud, 40.0, 10.0
        )
        state = advantage.as_card(state_row)
        # Two pilots, so the agreed reading sits between them, not on top of
        # whoever pressed the button most.
        self.assertAlmostEqual(state["our_pct"], 30.0, places=1)

    def test_a_wild_reading_is_still_held(self):
        advantage.record_reading(self.system, self.quiet, 20.0, 10.0)
        reading, _ = advantage.record_reading(
            self.system, self.loud, 99.0, 0.0
        )
        self.assertEqual(reading.status, "held")

    def test_reporting_returns_the_reading_you_just_made(self):
        """Not the one from before it.

        Django caches a reverse one-to-one on the instance, so reading the
        state back off the system after writing it hands you the stale row.
        """
        client = Client()
        grant(self.loud, "view_campaign", "add_campaignenlistment")

        response = client.post(
            f"{BASE}/{self.campaign.slug}/systems/{self.system.id}/advantage",
            data={"our_pct": 65.0, "enemy_pct": 5.0},
            content_type="application/json",
            **auth_headers(self.loud),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["our_pct"], 65.0)
        self.assertEqual(response.json()["net_pct"], 60.0)

    def test_the_first_reading_of_a_system_is_accepted(self):
        reading, _ = advantage.record_reading(
            self.system, self.loud, 80.0, 5.0
        )
        self.assertEqual(reading.status, "accepted")


class CoverageWindowTests(TestCase):
    """The chart has to show the fighting, not the calendar."""

    def setUp(self):
        # A campaign long enough to have a quiet fortnight in it.
        self.campaign = make_campaign(
            start_at=timezone.now() - timedelta(days=40)
        )
        self.user, _ = enlist(self.campaign, "pilot", 7401)
        grant(self.user, "view_campaign")
        self.client = Client()

        # The fighting happened a fortnight ago and then stopped.
        self.when = timezone.now() - timedelta(days=14)
        for index in range(3):
            feed_killmail = make_feed_killmail(
                760 + index,
                victim_character_id=9999,
                attacker_ids=[7401],
                killmail_time=self.when + timedelta(hours=index),
            )
            attribute_feed_killmail(feed_killmail)

    def test_a_quiet_fortnight_does_not_blank_the_chart(self):
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/roster", **auth_headers(self.user)
        )
        self.assertEqual(response.status_code, 200)

        coverage = response.json()["coverage"]
        self.assertEqual(len(coverage), 24)
        self.assertTrue(
            any(row["our_active_days"] for row in coverage),
            "coverage is empty for a campaign that did its fighting earlier",
        )

    def test_the_window_ends_at_the_last_thing_that_happened(self):
        since, until = serializers.coverage_window(self.campaign, days=7)
        self.assertLessEqual(until, timezone.now())
        self.assertEqual((until - since).days, 7)
        self.assertGreaterEqual(until, self.when)

    def test_the_window_never_starts_before_the_campaign(self):
        _, until = serializers.coverage_window(self.campaign, days=7)
        self.assertGreaterEqual(until, self.campaign.start_at)
