"""Fleet attendance, which ESI only half tells us about."""

import importlib
import json
from datetime import timedelta
from unittest import mock

import factory
from django.contrib.auth.models import User
from django.db.models import signals
from django.test import Client, TestCase
from django.utils import timezone

from campaigns.helpers import campaign_day, day_bounds
from campaigns.models import (
    CampaignDailyOrder,
    CampaignKillmail,
    CampaignOrderProgress,
    CampaignParticipantDay,
)
from campaigns.services import fleets, plan, stats
from campaigns.services.attribution import attribute_feed_killmail
from campaigns.tests.helpers import (
    auth_headers,
    KAMELA,
    leave_alliance,
    make_pilot,
    make_campaign,
    make_feed_killmail,
)
from eveonline.models import EvePlayer
from fleets.tests import (
    disconnect_fleet_signals,
    setup_fleet_reference_data,
)
from fleets.models import (
    EveFleet,
    EveFleetAudience,
    EveFleetInstance,
    EveFleetInstanceMember,
)

# Migration modules are named with a number, which is not a valid import.
recount_rejoined_days = importlib.import_module(
    "campaigns.migrations.0029_recount_fleet_rejoins"
).recount_rejoined_days


class FleetAttendanceTests(TestCase):
    def setUp(self):
        self.campaign = make_campaign()
        self.user, self.character = make_pilot("pilot", 6001)
        self.today = campaign_day()
        self.start, self.end = day_bounds(self.today)

    def _fleet(self, fleet_type="standing", created_by=None):
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            return EveFleet.objects.create(
                type=fleet_type,
                start_time=self.start,
                campaign=self.campaign,
                created_by=created_by,
            )

    def _instance(self, fleet, start=None, end=None, last_updated=None):
        instance = EveFleetInstance.objects.create(
            id=fleet.id * 1000, eve_fleet=fleet, end_time=end
        )
        # start_time is auto_now_add, so it has to be set after the fact.
        EveFleetInstance.objects.filter(pk=instance.pk).update(
            start_time=start or self.start,
            last_updated=last_updated or (self.start + timedelta(hours=2)),
        )
        instance.refresh_from_db()
        return instance

    def _member(
        self,
        instance,
        character_id,
        join_time,
        system=KAMELA,
        last_seen=None,
    ):
        member = EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character_id,
            character_name="Pilot",
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=621,
            ship_name="Rifter",
            solar_system_id=system,
            solar_system_name="Kamela",
            squad_id=1,
            wing_id=1,
        )
        # join_time and updated_at are both auto fields, so the poller's
        # view of this pilot has to be written after the fact.
        EveFleetInstanceMember.objects.filter(pk=member.pk).update(
            join_time=join_time, updated_at=last_seen or join_time
        )
        member.refresh_from_db()
        return member

    def test_a_pilot_in_a_campaign_fleet_is_counted(self):
        fleet = self._fleet()
        instance = self._instance(fleet)
        self._member(instance, 6001, self.start + timedelta(minutes=10))

        rows = fleets.attendance_for_day(self.campaign, self.today)
        self.assertEqual(rows[self.user.id]["attended"], 1)
        self.assertTrue(rows[self.user.id]["standing_day"])

    def _gang_order(self):
        return CampaignDailyOrder.objects.create(
            campaign=self.campaign,
            day=self.today,
            kind=CampaignDailyOrder.Kind.GANG,
            points=30,
            params={},
            scope="all",
        )

    def _gang_order_done(self, order):
        stats.materialise_day(self.campaign, self.today)
        plan.evaluate_orders(self.campaign, self.today)
        return CampaignOrderProgress.objects.filter(
            order=order, user=self.user, completed_at__isnull=False
        ).exists()

    def test_joining_a_gang_completes_the_gang_order(self):
        order = self._gang_order()
        fc_user, _ = make_pilot("gang-fc", 6002)
        gang = self._fleet(fleet_type="gang", created_by=fc_user)
        self._member(
            self._instance(gang), 6001, self.start + timedelta(minutes=10)
        )

        self.assertTrue(self._gang_order_done(order))

    def test_forming_a_gang_completes_the_gang_order(self):
        order = self._gang_order()
        self._instance(self._fleet(fleet_type="gang", created_by=self.user))

        self.assertTrue(self._gang_order_done(order))

    def test_a_standing_fleet_does_not_complete_the_gang_order(self):
        order = self._gang_order()
        self._member(
            self._instance(self._fleet()),
            6001,
            self.start + timedelta(minutes=10),
        )

        self.assertFalse(self._gang_order_done(order))

    def test_a_fleet_with_no_campaign_does_not_count(self):
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            fleet = EveFleet.objects.create(
                type="strategic", start_time=self.start
            )
        instance = self._instance(fleet)
        self._member(instance, 6001, self.start + timedelta(minutes=10))

        self.assertEqual(
            fleets.attendance_for_day(self.campaign, self.today), {}
        )

    def test_a_pilot_who_joined_yesterday_still_counts_today(self):
        """ESI reports when someone joined, never when they left.

        A standing fleet is always up, so filtering on the join time would
        credit a pilot for exactly one day and nothing after it.
        """
        yesterday = self.today - timedelta(days=1)
        fleet = self._fleet()
        instance = self._instance(
            fleet,
            start=self.start - timedelta(days=1),
            last_updated=self.start + timedelta(hours=3),
        )
        self._member(
            instance,
            6001,
            self.start - timedelta(hours=20),
            last_seen=self.start + timedelta(hours=3),
        )

        for day in (yesterday, self.today):
            rows = fleets.attendance_for_day(self.campaign, day)
            self.assertEqual(rows[self.user.id]["attended"], 1, day)

    def test_minutes_stop_when_the_pilot_was_last_seen(self):
        """Time is counted up to the last poll that found them in the fleet."""
        fleet = self._fleet()
        instance = self._instance(fleet)
        self._member(
            instance,
            6001,
            self.start,
            last_seen=self.start + timedelta(minutes=45),
        )

        rows = fleets.attendance_for_day(self.campaign, self.today)
        self.assertEqual(rows[self.user.id]["standing_minutes"], 45)

    def test_a_pilot_who_logged_off_is_not_credited_for_later_days(self):
        """A standing fleet stays open for days; a pilot does not.

        Bounding by the fleet's lifetime would hand someone who joined once
        and never came back a full day of credit for every day after.
        """
        fleet = self._fleet()
        instance = self._instance(
            fleet,
            start=self.start - timedelta(days=2),
            last_updated=self.start + timedelta(hours=6),
        )
        self._member(
            instance,
            6001,
            self.start - timedelta(days=2),
            last_seen=self.start - timedelta(days=2, hours=-1),
        )

        rows = fleets.attendance_for_day(self.campaign, self.today)
        self.assertEqual(rows, {})

    def test_a_rejoin_keeps_the_days_before_it(self):
        """ESI moves join_time forward when a pilot drops and rejoins, on the
        same row. The day they were first seen still counts after the day
        is rebuilt."""
        yesterday = self.today - timedelta(days=1)
        fleet = self._fleet()
        instance = self._instance(
            fleet,
            start=self.start - timedelta(days=1),
            last_updated=self.start + timedelta(hours=3),
        )
        member = self._member(
            instance,
            6001,
            self.start + timedelta(hours=1),
            last_seen=self.start + timedelta(hours=3),
        )
        EveFleetInstanceMember.objects.filter(pk=member.pk).update(
            created_at=self.start - timedelta(hours=20)
        )

        rows = fleets.attendance_for_day(self.campaign, yesterday)
        self.assertEqual(rows[self.user.id]["attended"], 1)
        self.assertEqual(
            fleets.attendance_for_day(self.campaign, self.today)[self.user.id][
                "attended"
            ],
            1,
        )

    def test_the_migration_rebuilds_days_lost_to_a_rejoin(self):
        two_days_ago = self.today - timedelta(days=2)
        fleet = self._fleet()
        instance = self._instance(
            fleet,
            start=self.start - timedelta(days=2),
            last_updated=self.start + timedelta(hours=3),
        )
        member = self._member(
            instance,
            6001,
            self.start + timedelta(hours=1),
            last_seen=self.start + timedelta(hours=3),
        )
        EveFleetInstanceMember.objects.filter(pk=member.pk).update(
            created_at=self.start - timedelta(days=2, hours=-1)
        )
        # What the old rebuild left: the day before the rejoin, empty.
        CampaignParticipantDay.objects.create(
            campaign=self.campaign, user=self.user, day=two_days_ago
        )

        recount_rejoined_days(None, None)

        row = CampaignParticipantDay.objects.get(
            campaign=self.campaign, user=self.user, day=two_days_ago
        )
        self.assertEqual(row.fleets_attended, 1)
        self.assertTrue(row.standing_fleet_day)

    def test_fleet_ids_by_user_names_each_fleet_once_per_pilot(self):
        mate, _ = make_pilot("mate", 6002)
        fleet = self._fleet(fleet_type="strategic")
        instance = self._instance(fleet)
        for character_id in (6001, 6002):
            self._member(
                instance, character_id, self.start + timedelta(minutes=5)
            )

        # A pilot in the fleet who isn't ours is never counted.
        self._member(instance, 6999, self.start + timedelta(minutes=5))
        stats.materialise_days(self.campaign, [self.today])

        # Leaving the Alliance later doesn't take the fleet away.
        leave_alliance(mate)
        stats.materialise_days(self.campaign, [self.today])
        self.assertEqual(
            fleets.fleet_ids_by_user(self.campaign),
            {self.user.id: {fleet.id}, mate.id: {fleet.id}},
        )

    def test_the_corporation_fleets_board_counts_a_shared_fleet_once(self):
        mate, mate_character = make_pilot("mate", 6002)
        for user, character in (
            (self.user, self.character),
            (mate, mate_character),
        ):
            character.corporation_id = 1
            character.save()
            EvePlayer.objects.create(
                user=user, nickname=user.username, primary_character=character
            )
        instance = self._instance(self._fleet(fleet_type="strategic"))
        for character_id in (6001, 6002):
            self._member(
                instance, character_id, self.start + timedelta(minutes=5)
            )

        stats.materialise_days(self.campaign, [self.today])
        board = stats.corporation_leaderboard(
            self.campaign, metric="fleets", period="all"
        )
        self.assertEqual(
            [
                (row["corporation_id"], row["pilots"], row["value"])
                for row in board
            ],
            [(1, 2, 1.0)],
        )

    def test_a_fleet_in_a_primary_system_is_recognised(self):
        fleet = self._fleet()
        instance = self._instance(fleet)
        self._member(instance, 6001, self.start, system=KAMELA)

        rows = fleets.attendance_for_day(self.campaign, self.today)
        self.assertEqual(rows[self.user.id]["attended_primary"], 1)

    def test_a_fleet_that_never_reached_a_campaign_system_is_not_primary(self):
        fleet = self._fleet()
        instance = self._instance(fleet)
        self._member(instance, 6001, self.start, system=30002537)

        rows = fleets.attendance_for_day(self.campaign, self.today)
        self.assertEqual(rows[self.user.id]["attended_primary"], 0)

    def test_leading_a_gang_is_credited_to_the_creator(self):
        fleet = self._fleet(fleet_type="gang", created_by=self.user)
        self._instance(fleet)

        rows = fleets.attendance_for_day(self.campaign, self.today)
        self.assertEqual(rows[self.user.id]["gangs_led"], 1)
        self.assertEqual(rows[self.user.id]["led"], 0)


class FleetKillmailLinkTests(TestCase):
    def setUp(self):
        self.campaign = make_campaign()
        self.user, _ = make_pilot("pilot", 6101)
        self.today = campaign_day()
        self.start, _ = day_bounds(self.today)

    def test_a_kill_during_a_campaign_fleet_is_linked_to_it(self):
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            fleet = EveFleet.objects.create(
                type="standing",
                start_time=self.start,
                campaign=self.campaign,
            )
        instance = EveFleetInstance.objects.create(id=99001, eve_fleet=fleet)
        EveFleetInstance.objects.filter(pk=instance.pk).update(
            start_time=self.start
        )
        self._member(instance, self.start, self.start + timedelta(hours=2))

        feed_killmail = make_feed_killmail(
            701,
            victim_character_id=9999,
            attacker_ids=[6101],
            killmail_time=self.start + timedelta(hours=1),
        )
        attribute_feed_killmail(feed_killmail)

        linked = fleets.link_killmails_to_fleets(self.campaign, self.today)
        self.assertEqual(linked, 1)

        mail = CampaignKillmail.objects.get(killmail_id=701)
        self.assertEqual(mail.fleet_id, fleet.id)

    def _member(self, instance, first_seen, last_seen):
        member = EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=6101,
            character_name="Pilot",
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=621,
            ship_name="Rifter",
            solar_system_id=KAMELA,
            solar_system_name="Kamela",
            squad_id=1,
            wing_id=1,
        )
        EveFleetInstanceMember.objects.filter(pk=member.pk).update(
            join_time=first_seen, created_at=first_seen, updated_at=last_seen
        )

    def test_a_kill_after_the_pilot_left_an_open_fleet_is_solo(self):
        """A standing fleet stays open for days. A pilot who left it in the
        morning and got a kill in the evening was not flying in it."""
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            fleet = EveFleet.objects.create(
                type="standing",
                start_time=self.start,
                campaign=self.campaign,
            )
        instance = EveFleetInstance.objects.create(id=99002, eve_fleet=fleet)
        EveFleetInstance.objects.filter(pk=instance.pk).update(
            start_time=self.start
        )
        self._member(instance, self.start, self.start + timedelta(hours=1))

        feed_killmail = make_feed_killmail(
            703,
            victim_character_id=9999,
            attacker_ids=[6101],
            killmail_time=self.start + timedelta(hours=6),
        )
        attribute_feed_killmail(feed_killmail)

        self.assertEqual(
            fleets.link_killmails_to_fleets(self.campaign, self.today), 0
        )
        self.assertIsNone(
            CampaignKillmail.objects.get(killmail_id=703).fleet_id
        )

    def test_a_kill_with_no_fleet_up_is_left_alone(self):
        feed_killmail = make_feed_killmail(
            702,
            victim_character_id=9999,
            attacker_ids=[6101],
            killmail_time=timezone.now(),
        )
        attribute_feed_killmail(feed_killmail)

        self.assertEqual(
            fleets.link_killmails_to_fleets(self.campaign, self.today), 0
        )
        self.assertIsNone(
            CampaignKillmail.objects.get(killmail_id=702).fleet_id
        )


class FleetCampaignApiTests(TestCase):
    """An FC attributes a fleet to a campaign from the fleet form."""

    def setUp(self):
        # The fleets suite's own helpers: these signals would call Discord
        # and ESI, which the runner refuses during tests.
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        patcher = mock.patch(
            "fleets.helpers.schedule_fleet.send_discord_pre_ping"
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        self.client = Client()
        self.campaign = make_campaign()
        self.fc = User.objects.create(username="fc", is_superuser=True)
        self.audience = EveFleetAudience.objects.get(name="Test Audience")

    def _create(self, **overrides):
        payload = {
            "type": "strategic",
            "description": "Bleak Lands push",
            "start_time": timezone.now().isoformat(),
            "audience_id": self.audience.id,
        }
        payload.update(overrides)
        return self.client.post(
            "/api/fleets",
            data=json.dumps(payload),
            content_type="application/json",
            **auth_headers(self.fc),
        )

    def test_a_fleet_can_be_created_against_a_campaign(self):
        response = self._create(campaign_id=self.campaign.id)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["campaign_slug"], self.campaign.slug)

        fleet = EveFleet.objects.get(id=response.json()["id"])
        self.assertEqual(fleet.campaign_id, self.campaign.id)

    def test_a_fleet_without_a_campaign_is_unaffected(self):
        response = self._create()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIsNone(response.json()["campaign_id"])

    def test_a_campaign_that_is_over_is_refused(self):
        self.campaign.status = "completed"
        self.campaign.save()
        response = self._create(campaign_id=self.campaign.id)
        self.assertEqual(response.status_code, 400)

    def test_an_unknown_campaign_is_refused(self):
        response = self._create(campaign_id=999999)
        self.assertEqual(response.status_code, 400)

    def test_a_campaign_can_be_attached_and_detached_later(self):
        fleet_id = self._create().json()["id"]

        response = self.client.patch(
            f"/api/fleets/{fleet_id}",
            data=json.dumps({"campaign_id": self.campaign.id}),
            content_type="application/json",
            **auth_headers(self.fc),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            EveFleet.objects.get(id=fleet_id).campaign_id, self.campaign.id
        )

        response = self.client.patch(
            f"/api/fleets/{fleet_id}",
            data=json.dumps({"campaign_id": None}),
            content_type="application/json",
            **auth_headers(self.fc),
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(EveFleet.objects.get(id=fleet_id).campaign_id)

    def test_campaign_fleets_stay_off_the_fleet_catalog(self):
        with factory.django.mute_signals(signals.pre_save, signals.post_save):
            EveFleet.objects.create(
                type="standing",
                start_time=timezone.now(),
                campaign=self.campaign,
                audience=self.audience,
                created_by=self.fc,
            )

        response = self.client.get(
            "/api/fleets/v3?fleet_filter=recent", **auth_headers(self.fc)
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("standing", [row["type"] for row in response.json()])

    def test_re_saving_a_fleet_keeps_a_campaign_that_has_ended(self):
        """A campaign ending must not detach the fleets that fought in it."""
        fleet_id = self._create(campaign_id=self.campaign.id).json()["id"]
        self.campaign.status = "completed"
        self.campaign.save()

        response = self.client.patch(
            f"/api/fleets/{fleet_id}",
            data=json.dumps({"campaign_id": self.campaign.id}),
            content_type="application/json",
            **auth_headers(self.fc),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            EveFleet.objects.get(id=fleet_id).campaign_id, self.campaign.id
        )

    def test_moving_a_fleet_onto_a_finished_campaign_is_still_refused(self):
        fleet_id = self._create().json()["id"]
        self.campaign.status = "completed"
        self.campaign.save()

        response = self.client.patch(
            f"/api/fleets/{fleet_id}",
            data=json.dumps({"campaign_id": self.campaign.id}),
            content_type="application/json",
            **auth_headers(self.fc),
        )
        self.assertEqual(response.status_code, 400)
