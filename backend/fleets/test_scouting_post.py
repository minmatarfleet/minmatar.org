"""The one scouting post of a fleet in Recon's channel, its buttons and its
reminders (docs/fleets/scouting.md)."""

from datetime import timedelta
from unittest.mock import patch

import requests
from django.utils import timezone

from app.testing import make_token
from discord.models import DiscordUser
from fleets.helpers import scouting_post
from fleets.helpers.scouting_message import (
    MAX_COMPONENTS,
    count_components,
)
from fleets.models import (
    EveFleet,
    EveFleetInvite,
    EveFleetScoutPost,
    EveFleetScoutReport,
    EveFleetScoutRequest,
)
from fleets.test_scouting import FEATURES, FRAT, ScoutingTestCase
from fleets.tasks import delete_scout_post
from notifications.models import NotificationDelivery
from tribes.models import TribeGroup

RECON, OTHER = 555, 777
PING = "<@&42>"


def refused(status):
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(response=response)


class FakeDiscord:
    """Channels as {message id: payload}, and every call in order."""

    def __init__(self):
        self.messages, self.calls, self.fail = {}, [], {}

    def _call(self, name, *args):
        self.calls.append((name, *args))
        if self.fail.get(name):
            raise self.fail[name]

    def create_message(self, channel_id, payload):
        self._call("create", channel_id)
        pk = 9000 + len(self.calls)
        self.messages[pk] = payload
        response = requests.Response()
        response.json = lambda: {"id": str(pk)}
        return response

    def update_message(self, channel_id, message_id, payload):
        self._call("edit", channel_id)
        self.messages[message_id] = payload

    def delete_message(self, channel_id, message_id):
        self._call("delete", channel_id)
        self.messages.pop(message_id)


def texts(components):
    for component in components:
        if "content" in component:
            yield component["content"]
        yield from texts(component.get("components", []))


def presses(components):
    """The label, or the menu's options, of each thing to press."""
    for component in components:
        if "custom_id" in component:
            yield component["custom_id"]
        if "accessory" in component:
            yield from presses([component["accessory"]])
        yield from presses(component.get("components", []))


class PostTestCase(ScoutingTestCase):
    def setUp(self):
        super().setUp()
        self.discord = FakeDiscord()
        self.patch(
            "fleets.helpers.scouting_post.DiscordClient", lambda: self.discord
        )
        self.patch(
            "fleets.helpers.scouting_post.group_role_mention",
            lambda group: PING,
        )
        for index, (name, user) in enumerate(self.users.items()):
            DiscordUser.objects.create(
                id=100 + index, discord_tag=name, user=user
            )

    def discord_id(self, who):
        return DiscordUser.objects.get(user=self.users[who]).pk

    def sync(self):
        self.discord.calls.clear()
        scouting_post.sync(self.fleet.pk)
        return [name for name, *_ in self.discord.calls]

    def tick(self):
        """What happens each minute."""
        self.discord.calls.clear()
        with patch(
            "fleets.tasks.sync_scout_post.delay",
            side_effect=scouting_post.sync,
        ):
            scouting_post.run_due()
        return [name for name, *_ in self.discord.calls]

    def payload(self):
        self.assertEqual(1, len(self.discord.messages))
        return next(iter(self.discord.messages.values()))

    def text(self):
        return "\n".join(texts(self.payload()["components"]))

    def pressable(self):
        return list(presses(self.payload()["components"]))

    @property
    def post(self):
        return EveFleetScoutPost.objects.get(eve_fleet=self.fleet)

    def starts_in(self, **delta):
        EveFleet.objects.filter(pk=self.fleet.pk).update(
            start_time=timezone.now() + timedelta(**delta)
        )

    def asked_days_ago(self):
        EveFleetScoutPost.objects.update(
            created_at=timezone.now() - timedelta(days=3)
        )

    def ask_quietly(self, name):
        """An ask the post wasn't told about."""
        EveFleetScoutRequest.objects.create(
            eve_fleet=self.fleet, solar_system_id=1, name=name
        )

    def frat(self):
        return EveFleetScoutRequest.objects.create(
            eve_fleet=self.fleet, alliance_id=FRAT, name="Fraternity."
        )


class OnePostTests(PostTestCase):
    def test_a_second_ask_edits_the_first_post(self):
        self.ask(other="Auga")
        self.assertEqual(["create"], self.sync())
        self.ask(other="Siseide")
        self.assertEqual(["edit"], self.sync())
        self.assertIn("**Auga**", self.text())
        self.assertIn("**Siseide**", self.text())
        self.assertIn("Scouting for Hold the line", self.text())
        self.assertIn("Pilot fc", self.text())
        self.assertEqual([], self.sync())

    def test_it_never_names_the_structure(self):
        self.ask(f"timer:{self.timer().pk}")
        self.sync()
        for secret in ("Fortizar", "Hidden name", "armor"):
            self.assertNotIn(secret, str(self.payload()))

    def test_only_ping_them_now_pings_and_moves_the_post(self):
        self.ask(other="Auga")
        self.sync()
        self.assertNotIn(PING, self.text())
        self.assertEqual({"parse": []}, self.payload()["allowed_mentions"])
        self.ask(other="Siseide", ping=True)
        self.assertEqual(["delete", "create"], self.sync())
        self.assertIn(PING, self.text())
        self.assertEqual(["42"], self.payload()["allowed_mentions"]["roles"])
        # The next edit is quiet, and the minute's look finds nothing to do.
        self.assertEqual([], self.tick())
        self.ask(other="Huola")
        self.assertEqual(["edit"], self.sync())
        self.assertNotIn(PING, self.text())

    def test_taken_handed_back_and_taken_back(self):
        pk = self.asked()
        self.sync()
        self.assertEqual([f"fleet_scout_take:{pk}"], self.pressable())
        self.take(pk)
        self.assertEqual(["edit"], self.sync())
        scout = f"<@{self.discord_id('scout')}>"
        self.assertIn(f"{scout} is on it", self.text())
        self.assertEqual([], self.pressable())
        self.call("scout", "delete", f"/{pk}/claim")
        self.sync()
        self.assertEqual([f"fleet_scout_take:{pk}"], self.pressable())
        # With nothing left to scout the post goes, and a new ask posts again.
        self.call("fc", "delete", f"/{pk}")
        self.assertEqual(["delete"], self.sync())
        self.assertEqual({}, self.discord.messages)
        self.asked()
        self.assertEqual(["create"], self.sync())

    def test_reports_show_the_result_and_never_the_note(self):
        pk, frat = self.asked(), self.frat().pk
        for request in (pk, frat):
            self.take(request)
        pilots = [("Pilot A", FRAT, "hostile"), ("Pilot B", FRAT, "hostile")]
        self.send(pk, *pilots, note="Two on the gate")
        self.send(frat, *pilots, system="Vard")
        self.sync()
        self.assertIn("**Siseide** 2 hostile", self.text())
        self.assertIn("**Fraternity.** 2 in Vard", self.text())
        self.assertNotIn("gate", str(self.payload()))
        self.send(pk, nobody=True)
        self.send(frat, nobody=True)
        self.sync()
        self.assertIn("**Siseide** nobody there", self.text())
        self.assertIn("**Fraternity.** no sign of them", self.text())

    def test_the_tribes_channel_gets_no_results(self):
        TribeGroup.objects.filter(pk=self.group.pk).update(
            discord_channel_id=None
        )
        type(self.group.tribe).objects.filter(pk=self.group.tribe_id).update(
            discord_channel_id=OTHER
        )
        pk = self.asked()
        self.take(pk)
        self.send(pk, ("Pilot A", FRAT, "hostile"))
        self.sync()
        self.assertEqual([("create", OTHER)], self.discord.calls)
        self.assertNotIn("hostile", self.text())
        self.assertIn("reported", self.text())

    def test_changes_to_the_fleet_show_within_a_minute(self):
        self.ask(other="Auga")
        self.sync()
        self.assertEqual([], self.tick())
        EveFleet.objects.filter(pk=self.fleet.pk).update(
            objective="Take [the] **line** @everyone"
        )
        self.assertEqual(["edit"], self.tick())
        self.assertIn(r"Take \[the\] \*\*line\*\*", self.text())
        self.assertEqual({"parse": []}, self.payload()["allowed_mentions"])

    def test_a_fleet_that_turns_private_loses_its_post(self):
        self.ask(other="Auga")
        self.sync()
        EveFleet.objects.filter(pk=self.fleet.pk).update(invite_only=True)
        self.assertEqual(["delete"], self.tick())
        self.ask(other="Siseide", ping=True)
        self.assertEqual([], self.sync())

    def test_a_deleted_fleet_takes_its_post_along(self):
        self.ask(other="Auga")
        self.sync()
        message_id = self.post.message_id
        with (
            patch("fleets.tasks.discord_client", self.discord),
            patch(
                "fleets.tasks.delete_scout_post.apply_async",
                side_effect=lambda args: delete_scout_post(*args),
            ) as queued,
            self.captureOnCommitCallbacks(execute=True),
        ):
            self.fleet.delete()
        queued.assert_called_once_with(args=(RECON, message_id))
        self.assertEqual({}, self.discord.messages)


class FleetOverTests(PostTestCase):
    def test_the_results_stay_without_buttons(self):
        pk = self.asked()
        self.ask(other="Auga")
        self.take(pk)
        self.send(pk, nobody=True)
        self.sync()
        EveFleet.objects.filter(pk=self.fleet.pk).update(status="complete")
        self.assertEqual(["edit"], self.tick())
        self.assertIn("Fleet over", self.text())
        self.assertIn("**Siseide** nobody there", self.text())
        self.assertNotIn("Auga", self.text())
        self.assertEqual([], self.pressable())
        self.assertTrue(self.post.closed)
        self.assertEqual([], self.tick())

    def test_without_results_the_post_goes(self):
        self.ask(other="Auga")
        self.sync()
        EveFleet.objects.filter(pk=self.fleet.pk).update(status="cancelled")
        self.assertEqual(["delete"], self.tick())
        self.assertTrue(self.post.closed)

    def test_a_fleet_moved_after_its_day_has_its_post_again(self):
        self.ask(other="Auga")
        self.sync()
        self.starts_in(hours=-25)
        self.assertEqual(["delete"], self.tick())
        self.starts_in(days=1, hours=1)
        self.assertEqual(["create"], self.tick())


class SizeTests(PostTestCase):
    def add(self, count, name="System {}", **fields):
        EveFleetScoutRequest.objects.bulk_create(
            EveFleetScoutRequest(
                eve_fleet=self.fleet,
                solar_system_id=1000
                + EveFleetScoutRequest.objects.count()
                + n,
                name=name.format(n),
                active_at=timezone.now(),
                **fields,
            )
            for n in range(count)
        )

    def check(self):
        components = self.payload()["components"]
        self.assertLessEqual(count_components(components), MAX_COMPONENTS)
        self.assertLessEqual(len("".join(texts(components))), 4000)

    def test_ten_buttons_with_scouts_and_a_ping_fit(self):
        self.add(1, taken_by=self.users["scout"])
        self.add(9)
        self.ask(other="Auga", ping=True)
        self.sync()
        self.assertEqual(10, len(self.pressable()))
        self.assertIn(PING, self.text())
        self.check()

    def test_eleven_become_one_menu(self):
        self.add(10)
        self.ask(other="Auga")
        self.sync()
        self.assertEqual(
            [f"fleet_scout_menu:{self.fleet.pk}"], self.pressable()
        )
        self.check()

    def test_fifty_long_names_fit(self):
        self.add(24, "Taken " + "x" * 200, taken_by=self.users["scout"])
        self.add(25, "Open {} " + "_" * 200)
        self.ask(other="Auga")
        self.sync()
        self.assertIn(" more", self.text())
        self.check()


class DiscordTroubleTests(PostTestCase):
    def test_an_edit_that_fails_is_tried_again(self):
        self.ask(other="Auga")
        self.sync()
        self.ask(other="Siseide")
        self.discord.fail = {"edit": refused(503)}
        with self.assertLogs("fleets.helpers.scouting_post", "WARNING"):
            self.assertEqual(["edit"], self.sync())
        self.discord.fail = {}
        self.assertEqual(["edit"], self.tick())
        self.assertIn("Siseide", self.text())

    def test_a_post_that_may_have_arrived_is_not_sent_twice(self):
        self.ask(other="Auga")
        self.discord.fail = {"create": requests.ReadTimeout()}
        with self.assertLogs("fleets.helpers.scouting_post", "ERROR"):
            self.sync()
        self.discord.fail = {}
        self.assertEqual([], self.tick())
        self.ask(other="Siseide")
        self.assertEqual(["create"], self.sync())

    def test_a_ping_waits_for_discord(self):
        self.ask(other="Auga", ping=True)
        self.discord.fail = {"create": refused(429)}
        with self.assertLogs("fleets.helpers.scouting_post", "WARNING"):
            self.sync()
        self.discord.fail = {}
        self.assertEqual(["create"], self.tick())
        self.assertIn(PING, self.text())

    def test_a_deleted_post_comes_back_with_the_next_change(self):
        self.ask(other="Auga")
        self.sync()
        self.discord.messages.clear()
        self.assertEqual([], self.tick())
        self.ask(other="Siseide")
        self.discord.fail = {"edit": refused(404)}
        self.assertEqual(["edit", "create"], self.sync())
        self.assertIn("Siseide", self.text())

    def test_a_refused_post_still_goes_and_still_ends(self):
        self.ask(other="Auga")
        self.sync()
        EveFleetScoutPost.objects.update(failed=True)
        self.ask_quietly("Siseide")
        self.assertEqual([], self.tick())
        EveFleet.objects.filter(pk=self.fleet.pk).update(invite_only=True)
        self.assertEqual(["delete"], self.tick())
        EveFleet.objects.filter(pk=self.fleet.pk).update(status="complete")
        self.assertEqual([], self.tick())
        self.assertTrue(self.post.closed)

    def test_a_channel_the_bot_lost_does_not_stop_the_new_one(self):
        self.ask(other="Auga")
        self.sync()
        TribeGroup.objects.filter(pk=self.group.pk).update(
            discord_channel_id=OTHER
        )
        self.ask(other="Siseide", ping=True)
        self.discord.fail = {"delete": refused(403)}
        self.sync()
        self.assertEqual(
            [("delete", RECON), ("create", OTHER)], self.discord.calls
        )
        self.assertEqual(OTHER, self.post.channel_id)

    def test_a_fleet_deleted_while_posting_leaves_nothing(self):
        self.ask(other="Auga")
        create = self.discord.create_message

        def slow(channel_id, payload):
            EveFleetScoutPost.objects.all().delete()
            return create(channel_id, payload)

        self.discord.create_message = slow
        self.assertEqual(["create", "delete"], self.sync())
        self.assertEqual({}, self.discord.messages)

    def test_a_reminder_is_not_sent_hours_late(self):
        self.ask(other="Auga")
        self.sync()
        EveFleetScoutPost.objects.update(
            ping_due_at=timezone.now() - timedelta(hours=1), ping_reminds=True
        )
        self.assertEqual([], self.sync())
        self.assertIsNone(self.post.ping_due_at)

    def test_one_sender_at_a_time(self):
        self.ask(other="Auga")
        EveFleetScoutPost.objects.update(sending_at=timezone.now())
        self.assertEqual([], self.sync())

    def test_a_change_during_a_send_is_sent_too(self):
        self.ask(other="Auga")
        create = self.discord.create_message

        def slow(channel_id, payload):
            self.ask(other="Siseide")
            return create(channel_id, payload)

        self.discord.create_message = slow
        self.assertEqual(["create", "edit"], self.sync())
        self.assertIn("Siseide", self.text())


class ChannelReminderTests(PostTestCase):
    def setUp(self):
        super().setUp()
        self.starts_in(hours=24)
        self.pk = self.asked()
        self.sync()
        self.asked_days_ago()

    def test_a_day_and_two_hours_before_while_one_is_open(self):
        for before in ({"hours": 24}, {"hours": 2}):
            self.starts_in(**before)
            self.assertEqual(["delete", "create"], self.tick())
            self.assertIn(f"{PING} 1 still needs a scout", self.text())
            self.assertEqual([], self.tick())
            EveFleetScoutPost.objects.update(
                pinged_at=timezone.now() - timedelta(hours=2)
            )

    def test_not_a_minute_early_nor_long_after(self):
        for minutes in (24 * 60 + 2, 23 * 60, 121, 60):
            self.starts_in(minutes=minutes)
            self.assertNotIn("create", self.tick())

    def test_nothing_when_every_one_is_taken(self):
        self.take(self.pk)
        self.sync()
        self.assertEqual([], self.tick())
        # That moment has passed, also once it is handed back.
        self.call("scout", "delete", f"/{self.pk}/claim")
        self.assertEqual(["edit"], self.tick())

    def test_not_within_an_hour_of_another_ping(self):
        EveFleetScoutPost.objects.update(
            pinged_at=timezone.now() - timedelta(minutes=50)
        )
        self.assertEqual([], self.tick())

    def test_a_fleet_that_was_just_asked_for_waits_for_the_next(self):
        EveFleetScoutPost.objects.update(created_at=timezone.now())
        self.starts_in(hours=23, minutes=59)
        self.assertNotIn("create", self.tick())

    def test_a_fleet_that_moves_gets_them_again(self):
        self.tick()
        EveFleetScoutPost.objects.update(
            pinged_at=timezone.now() - timedelta(days=1)
        )
        self.starts_in(days=3)
        self.assertEqual(["edit"], self.tick())
        self.starts_in(hours=24)
        self.assertEqual(["delete", "create"], self.tick())

    def test_a_scout_who_left_recon_frees_theirs(self):
        self.take(self.pk)
        self.sync()
        with patch.dict(FEATURES, {"scout": set()}):
            self.assertEqual(["delete", "create"], self.tick())
        self.assertIsNone(
            EveFleetScoutRequest.objects.get(pk=self.pk).taken_by_id
        )


class ScoutReminderTests(PostTestCase):
    def setUp(self):
        super().setUp()
        self.starts_in(days=3)
        self.pk = self.asked()
        self.take(self.pk)
        self.asked_days_ago()

    def reminders(self):
        self.tick()
        return NotificationDelivery.objects.filter(
            notification_type="fleets.scout_reminder"
        )

    def test_half_an_hour_before_with_what_they_hold(self):
        frat = self.frat()
        self.take(frat.pk)
        self.send(frat.pk, nobody=True)
        EveFleetScoutReport.objects.update(
            created_at=timezone.now() - timedelta(hours=6)
        )
        self.starts_in(minutes=30)
        sent = self.reminders().get()
        self.assertEqual(self.users["scout"], sent.user)
        embed = sent.payload["discord_embed"]
        self.assertEqual(
            "Hold the line forms up in 30 minutes", embed["title"]
        )
        self.assertIn("**Siseide**\n-# not sent yet", embed["description"])
        self.assertIn("**Fraternity.**\n-# sent <t:", embed["description"])
        self.assertEqual(1, self.reminders().count())

    def test_a_fresh_local_needs_none(self):
        self.send(self.pk, nobody=True)
        self.starts_in(minutes=30)
        self.assertFalse(self.reminders().exists())
        # Nor later, when it is no longer that fresh.
        EveFleetScoutReport.objects.update(
            created_at=timezone.now() - timedelta(minutes=40)
        )
        self.assertFalse(self.reminders().exists())

    def test_scouts_of_a_private_fleet_get_theirs(self):
        EveFleetInvite.objects.create(
            eve_fleet=self.fleet,
            user=self.users["scout"],
            wave=self.fleet.invite_waves.create(number=1),
        )
        EveFleet.objects.filter(pk=self.fleet.pk).update(invite_only=True)
        self.starts_in(minutes=30)
        self.assertEqual(1, self.reminders().count())
        self.assertEqual({}, self.discord.messages)

    def test_not_for_a_scout_taken_off_a_private_fleet(self):
        EveFleet.objects.filter(pk=self.fleet.pk).update(invite_only=True)
        self.starts_in(minutes=30)
        self.assertFalse(self.reminders().exists())

    def test_none_for_a_cancelled_fleet(self):
        EveFleet.objects.filter(pk=self.fleet.pk).update(status="cancelled")
        self.starts_in(minutes=30)
        self.assertFalse(self.reminders().exists())


class PressTests(PostTestCase):
    def press(self, pk, who="scout", take=True, by="scout"):
        return self.client.post(
            f"/api/fleets/scouting/{pk}/discord-claim",
            data={
                "discord_user_id": (
                    who if isinstance(who, int) else self.discord_id(who)
                ),
                "take": take,
            },
            content_type="application/json",
            headers={"Authorization": f"Bearer {make_token(self.users[by])}"},
        )

    def test_take_then_hand_back(self):
        pk = self.asked()
        reply = self.press(pk).json()
        self.assertEqual(
            "Siseide is yours. Copy everyone in Local and send it to the FC.",
            reply["message"],
        )
        self.assertEqual("Send Local", reply["link_label"])
        self.assertTrue(reply["link_url"].endswith("/#scouting"))
        self.assertTrue(reply["held"])
        reply = self.press(pk, take=False).json()
        self.assertEqual("You handed Siseide back.", reply["message"])
        self.assertFalse(reply["held"])
        self.assertIsNone(EveFleetScoutRequest.objects.get(pk=pk).taken_by_id)

    def test_the_refusals(self):
        pk = self.asked()
        self.take(pk, "other_scout")
        reply = self.press(pk).json()
        self.assertEqual(
            f"<@{self.discord_id('other_scout')}> already took Siseide.",
            reply["message"],
        )
        self.assertFalse(reply["held"])
        self.assertEqual(
            "Only Recon can take this.",
            self.press(pk, "member", by="member").json()["message"],
        )
        EveFleet.objects.filter(pk=self.fleet.pk).update(status="complete")
        self.assertEqual(
            "This fleet is over.", self.press(pk).json()["message"]
        )

    def test_a_request_that_is_gone_or_hidden(self):
        pk = self.asked()
        gone = "The FC took this request back."
        self.assertEqual(gone, self.press(pk + 1).json()["message"])
        EveFleet.objects.filter(pk=self.fleet.pk).update(invite_only=True)
        self.assertEqual(gone, self.press(pk).json()["message"])

    def test_only_the_bot_presses_for_someone_else(self):
        pk = self.asked()
        self.assertEqual(
            403, self.press(pk, "scout", by="other_scout").status_code
        )
        with patch(
            "fleets.endpoints.fleet.post_scouting_discord_claim."
            "is_service_account",
            lambda user: True,
        ):
            self.assertTrue(
                self.press(pk, "scout", by="member").json()["held"]
            )
            reply = self.press(pk, 31337, by="member").json()
        self.assertEqual("Sign in", reply["link_label"])
