"""The hourly job that posts each group's daily fleet roundup."""

from datetime import date, datetime, timezone as dt_timezone
from unittest.mock import patch

from django.db.models import signals
from django.test import override_settings

from app.test import TestCase
from discord.models import DiscordGuild
from eveonline.models import EveCorporation
from fleets.models import EveFleet
from fleets.helpers.group_roundup import roundup_fleets
from tribes.models import TribeGroup, TribeGroupCorporationFollow
from tribes.tasks import post_group_fleet_roundups
from tribes.tests.publishing_fixtures import (
    associates,
    GROUP_CHANNEL_ID,
    add_member,
    make_tribe_group,
    make_user,
)

DESTINATIONS = "tribes.helpers.fleet_post_destinations"


def eve(day: int, hour: int) -> datetime:
    return datetime(2026, 12, day, hour, 0, tzinfo=dt_timezone.utc)


def setUpModule():
    signals.post_save.disconnect(
        sender=EveFleet, dispatch_uid="update_fleet_schedule_on_save"
    )


def tearDownModule():
    # pylint: disable-next=import-outside-toplevel
    from fleets.signals import update_fleet_schedule_on_save

    signals.post_save.connect(
        update_fleet_schedule_on_save,
        sender=EveFleet,
        dispatch_uid="update_fleet_schedule_on_save",
    )


@override_settings(DISCORD_FLEET_EMOJIS={})
@patch(f"{DESTINATIONS}.on_commit_enqueue")
@patch(f"{DESTINATIONS}.queue_channel_message")
class GroupRoundupTaskTests(TestCase):
    def setUp(self):
        super().setUp()
        self.group = make_tribe_group(
            name="Mining",
            code="industry.mining",
            roundup_enabled=True,
            roundup_hour=20,
        )
        fc = make_user("miner_fc")
        add_member(self.group, fc)
        self.fc = fc
        self.fleet = EveFleet.objects.create(
            type="non_strategic",
            description="Mining op",
            start_time=eve(2, 18),
            created_by=fc,
            host_group=self.group,
            status="pending",
        )

    def run_at(self, when):
        with patch("tribes.tasks.timezone.now", return_value=when):
            post_group_fleet_roundups()
        self.group.refresh_from_db()

    def test_posts_at_hour(self, queue, enqueue):
        self.run_at(eve(1, 20))
        queue.assert_called_once()
        self.assertEqual(queue.call_args.args[0], GROUP_CHANNEL_ID)
        payload = queue.call_args.kwargs["payload"]
        self.assertTrue(payload["content"].startswith("### Mining fleets"))
        self.assertEqual(payload["flags"], 4096)
        self.assertEqual(self.group.roundup_last_sent_on, date(2026, 12, 1))
        enqueue.assert_not_called()

    def test_not_before_hour(self, queue, enqueue):
        self.run_at(eve(1, 19))
        queue.assert_not_called()
        self.assertIsNone(self.group.roundup_last_sent_on)

    def test_missed_hour_posts_once_later(self, queue, enqueue):
        self.run_at(eve(1, 21))
        self.run_at(eve(1, 22))
        self.run_at(eve(1, 23))
        queue.assert_called_once()
        self.run_at(eve(2, 20))
        self.assertEqual(queue.call_count, 1)  # nothing in days 3-7

    def test_disabled_group_never_posts(self, queue, enqueue):
        self.group.roundup_enabled = False
        self.group.save()
        self.run_at(eve(1, 20))
        queue.assert_not_called()

    def test_archived_or_fleetless_group_never_posts(self, queue, enqueue):
        for fields in ({"is_active": False}, {"fleets_enabled": False}):
            with self.subTest(**fields):
                TribeGroup.objects.filter(pk=self.group.pk).update(
                    **{"is_active": True, "fleets_enabled": True, **fields}
                )
                self.run_at(eve(1, 20))
                queue.assert_not_called()
        TribeGroup.objects.filter(pk=self.group.pk).update(
            is_active=True, fleets_enabled=True
        )
        self.group.tribe.is_active = False
        self.group.tribe.save()
        self.run_at(eve(1, 20))
        queue.assert_not_called()

    def test_one_failing_group_does_not_stop_the_others(self, queue, enqueue):
        other = make_tribe_group(
            name="Ice",
            code="industry.ice",
            role_id=None,
            group_channel_id=555000333,
            roundup_enabled=True,
            roundup_hour=20,
        )
        EveFleet.objects.create(
            type="non_strategic",
            description="Ice op",
            start_time=eve(2, 19),
            host_group=other,
            status="pending",
        )
        real = roundup_fleets

        def flaky(group, today):
            if group.pk == self.group.pk:
                raise RuntimeError("bad group")
            return real(group, today)

        with patch("fleets.helpers.group_roundup.roundup_fleets", flaky):
            self.run_at(eve(1, 20))
        queue.assert_called_once()
        self.assertEqual(queue.call_args.args[0], 555000333)
        # The failing group isn't marked, so the next run retries it.
        self.assertIsNone(self.group.roundup_last_sent_on)
        other.refresh_from_db()
        self.assertEqual(other.roundup_last_sent_on, date(2026, 12, 1))

    def test_no_fleets_marks_day_without_post(self, queue, enqueue):
        self.run_at(eve(3, 20))
        queue.assert_not_called()
        self.assertEqual(self.group.roundup_last_sent_on, date(2026, 12, 3))

    def approved_follow(self):
        corporation = EveCorporation.objects.create(
            corporation_id=98838663,
            name="M-EXC",
            discord_guild=DiscordGuild.objects.create(guild_id=4100, name="M"),
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
            alliance=associates(),
        )
        return TribeGroupCorporationFollow.objects.create(
            tribe_group=self.group,
            corporation=corporation,
            channel_id=880000111,
            status=TribeGroupCorporationFollow.STATUS_APPROVED,
        )

    def test_members_only_fleets_stay_in_the_group(self, queue, enqueue):
        # The setUp fleet is members-only: the group's channel lists it, a
        # corporation channel gets no roundup at all.
        self.approved_follow()
        self.run_at(eve(1, 20))
        queue.assert_called_once()
        self.assertIn("Mining", queue.call_args.kwargs["payload"]["content"])
        enqueue.assert_not_called()

    def test_corp_roundup_lists_only_fleets_open_to_alliance(
        self, queue, enqueue
    ):
        follow = self.approved_follow()
        EveFleet.objects.create(
            type="non_strategic",
            objective="Open ice belt",
            start_time=eve(3, 18),
            created_by=self.fc,
            host_group=self.group,
            status="pending",
            open_to_alliance=True,
        )
        self.fleet.objective = "Members belt"
        self.fleet.save()
        self.run_at(eve(1, 20))

        group_content = queue.call_args.kwargs["payload"]["content"]
        self.assertIn("Members belt", group_content)
        self.assertIn("Open ice belt", group_content)
        enqueue.assert_called_once()
        follow_id, corp_payload = enqueue.call_args.args[1][:2]
        self.assertEqual(follow_id, follow.id)
        self.assertIn("Open ice belt", corp_payload["content"])
        self.assertNotIn("Members belt", corp_payload["content"])
        self.assertEqual(corp_payload["flags"], 4096)

    def test_roundup_reaches_approved_corp(self, queue, enqueue):
        self.fleet.open_to_alliance = True
        self.fleet.save()
        corporation = EveCorporation.objects.create(
            corporation_id=98838663,
            name="M-EXC",
            discord_guild=DiscordGuild.objects.create(guild_id=4100, name="M"),
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
            alliance=associates(),
        )
        follow = TribeGroupCorporationFollow.objects.create(
            tribe_group=self.group,
            corporation=corporation,
            channel_id=880000111,
            status=TribeGroupCorporationFollow.STATUS_APPROVED,
        )
        self.run_at(eve(1, 20))
        queue.assert_called_once()
        args = enqueue.call_args.args[1]
        self.assertEqual(args[0], follow.id)
        self.assertEqual(args[1]["flags"], 4096)
        self.assertEqual(args[1]["allowed_mentions"], {"parse": []})
