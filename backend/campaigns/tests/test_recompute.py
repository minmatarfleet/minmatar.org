"""Boards are recomputed from source, so removals have to land too."""

import importlib
from datetime import timedelta
from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase
from django.utils import timezone

from campaigns.helpers import campaign_day, day_bounds
from campaigns.models import (
    CampaignAward,
    CampaignComplexCompletion,
    CampaignKillmail,
    CampaignParticipantDay,
    CampaignParticipantStat,
    CampaignSiteCompletion,
    CampaignStatus,
    CampaignSystemSnapshot,
    OperationalState,
    SiteKind,
)
from campaigns.services import awards, sites, stats
from campaigns.services.attribution import attribute_feed_killmail
from campaigns.tests.helpers import (
    leave_alliance,
    make_pilot,
    make_campaign,
    make_feed_killmail,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterFwLpPayout,
    FwPayoutEventCode,
)

# Migration modules are named with a number, which is not a valid import.
confirm_codes_and_recount = importlib.import_module(
    "campaigns.migrations.0025_confirm_complex_and_advantage_codes"
).confirm_codes_and_recount
recount_multibox_days = importlib.import_module(
    "campaigns.migrations.0028_recount_multibox_kills"
).recount_multibox_days


class RecomputeTests(TestCase):
    def setUp(self):
        self.campaign = make_campaign()
        self.user, _ = make_pilot("pilot", 8001)
        self.today = campaign_day()

    def test_a_withdrawn_kill_takes_its_points_with_it(self):
        feed_killmail = make_feed_killmail(
            801, victim_character_id=9999, attacker_ids=[8001]
        )
        attribute_feed_killmail(feed_killmail)
        stats.materialise_day(self.campaign, self.today)

        row = CampaignParticipantDay.objects.get(
            campaign=self.campaign, user=self.user, day=self.today
        )
        self.assertEqual(row.kills, 1)
        self.assertGreater(row.points, 0)

        # A sweep re-resolves the mail away: a character changed hands, or
        # the outcome turned out to be an awox.
        CampaignKillmail.objects.all().delete()
        stats.materialise_day(self.campaign, self.today)

        row.refresh_from_db()
        self.assertEqual(row.kills, 0)
        self.assertEqual(row.points, 0)
        self.assertFalse(row.active)

    def _add_alt(self, character_id):
        EveCharacter.objects.create(
            character_id=character_id,
            character_name=f"Alt {character_id}",
            user=self.user,
        )

    def _day_row(self):
        return CampaignParticipantDay.objects.get(
            campaign=self.campaign, user=self.user, day=self.today
        )

    def test_a_pilots_alts_on_one_kill_count_as_one_kill(self):
        # Scored against the pilot on a mail of the same size with two
        # outsiders, so zKill's solo flag is the same on both.
        attribute_feed_killmail(
            make_feed_killmail(
                802, victim_character_id=9999, attacker_ids=[8001, 7001, 7002]
            )
        )
        stats.materialise_day(self.campaign, self.today)
        alone = self._day_row()

        CampaignKillmail.objects.all().delete()
        for character_id in (8002, 8003):
            self._add_alt(character_id)
        attribute_feed_killmail(
            make_feed_killmail(
                803, victim_character_id=9999, attacker_ids=[8002, 8001, 8003]
            )
        )
        stats.materialise_day(self.campaign, self.today)
        boxed = self._day_row()

        self.assertEqual(boxed.kills, 1)
        self.assertEqual(boxed.final_blows, 1)
        self.assertEqual(boxed.gang_kills, 0)
        self.assertEqual(boxed.isk_destroyed, alone.isk_destroyed)
        self.assertEqual(boxed.points, alone.points)
        self.assertEqual(stats.week_kills(self.campaign), 1)

    def test_the_week_counts_a_shared_kill_once(self):
        make_pilot("wingman", 8101)
        attribute_feed_killmail(
            make_feed_killmail(
                804, victim_character_id=9999, attacker_ids=[8001, 8101]
            )
        )
        stats.materialise_day(self.campaign, self.today)

        self.assertEqual(stats.week_kills(self.campaign), 1)
        self.assertEqual(stats.week_summary(self.campaign)["kills"], 1)

    def test_the_migration_recounts_older_multibox_days(self):
        self._add_alt(8002)
        earlier = self.today - timedelta(days=3)
        attribute_feed_killmail(
            make_feed_killmail(
                805,
                victim_character_id=9999,
                attacker_ids=[8001, 8002],
                killmail_time=day_bounds(earlier)[0] + timedelta(hours=1),
            )
        )
        # The day as the old per-character count left it.
        CampaignParticipantDay.objects.create(
            campaign=self.campaign, user=self.user, day=earlier, kills=2
        )

        recount_multibox_days(None, None)

        row = CampaignParticipantDay.objects.get(
            campaign=self.campaign, user=self.user, day=earlier
        )
        self.assertEqual(row.kills, 1)

    def test_a_pod_loss_is_not_scored_and_is_not_an_active_day(self):
        """The ship loss already cost the pilot; the pod must not again."""
        feed_killmail = make_feed_killmail(
            803,
            victim_character_id=8001,
            attacker_ids=[9999],
            ship_type_id=670,
        )
        attribute_feed_killmail(feed_killmail)
        stats.materialise_day(self.campaign, self.today)

        self.assertFalse(
            CampaignParticipantDay.objects.filter(
                campaign=self.campaign, user=self.user, active=True
            ).exists()
        )


class UnconfirmedCodeTests(TestCase):
    """An unconfirmed event code is shown but must never move a standing."""

    def setUp(self):
        sites.seed_event_codes()
        # 516 ships confirmed; these tests are about the unconfirmed state.
        FwPayoutEventCode.objects.filter(event_code=516).update(
            confirmed=False
        )
        self.campaign = make_campaign()
        self.user, self.character = make_pilot("pilot", 8101)
        self.system = self.campaign.systems.first()

    def _payout(self, event_code, amount, notification_id):
        return EveCharacterFwLpPayout.objects.create(
            character=self.character,
            notification_id=notification_id,
            notification_type="FacWarLPPayoutEvent",
            occurred_at=timezone.now(),
            amount_lp=amount,
            event_code=event_code,
            location_id=self.system.solar_system_id,
        )

    def test_an_unconfirmed_advantage_site_earns_nothing(self):
        sites.attribute_payouts([self._payout(516, 10_000, 1)])
        completion = CampaignSiteCompletion.objects.get()
        self.assertFalse(completion.scored)

        stats.materialise_day(self.campaign, campaign_day())
        self.assertFalse(
            CampaignParticipantDay.objects.filter(
                campaign=self.campaign, points__gt=0
            ).exists()
        )

    def test_confirming_the_code_makes_it_count(self):
        FwPayoutEventCode.objects.filter(event_code=516).update(confirmed=True)
        sites.attribute_payouts([self._payout(516, 10_000, 2)])

        completion = CampaignSiteCompletion.objects.get()
        self.assertTrue(completion.scored)

        stats.materialise_day(self.campaign, campaign_day())
        row = CampaignParticipantDay.objects.get(campaign=self.campaign)
        self.assertGreater(row.points, 0)
        self.assertEqual(row.advantage_sites, 1)

    def test_confirming_a_code_rescores_what_it_already_covered(self):
        """Confirming is the point of the calibration table.

        The sites recorded while a code was unknown have to start counting,
        or a campaign would have to be re-run to benefit from the answer.
        """
        sites.attribute_payouts([self._payout(516, 10_000, 4)])
        self.assertFalse(CampaignSiteCompletion.objects.get().scored)

        FwPayoutEventCode.objects.filter(event_code=516).update(
            confirmed=True, site_kind=SiteKind.RENDEZVOUS_POINT
        )
        result = sites.rescore_completions(event_code=516)

        self.assertEqual(result["changed"], 1)
        completion = CampaignSiteCompletion.objects.get()
        self.assertTrue(completion.scored)
        self.assertEqual(completion.site_kind, SiteKind.RENDEZVOUS_POINT)

    def test_unconfirming_a_code_takes_the_points_back(self):
        FwPayoutEventCode.objects.filter(event_code=516).update(confirmed=True)
        sites.attribute_payouts([self._payout(516, 10_000, 5)])
        self.assertTrue(CampaignSiteCompletion.objects.get().scored)

        FwPayoutEventCode.objects.filter(event_code=516).update(
            confirmed=False
        )
        sites.rescore_completions(event_code=516)
        self.assertFalse(CampaignSiteCompletion.objects.get().scored)

    def test_the_stat_bar_ignores_unconfirmed_completions(self):
        sites.attribute_payouts([self._payout(516, 10_000, 3)])
        totals = stats.campaign_totals(self.campaign)
        self.assertEqual(totals["advantage_sites"], 0)
        self.assertEqual(totals["advantage_generated"], 0)


class ConfirmOctoberCodesTests(TestCase):
    """Sites stored while 359, 373 and 516 were unconfirmed start counting."""

    def setUp(self):
        sites.seed_event_codes()
        FwPayoutEventCode.objects.filter(
            event_code__in=[359, 373, 516]
        ).update(confirmed=False)
        self.campaign = make_campaign()
        self.user, self.character = make_pilot("pilot", 8301)
        self.system = self.campaign.systems.first()
        # Older than the two days the stats task rebuilds on its own.
        self.moment = timezone.now() - timedelta(days=3)

    def _payout(self, event_code, amount, notification_id):
        return EveCharacterFwLpPayout.objects.create(
            character=self.character,
            notification_id=notification_id,
            notification_type="FacWarLPPayoutEvent",
            occurred_at=self.moment,
            amount_lp=amount,
            event_code=event_code,
            location_id=self.system.solar_system_id,
            ref_id=9610 if event_code != 516 else None,
        )

    def test_confirming_counts_complexes_and_advantage_on_older_days(self):
        sites.attribute_payouts(
            [
                self._payout(359, 26_250, 1),
                self._payout(373, 22_500, 2),
                self._payout(516, 10_000, 3),
            ]
        )
        day = campaign_day(self.moment)
        stats.materialise_day(self.campaign, day)
        self.assertEqual(stats.campaign_totals(self.campaign)["complexes"], 0)

        confirm_codes_and_recount(None, None)

        self.assertFalse(
            CampaignSiteCompletion.objects.filter(scored=False).exists()
        )
        row = CampaignParticipantDay.objects.get(
            campaign=self.campaign, user=self.user, day=day
        )
        self.assertEqual(row.complexes, 2)
        self.assertEqual(row.advantage_sites, 1)
        self.assertGreater(row.advantage_generated, 0)
        totals = stats.campaign_totals(self.campaign)
        self.assertEqual(totals["complexes"], 2)
        self.assertGreater(totals["advantage_generated"], 0)
        self.assertEqual(
            CampaignParticipantStat.objects.get(
                campaign=self.campaign, user=self.user
            ).complexes,
            2,
        )

    def test_a_code_relabelled_by_hand_is_left_alone(self):
        FwPayoutEventCode.objects.filter(event_code=373).update(
            site_kind=SiteKind.BATTLEFIELD
        )
        confirm_codes_and_recount(None, None)
        self.assertFalse(
            FwPayoutEventCode.objects.get(event_code=373).confirmed
        )


class LatePayoutTests(TestCase):
    """Pilots in one plex are polled at different times."""

    def setUp(self):
        sites.seed_event_codes()
        self.campaign = make_campaign()
        self.user_one, self.char_one = make_pilot("one", 8201)
        self.user_two, self.char_two = make_pilot("two", 8202)
        self.system = self.campaign.systems.first()
        self.moment = timezone.now() - timedelta(minutes=30)

        CampaignSystemSnapshot.objects.create(
            campaign_system=self.system,
            captured_at=self.moment - timedelta(minutes=5),
            victory_points=1500,
            victory_points_threshold=3000,
            contested_percent=50.0,
            operational_state=OperationalState.FRONTLINE,
        )

    def _payout(self, character, notification_id):
        # A 15,000 base plex at 50% contest on a frontline, split two ways.
        return EveCharacterFwLpPayout.objects.create(
            character=character,
            notification_id=notification_id,
            notification_type="FacWarLPPayoutEvent",
            occurred_at=self.moment,
            amount_lp=5_625,
            event_code=371,
            location_id=self.system.solar_system_id,
            ref_id=44_444,
        )

    def test_a_second_pilots_payout_joins_the_same_complex(self):
        """One plex, two pilots, two polls, still one complex.

        With only one payout in hand the inference already deduces a second
        pilot was inside, because 5,625 LP fits no tier on its own. What the
        late payout must not do is create a second complex, or leave the
        first one recorded as a solo capture.
        """
        sites.attribute_payouts([self._payout(self.char_one, 11)])
        sites.build_complex_completions(since_hours=6)

        completion = CampaignComplexCompletion.objects.get()
        self.assertEqual(completion.base_lp_tier, 15_000)
        first_payout_count = CampaignSiteCompletion.objects.filter(
            complex=completion
        ).count()
        self.assertEqual(first_payout_count, 1)

        # The other pilot's notification lands on the next poll.
        sites.attribute_payouts([self._payout(self.char_two, 12)])
        sites.build_complex_completions(since_hours=6)

        self.assertEqual(CampaignComplexCompletion.objects.count(), 1)
        completion.refresh_from_db()
        self.assertEqual(completion.split_count, 2)
        self.assertEqual(completion.base_lp_tier, 15_000)
        self.assertEqual(
            CampaignSiteCompletion.objects.filter(
                complex=completion, site_kind=SiteKind.COMPLEX
            ).count(),
            2,
        )


class AwardTests(TestCase):
    """The three awards at the end of a campaign."""

    def setUp(self):
        self.campaign = make_campaign()
        self.hunter, _ = make_pilot("hunter", 8301)
        self.plexer, _ = make_pilot("plexer", 8302)
        self.week_start = campaign_day() - timedelta(
            days=(campaign_day().weekday() - 3) % 7
        )

        CampaignParticipantDay.objects.create(
            campaign=self.campaign,
            user=self.hunter,
            day=self.week_start,
            kills=12,
            points=200,
            active=True,
        )
        CampaignParticipantDay.objects.create(
            campaign=self.campaign,
            user=self.plexer,
            day=self.week_start,
            complexes=9,
            points=150,
            active=True,
        )

    def test_campaign_awards_are_decided_from_the_roll_ups(self):
        stats.rebuild_stats(self.campaign)
        self.assertGreaterEqual(awards.close_campaign(self.campaign), 1)
        winners = {
            award.label: award.user_id
            for award in CampaignAward.objects.filter(campaign=self.campaign)
        }
        self.assertEqual(winners["Top Scorer"], self.hunter.id)
        self.assertEqual(winners["Plexer"], self.plexer.id)

    def test_closing_twice_awards_once(self):
        stats.rebuild_stats(self.campaign)
        awards.close_campaign(self.campaign)
        self.assertEqual(awards.close_campaign(self.campaign), 0)


class ZeroOutTests(TestCase):
    """Clearing a withdrawn day must not clear what it does not own."""

    def setUp(self):
        self.campaign = make_campaign()
        self.user, _ = make_pilot("quartermaster", 8501)
        self.today = campaign_day()

    def test_every_counter_this_function_writes_is_cleared(self):
        feed_killmail = make_feed_killmail(
            901, victim_character_id=9999, attacker_ids=[8501]
        )
        attribute_feed_killmail(feed_killmail)
        stats.materialise_day(self.campaign, self.today)
        CampaignKillmail.objects.all().delete()
        stats.materialise_day(self.campaign, self.today)

        row = CampaignParticipantDay.objects.get(
            campaign=self.campaign, user=self.user, day=self.today
        )
        for field in stats.owned_day_counters():
            self.assertFalse(getattr(row, field), field)

    def test_community_layer_columns_are_left_alone(self):
        """Supply and corp-project figures are written by other code."""
        CampaignParticipantDay.objects.create(
            campaign=self.campaign,
            user=self.user,
            day=self.today,
            supply_isk_delivered=5_000_000,
            points=10,
            active=True,
        )
        stats.materialise_day(self.campaign, self.today)

        row = CampaignParticipantDay.objects.get(
            campaign=self.campaign, user=self.user, day=self.today
        )
        self.assertEqual(row.supply_isk_delivered, 5_000_000)
        self.assertEqual(row.points, 0)


class MaterialisationOrderTests(TestCase):
    """Points must be a function of the activity, not of processing order."""

    def setUp(self):
        self.campaign = make_campaign()
        self.user, _ = make_pilot("nightly", 8601)
        self.today = campaign_day()
        self.days = [
            self.today - timedelta(days=offset) for offset in (2, 1, 0)
        ]

        for index, day in enumerate(self.days):
            start, _ = day_bounds(day)
            feed_killmail = make_feed_killmail(
                950 + index,
                victim_character_id=9000 + index,
                attacker_ids=[8601],
                killmail_time=start + timedelta(hours=1),
            )
            attribute_feed_killmail(feed_killmail)

    def _points(self):
        return {
            row.day: row.points
            for row in CampaignParticipantDay.objects.filter(
                campaign=self.campaign
            )
        }

    def test_a_window_scores_the_same_whichever_end_you_pass_in(self):
        """The contribution-mix bonus is read from the days before it.

        Walking a window backwards scores the older days as if the ones
        before them had never happened, so the first pass under-awards and
        every later recompute quietly rewrites history. materialise_days
        sorts so a caller cannot get this wrong.
        """
        stats.materialise_days(self.campaign, self.days)
        ascending = self._points()

        CampaignParticipantDay.objects.all().delete()
        stats.materialise_days(self.campaign, list(reversed(self.days)))

        self.assertEqual(ascending, self._points())

    def test_rebuilding_the_whole_campaign_changes_nothing(self):
        stats.materialise_days(self.campaign, self.days)
        before = self._points()

        stats.materialise_days(self.campaign, self.days)
        self.assertEqual(before, self._points())

    def test_materialise_recent_walks_oldest_first(self):
        stats.materialise_recent(self.campaign, days=3)
        first_pass = self._points()

        stats.materialise_recent(self.campaign, days=3)
        self.assertEqual(first_pass, self._points())


class RecountTests(TestCase):
    """``recount_campaign``: the whole campaign, for everyone who counts."""

    def setUp(self):
        self.campaign = make_campaign()
        self.old = timezone.now() - timedelta(days=5)
        make_feed_killmail(
            990,
            victim_character_id=9999,
            attacker_ids=[8701],
            killmail_time=self.old,
        )
        self.user, _ = make_pilot("late", 8701)

    def _kills(self):
        return CampaignParticipantDay.objects.filter(
            campaign=self.campaign, user=self.user
        ).values_list("day", "kills")

    def test_kills_from_the_first_days_are_counted_once(self):
        for _ in range(2):
            call_command("recount_campaign", "test-push", stdout=StringIO())
        self.assertEqual(list(self._kills()), [(campaign_day(self.old), 1)])

    def test_a_pilot_who_left_keeps_what_was_counted(self):
        call_command("recount_campaign", "test-push", stdout=StringIO())
        leave_alliance(self.user)
        call_command("recount_campaign", "test-push", stdout=StringIO())
        self.assertEqual(list(self._kills()), [(campaign_day(self.old), 1)])

    def test_a_kill_stays_a_kill_when_the_victim_joins_us(self):
        call_command("recount_campaign", "test-push", stdout=StringIO())
        victim, _ = make_pilot("former_enemy", 9999)
        call_command("recount_campaign", "test-push", stdout=StringIO())
        self.assertEqual(list(self._kills()), [(campaign_day(self.old), 1)])
        self.assertFalse(
            CampaignParticipantDay.objects.filter(user=victim).exists()
        )

    def test_a_finished_campaign_is_left_alone(self):
        self.campaign.status = CampaignStatus.COMPLETED
        self.campaign.save()
        with self.assertRaises(CommandError):
            call_command("recount_campaign", "test-push", stdout=StringIO())
