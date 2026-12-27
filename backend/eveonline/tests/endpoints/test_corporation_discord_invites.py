"""Settings › Discord server › Invite missing members (#3639)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.db.models import signals
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.test import TestCase
from app.testing import make_token
from discord.guild_members import save_member_snapshot
from discord.models import DiscordGuild, DiscordUser
from eveonline.helpers.corporations.discord_member_invites import (
    STATUS_DELIVERED,
    STATUS_FAILED,
    STATUS_JOINED,
    STATUS_SENDING,
    STATUS_SKIPPED,
    STATUS_WAITING,
)
from eveonline.models import (
    CorporationDiscordInvite,
    EveCharacter,
    EveCorporation,
    EvePlayer,
)
from eveonline.tests.member_alliance import member_alliance
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationDeliveryStatus,
    NotificationPreference,
)
from notifications.registry import get_type
from notifications.types.corporations import DISCORD_INVITE_KEY

BASE_URL = "/api/eveonline/corporations/corporations/98726134/discord/invites"
ENQUEUE = "notifications.service._enqueue_delivery"
REFRESH = (
    "eveonline.endpoints.corporations.post_corporation_discord_invites_refresh."
    "on_commit_enqueue"
)


@override_settings(WEB_LINK_URL="https://my.example")
class InviteTestCase(TestCase):
    def setUp(self):
        super().setUp()
        for uid in (
            "populate_eve_character_public_data",
            "populate_eve_character_private_data",
        ):
            signals.post_save.disconnect(sender=EveCharacter, dispatch_uid=uid)
        self.client = Client()
        self.ceo = self.character(self.user, 2001, "Ceo Main", discord=900)
        self.guild = DiscordGuild.objects.create(guild_id=4242, name="Corp")
        self.corporation = EveCorporation.objects.create(
            corporation_id=98726134,
            name="Rattini Tribe",
            alliance=member_alliance(),
            ceo=self.ceo,
            discord_guild=self.guild,
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
        )
        self.alice = self.person("alice", 3001, "Alice", discord=901)
        self.bob = self.person("bob", 3002, "Bob", discord=902)
        self.carol = self.person("carol", 3003, "Carol", discord=None)
        self.on_server([900, 902])

    # Helpers

    def character(self, user, character_id, name, discord=None):
        character = EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            user=user,
            corporation_id=98726134,
        )
        if discord is not None:
            DiscordUser.objects.create(id=discord, discord_tag=name, user=user)
        return character

    def person(self, username, character_id, name, discord):
        user = User.objects.create(username=username)
        main = self.character(user, character_id, name, discord)
        EvePlayer.objects.create(
            nickname=username, user=user, primary_character=main
        )
        return user

    def on_server(self, discord_ids):
        save_member_snapshot(
            self.guild, [{"user": {"id": str(i)}} for i in discord_ids]
        )

    def get(self, user=None):
        return self.client.get(
            BASE_URL,
            HTTP_AUTHORIZATION=f"Bearer {make_token(user or self.user)}",
        )

    def send(self, user_ids, note="", user=None):
        with patch(ENQUEUE), self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                BASE_URL,
                {"user_ids": user_ids, "note": note},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {make_token(user or self.user)}",
            )

    def names(self, rows):
        return [row["name"] for row in rows]


class MissingTest(InviteTestCase):
    def test_one_row_per_person(self):
        self.character(self.alice, 3011, "Alice Alt")
        body = self.get().json()
        self.assertEqual(["Alice"], self.names(body["missing"]))
        self.assertEqual(4, body["members"])

    def test_names_the_sender_as_the_dm_will(self):
        body = self.get().json()
        self.assertEqual("Ceo Main, CEO", body["sender"])
        self.assertEqual("Rattini Tribe", body["corporation_name"])

    def test_on_the_server_is_not_listed(self):
        body = self.get().json()
        self.assertNotIn("Bob", self.names(body["missing"]))
        self.assertEqual(2, body["on_server"])

    def test_without_discord_is_listed_not_selectable(self):
        body = self.get().json()
        self.assertEqual(["Carol"], self.names(body["without_discord"]))
        self.assertEqual(
            "no_discord", body["without_discord"][0]["skip_reason"]
        )
        self.assertIsNone(body["missing"][0]["skip_reason"])

    def test_unregistered_characters_are_counted(self):
        EveCharacter.objects.create(
            character_id=4001, character_name="Nobody", corporation_id=98726134
        )
        self.assertEqual(1, self.get().json()["unregistered"])

    def test_switched_off_is_shown(self):
        NotificationPreference.objects.create(
            user=self.alice,
            notification_type=DISCORD_INVITE_KEY,
            channel=NotificationChannel.DISCORD,
            enabled=False,
        )
        row = self.get().json()["missing"][0]
        self.assertTrue(row["switched_off"])
        self.assertEqual("switched_off", row["skip_reason"])

    def test_unusable_snapshot_is_unavailable(self):
        save_member_snapshot(self.guild, [])
        body = self.get().json()
        self.assertEqual("unavailable", body["state"])
        self.assertEqual([], body["missing"])

    def test_stale_snapshot_is_unavailable(self):
        DiscordGuild.objects.filter(pk=self.guild.pk).update(
            member_list_read_at=timezone.now() - timedelta(hours=3)
        )
        self.assertEqual("unavailable", self.get().json()["state"])

    def test_bot_not_connected(self):
        EveCorporation.objects.filter(pk=self.corporation.pk).update(
            discord_bot_status=""
        )
        body = self.get().json()
        self.assertEqual("not_connected", body["state"])
        self.assertEqual([], body["missing"])


class QueryCountTest(InviteTestCase):
    def test_the_list_costs_the_same_for_more_people(self):
        """No query per person: two more people (one invited) add none."""
        self.send([self.alice.pk])

        def count():
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(200, self.get().status_code)
            return len(queries)

        before = count()
        dave = self.person("dave", 3004, "Dave", discord=904)
        self.person("erin", 3005, "Erin", discord=None)
        self.send([dave.pk])
        self.assertEqual(before, count())


class StatusTest(InviteTestCase):
    def invite(self, user):
        self.assertEqual(200, self.send([user.pk]).status_code)
        return CorporationDiscordInvite.objects.get(user=user)

    def delivery(self, invite):
        return NotificationDelivery.objects.get(
            idempotency_key=f"{invite.delivery_key}:u{invite.user_id}"
        )

    def status(self):
        return self.get().json()["missing"][0]["last_status"]

    def test_each_status(self):
        invite = self.invite(self.alice)
        delivery = self.delivery(invite)
        self.assertEqual(STATUS_WAITING, self.status())
        delivery.attempts = 1
        delivery.save()
        self.assertEqual(STATUS_SENDING, self.status())
        delivery.status = NotificationDeliveryStatus.SENT
        delivery.save()
        self.assertEqual(STATUS_DELIVERED, self.status())
        delivery.status = NotificationDeliveryStatus.FAILED
        delivery.save()
        self.assertEqual(STATUS_FAILED, self.status())

    def test_a_skipped_delivery_is_not_called_a_failure(self):
        # The pilot switched the message off between the review and the send.
        delivery = self.delivery(self.invite(self.alice))
        delivery.status = NotificationDeliveryStatus.SKIPPED
        delivery.save()
        self.assertEqual(STATUS_SKIPPED, self.status())

    def test_joined_once_on_the_server(self):
        invite = self.invite(self.alice)
        self.on_server([900, 901, 902])
        from eveonline.helpers.corporations.discord_member_invites import (  # pylint: disable=import-outside-toplevel
            invite_statuses,
        )

        self.assertEqual(
            {invite.pk: STATUS_JOINED},
            invite_statuses([invite], {900, 901, 902}),
        )


class SendTest(InviteTestCase):
    def test_a_queue_failure_keeps_the_request_working(self):
        with patch(
            "eveonline.helpers.corporations.discord_member_invites._queue",
            side_effect=RuntimeError("broker down"),
        ):
            response = self.send([self.alice.pk])
        self.assertEqual(200, response.status_code)
        self.assertEqual(1, CorporationDiscordInvite.objects.count())

    def test_message(self):
        self.send([self.alice.pk], note="Come say hi.")
        invite = CorporationDiscordInvite.objects.get(user=self.alice)
        delivery = NotificationDelivery.objects.get(
            idempotency_key=f"{invite.delivery_key}:u{self.alice.pk}"
        )
        self.assertEqual(NotificationChannel.DISCORD, delivery.channel)
        payload = delivery.payload
        self.assertEqual("Join the Rattini Tribe Discord", payload["title"])
        self.assertIn("Ceo Main, CEO invited you", payload["discord_message"])
        self.assertIn("> Come say hi.", payload["discord_message"])
        self.assertEqual(
            {
                "label": "Join server",
                "url": "https://my.example/alliance/corporations/rattini-tribe/",
            },
            payload["discord_link"],
        )

    def test_join_button_sits_beside_mark_as_read(self):
        from notifications.channels import (  # pylint: disable=import-outside-toplevel
            _discord_components,
        )

        payload = get_type(DISCORD_INVITE_KEY).render(
            {"corporation": "Corp", "url": "https://my.example/c/"}
        )
        row = _discord_components(payload, 7)[0]["components"]
        self.assertEqual(
            ["Join server", "Mark as read"], [b["label"] for b in row]
        )
        self.assertEqual("https://my.example/c/", row[0]["url"])

    def test_seven_day_limit(self):
        self.assertEqual(
            [self.alice.pk], self.send([self.alice.pk]).json()["sent"]
        )
        again = self.send([self.alice.pk]).json()
        self.assertEqual([], again["sent"])
        self.assertEqual(
            [{"user_id": self.alice.pk, "reason": "invited_recently"}],
            again["skipped"],
        )
        CorporationDiscordInvite.objects.update(
            created_at=timezone.now() - timedelta(days=7, minutes=1)
        )
        self.assertEqual(
            [self.alice.pk], self.send([self.alice.pk]).json()["sent"]
        )

    def test_another_corporations_invite_does_not_count(self):
        other = EveCorporation.objects.create(corporation_id=1, name="Other")
        CorporationDiscordInvite.objects.create(
            corporation=other, user=self.alice
        )
        self.assertEqual(
            [self.alice.pk], self.send([self.alice.pk]).json()["sent"]
        )

    def test_skip_reasons(self):
        NotificationPreference.objects.create(
            user=self.alice,
            notification_type=DISCORD_INVITE_KEY,
            channel=NotificationChannel.DISCORD,
            enabled=False,
        )
        stranger = User.objects.create(username="stranger")
        body = self.send(
            [self.alice.pk, self.bob.pk, self.carol.pk, stranger.pk]
        ).json()
        self.assertEqual([], body["sent"])
        self.assertEqual(
            {
                self.alice.pk: "switched_off",
                self.bob.pk: "on_server",
                self.carol.pk: "no_discord",
                stranger.pk: "not_member",
            },
            {row["user_id"]: row["reason"] for row in body["skipped"]},
        )
        self.assertFalse(CorporationDiscordInvite.objects.exists())

    def test_unusable_snapshot_sends_nothing(self):
        save_member_snapshot(self.guild, [])
        response = self.send([self.alice.pk])
        self.assertEqual(400, response.status_code)
        self.assertEqual("unavailable", response.json()["detail"])
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_note_rules(self):
        for note, code in (
            ("x" * 301, "note_too_long"),
            ("hi @everyone", "note_mentions"),
            ("ask <@123456>", "note_mentions"),
        ):
            response = self.send([self.alice.pk], note=note)
            self.assertEqual(400, response.status_code, note)
            self.assertEqual(code, response.json()["detail"])
        self.assertEqual(
            200, self.send([self.alice.pk], "x" * 300).status_code
        )

    def test_double_send_sends_once(self):
        self.send([self.alice.pk, self.alice.pk])
        self.send([self.alice.pk])
        self.assertEqual(1, CorporationDiscordInvite.objects.count())
        self.assertEqual(1, NotificationDelivery.objects.count())

    def test_send_is_capped(self):
        response = self.send(list(range(1, 202)))
        self.assertEqual(400, response.status_code)
        self.assertEqual("too_many", response.json()["detail"])

    def test_nobody_picked(self):
        self.assertEqual("nobody_picked", self.send([]).json()["detail"])

    def test_minutes(self):
        self.assertEqual(1, self.send([self.alice.pk]).json()["minutes"])


class AccessTest(InviteTestCase):
    def test_who_may(self):
        director = User.objects.create(username="director")
        self.corporation.directors.add(
            self.character(director, 5001, "Director")
        )
        superuser = User.objects.create(username="admin", is_superuser=True)
        for user in (self.user, director, superuser):
            self.assertEqual(200, self.get(user).status_code, user)
            # Allowed in; refused only for picking nobody.
            self.assertEqual(400, self.send([], user=user).status_code)
        self.assertEqual(403, self.get(self.alice).status_code)
        self.assertEqual(
            403, self.send([self.bob.pk], user=self.alice).status_code
        )
        self.assertEqual(401, self.client.get(BASE_URL).status_code)

    def test_director_is_named_as_director(self):
        director = User.objects.create(username="director")
        self.corporation.directors.add(
            self.character(director, 5001, "Dir Main")
        )
        self.send([self.alice.pk], user=director)
        delivery = NotificationDelivery.objects.get()
        self.assertIn(
            "Dir Main, director invited", delivery.payload["discord_message"]
        )


class RefreshTest(InviteTestCase):
    def test_refresh_queues_a_read(self):
        with patch(REFRESH) as enqueue:
            response = self.client.post(
                f"{BASE_URL}/refresh",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
            )
        self.assertEqual(200, response.status_code)
        self.assertEqual((self.guild.pk,), enqueue.call_args.kwargs["args"])
        self.assertTrue(response.json()["queued"])

    def test_refresh_inside_the_cooldown_queues_nothing(self):
        from discord.tasks import (  # pylint: disable=import-outside-toplevel
            refresh_guild_member_list,
        )

        with patch(REFRESH) as enqueue, patch.object(
            refresh_guild_member_list, "cooling_down", return_value=True
        ) as cooling:
            response = self.client.post(
                f"{BASE_URL}/refresh",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
            )
        self.assertEqual(200, response.status_code)
        self.assertFalse(response.json()["queued"])
        cooling.assert_called_once_with(self.guild.pk)
        enqueue.assert_not_called()

    def test_refresh_needs_the_bot(self):
        EveCorporation.objects.filter(pk=self.corporation.pk).update(
            discord_bot_status=""
        )
        response = self.client.post(
            f"{BASE_URL}/refresh",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
        )
        self.assertEqual(400, response.status_code)

    def test_refresh_is_limited(self):
        from discord.tasks import (  # pylint: disable=import-outside-toplevel
            MEMBER_LIST_REFRESH_COOLDOWN,
            refresh_guild_member_list,
        )

        self.assertEqual(5 * 60, MEMBER_LIST_REFRESH_COOLDOWN)
        self.assertEqual(
            MEMBER_LIST_REFRESH_COOLDOWN,
            getattr(refresh_guild_member_list, "cooldown", None),
        )
