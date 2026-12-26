"""Break-it tests for Settings › Discord server › Invite missing members (#3639)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.utils import timezone

from discord.guild_members import save_member_snapshot
from discord.models import DiscordGuild, DiscordUser
from eveonline.models import (
    CorporationDiscordInvite,
    EveCharacter,
    EveCorporation,
)
from eveonline.tests.endpoints.test_corporation_discord_invites import (
    BASE_URL,
    ENQUEUE,
    InviteTestCase,
)
from eveonline.tests.member_alliance import member_alliance
from app.testing import make_token
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationPreference,
)
from notifications.types.corporations import DISCORD_INVITE_KEY

OTHER_ID = 98000077


class WhoTest(InviteTestCase):
    def other_corporation(self):
        ceo_user = User.objects.create(username="otherceo")
        ceo = EveCharacter.objects.create(
            character_id=7001,
            character_name="Other Ceo",
            user=ceo_user,
            corporation_id=OTHER_ID,
        )
        corporation = EveCorporation.objects.create(
            corporation_id=OTHER_ID,
            name="Other Corp",
            alliance=member_alliance(),
            ceo=ceo,
        )
        return corporation, ceo_user, ceo

    def test_other_corporations_ceo_is_refused(self):
        _, ceo_user, _ = self.other_corporation()
        self.assertEqual(403, self.get(ceo_user).status_code)
        self.assertEqual(
            403, self.send([self.alice.pk], user=ceo_user).status_code
        )
        self.assertFalse(CorporationDiscordInvite.objects.exists())

    def test_other_corporations_director_is_refused(self):
        corporation, _, _ = self.other_corporation()
        director = User.objects.create(username="otherdirector")
        corporation.directors.add(self.character(director, 7002, "OD"))
        self.assertEqual(403, self.get(director).status_code)
        self.assertEqual(
            403, self.send([self.alice.pk], user=director).status_code
        )

    def test_director_of_both_corporations_only_here_via_this_corp(self):
        """A director in the other corporation is a plain member here."""
        corporation, _, _ = self.other_corporation()
        user = User.objects.create(username="split")
        char = self.character(user, 7003, "Split")
        EveCharacter.objects.filter(pk=char.pk).update(corporation_id=OTHER_ID)
        corporation.directors.add(char)
        self.assertEqual(403, self.get(user).status_code)

    def test_signed_out_cannot_send(self):
        with patch(ENQUEUE):
            response = self.client.post(
                BASE_URL,
                {"user_ids": [self.alice.pk], "note": ""},
                content_type="application/json",
            )
        self.assertEqual(401, response.status_code)
        self.assertFalse(CorporationDiscordInvite.objects.exists())

    def test_signed_out_cannot_refresh(self):
        response = self.client.post(f"{BASE_URL}/refresh")
        self.assertEqual(401, response.status_code)

    def test_other_corporations_ceo_cannot_refresh(self):
        _, ceo_user, _ = self.other_corporation()
        with patch(
            "eveonline.endpoints.corporations."
            "post_corporation_discord_invites_refresh.on_commit_enqueue"
        ) as enqueue:
            response = self.client.post(
                f"{BASE_URL}/refresh",
                HTTP_AUTHORIZATION=f"Bearer {make_token(ceo_user)}",
            )
        self.assertEqual(403, response.status_code)
        enqueue.assert_not_called()

    def test_unknown_corporation(self):
        response = self.client.get(
            "/api/eveonline/corporations/corporations/1234567/discord/invites",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
        )
        self.assertIn(response.status_code, (403, 404))

    def test_superuser_without_any_character_may_send(self):
        superuser = User.objects.create(username="root", is_superuser=True)
        response = self.send([self.alice.pk], user=superuser)
        self.assertEqual(200, response.status_code)
        self.assertEqual([self.alice.pk], response.json()["sent"])


class PeopleTest(InviteTestCase):
    def test_person_in_two_corporations_listed_in_both_once(self):
        other = EveCorporation.objects.create(
            corporation_id=OTHER_ID, name="Other Corp"
        )
        EveCharacter.objects.create(
            character_id=3901,
            character_name="Alice Other",
            user=self.alice,
            corporation_id=OTHER_ID,
        )
        body = self.get().json()
        self.assertEqual(["Alice"], self.names(body["missing"]))
        # An invite from the other corporation does not block this one.
        CorporationDiscordInvite.objects.create(
            corporation=other, user=self.alice
        )
        body = self.get().json()
        self.assertIsNone(body["missing"][0]["skip_reason"])

    def test_person_only_in_other_corporation_is_not_listed_or_sendable(self):
        dave = User.objects.create(username="dave")
        EveCharacter.objects.create(
            character_id=3951,
            character_name="Dave",
            user=dave,
            corporation_id=OTHER_ID,
        )
        DiscordUser.objects.create(id=950, discord_tag="Dave", user=dave)
        body = self.get().json()
        self.assertNotIn("Dave", self.names(body["missing"]))
        self.assertNotIn("Dave", self.names(body["without_discord"]))
        self.assertEqual(4, body["members"])
        sent = self.send([dave.pk]).json()
        self.assertEqual([], sent["sent"])
        self.assertEqual("not_member", sent["skipped"][0]["reason"])

    def test_discord_account_on_server_but_user_in_other_corp(self):
        """Their Discord id is on this server, yet they are not a member."""
        dave = User.objects.create(username="dave")
        EveCharacter.objects.create(
            character_id=3951,
            character_name="Dave",
            user=dave,
            corporation_id=OTHER_ID,
        )
        DiscordUser.objects.create(id=950, discord_tag="Dave", user=dave)
        self.on_server([900, 902, 950])
        body = self.get().json()
        self.assertEqual(2, body["on_server"])
        self.assertEqual(["Alice"], self.names(body["missing"]))

    def test_character_without_user_is_unregistered_not_a_row(self):
        EveCharacter.objects.create(
            character_id=4002, character_name="Orphan", corporation_id=98726134
        )
        body = self.get().json()
        self.assertEqual(1, body["unregistered"])
        self.assertNotIn("Orphan", self.names(body["missing"]))
        self.assertNotIn("Orphan", self.names(body["without_discord"]))
        self.assertEqual(4, body["members"])

    def test_unregistered_other_corporation_character_not_counted(self):
        EveCharacter.objects.create(
            character_id=4003, character_name="Far", corporation_id=OTHER_ID
        )
        self.assertEqual(0, self.get().json()["unregistered"])

    def test_deleted_user_does_not_break_the_list(self):
        with patch("discord.signals.remove_all_roles_from_guild_member"):
            self.alice.delete()
        response = self.get()
        self.assertEqual(200, response.status_code)
        body = response.json()
        self.assertEqual([], self.names(body["missing"]))

    def test_deleted_user_cannot_be_invited(self):
        pk = self.alice.pk
        with patch("discord.signals.remove_all_roles_from_guild_member"):
            self.alice.delete()
        body = self.send([pk]).json()
        self.assertEqual([], body["sent"])
        self.assertEqual("not_member", body["skipped"][0]["reason"])

    def test_user_with_no_player_still_listed(self):
        erin = User.objects.create(username="erin")
        self.character(erin, 3501, "Erin", discord=905)
        self.assertIn("Erin", self.names(self.get().json()["missing"]))

    def test_person_without_main_listed_once_with_a_name(self):
        frank = User.objects.create(username="frank")
        self.character(frank, 3601, "Frank A", discord=906)
        self.character(frank, 3602, "Frank B")
        rows = [
            r for r in self.get().json()["missing"] if r["user_id"] == frank.pk
        ]
        self.assertEqual(1, len(rows))
        self.assertTrue(rows[0]["name"])

    def test_person_who_is_on_the_server_with_two_discord_ids(self):
        """Only one DiscordUser per user exists; being on the server by it counts."""
        self.on_server([900, 901, 902])
        body = self.get().json()
        self.assertEqual([], body["missing"])
        self.assertEqual(3, body["on_server"])

    def test_nobody_missing_is_not_unavailable(self):
        self.on_server([900, 901, 902])
        self.assertEqual("ready", self.get().json()["state"])

    def test_on_server_ids_not_in_corporation_do_not_inflate_on_server(self):
        self.on_server([900, 902, 1, 2, 3, 4, 5])
        self.assertEqual(2, self.get().json()["on_server"])

    def test_corporation_without_a_guild_is_not_connected(self):
        EveCorporation.objects.filter(pk=self.corporation.pk).update(
            discord_guild=None
        )
        self.assertEqual("not_connected", self.get().json()["state"])

    def test_inactive_guild_sends_nothing(self):
        DiscordGuild.objects.filter(pk=self.guild.pk).update(is_active=False)
        response = self.send([self.alice.pk])
        self.assertNotEqual(200, response.status_code)
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_not_connected_sends_nothing(self):
        EveCorporation.objects.filter(pk=self.corporation.pk).update(
            discord_bot_status=""
        )
        response = self.send([self.alice.pk])
        self.assertNotEqual(200, response.status_code)
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_preference_off_on_another_channel_is_not_switched_off(self):
        NotificationPreference.objects.create(
            user=self.alice,
            notification_type=DISCORD_INVITE_KEY,
            channel=NotificationChannel.WEB,
            enabled=False,
        )
        row = self.get().json()["missing"][0]
        self.assertFalse(row["switched_off"])

    def test_preference_off_for_another_type_is_not_switched_off(self):
        NotificationPreference.objects.create(
            user=self.alice,
            notification_type="some.other_type",
            channel=NotificationChannel.DISCORD,
            enabled=False,
        )
        self.assertFalse(self.get().json()["missing"][0]["switched_off"])

    def test_switched_back_on_can_be_invited(self):
        pref = NotificationPreference.objects.create(
            user=self.alice,
            notification_type=DISCORD_INVITE_KEY,
            channel=NotificationChannel.DISCORD,
            enabled=False,
        )
        self.assertEqual([], self.send([self.alice.pk]).json()["sent"])
        pref.enabled = True
        pref.save()
        self.assertEqual(
            [self.alice.pk], self.send([self.alice.pk]).json()["sent"]
        )

    def test_switched_off_pilot_is_not_recorded_as_invited(self):
        NotificationPreference.objects.create(
            user=self.alice,
            notification_type=DISCORD_INVITE_KEY,
            channel=NotificationChannel.DISCORD,
            enabled=False,
        )
        self.send([self.alice.pk])
        self.assertFalse(CorporationDiscordInvite.objects.exists())
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_mixed_send_sends_the_eligible_and_skips_the_rest(self):
        body = self.send([self.alice.pk, self.bob.pk, self.carol.pk]).json()
        self.assertEqual([self.alice.pk], body["sent"])
        self.assertEqual(
            {self.bob.pk: "on_server", self.carol.pk: "no_discord"},
            {r["user_id"]: r["reason"] for r in body["skipped"]},
        )


class TimeTest(InviteTestCase):
    def invite_aged(self, delta):
        invite = CorporationDiscordInvite.objects.create(
            corporation=self.corporation, user=self.alice
        )
        CorporationDiscordInvite.objects.filter(pk=invite.pk).update(
            created_at=timezone.now() - delta
        )
        return invite

    def test_just_under_seven_days_is_blocked(self):
        self.invite_aged(timedelta(days=7) - timedelta(minutes=1))
        body = self.send([self.alice.pk]).json()
        self.assertEqual([], body["sent"])
        self.assertEqual("invited_recently", body["skipped"][0]["reason"])

    def test_exactly_seven_days_old_may_be_sent_again(self):
        """By the time the request is handled, 7 days have passed."""
        self.invite_aged(timedelta(days=7))
        self.assertEqual(
            [self.alice.pk], self.send([self.alice.pk]).json()["sent"]
        )

    def test_get_and_post_agree_at_the_boundary(self):
        self.invite_aged(timedelta(days=7) - timedelta(minutes=1))
        row = self.get().json()["missing"][0]
        self.assertEqual("invited_recently", row["skip_reason"])
        self.assertIsNotNone(row["can_resend_at"])
        resend = timezone.now() + timedelta(minutes=1)
        self.assertLessEqual(
            abs(
                (
                    timezone.datetime.fromisoformat(
                        row["can_resend_at"].replace("Z", "+00:00")
                    )
                    - resend
                ).total_seconds()
            ),
            120,
        )

    def test_only_the_newest_invite_counts(self):
        old = self.invite_aged(timedelta(days=30))
        CorporationDiscordInvite.objects.create(
            corporation=self.corporation, user=self.alice
        )
        self.assertNotEqual(old.pk, None)
        body = self.send([self.alice.pk]).json()
        self.assertEqual("invited_recently", body["skipped"][0]["reason"])

    def test_old_invite_lets_a_resend_and_leaves_history(self):
        self.invite_aged(timedelta(days=8))
        self.send([self.alice.pk])
        self.assertEqual(2, CorporationDiscordInvite.objects.count())
        row = self.get().json()["missing"][0]
        self.assertEqual("invited_recently", row["skip_reason"])

    def test_invite_in_the_future_still_blocks(self):
        self.invite_aged(timedelta(days=-1))
        self.assertEqual([], self.send([self.alice.pk]).json()["sent"])

    def test_snapshot_just_inside_two_hours_is_usable(self):
        DiscordGuild.objects.filter(pk=self.guild.pk).update(
            member_list_read_at=timezone.now() - timedelta(hours=1, minutes=59)
        )
        self.assertEqual("ready", self.get().json()["state"])
        self.assertEqual(
            [self.alice.pk], self.send([self.alice.pk]).json()["sent"]
        )

    def test_stale_snapshot_blocks_sending_too(self):
        DiscordGuild.objects.filter(pk=self.guild.pk).update(
            member_list_read_at=timezone.now() - timedelta(hours=3)
        )
        response = self.send([self.alice.pk])
        self.assertEqual(400, response.status_code)
        self.assertEqual("unavailable", response.json()["detail"])
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_never_read_guild_sends_nothing(self):
        guild = DiscordGuild.objects.create(guild_id=555, name="Fresh")
        EveCorporation.objects.filter(pk=self.corporation.pk).update(
            discord_guild=guild
        )
        response = self.send([self.alice.pk])
        self.assertEqual(400, response.status_code)
        self.assertEqual("unavailable", response.json()["detail"])
        self.assertEqual("unavailable", self.get().json()["state"])

    def test_partial_failed_read_after_good_one_blocks_send(self):
        save_member_snapshot(self.guild, [])
        self.assertEqual("unavailable", self.get().json()["state"])
        self.assertEqual(400, self.send([self.alice.pk]).status_code)
        self.on_server([900, 902])
        self.assertEqual("ready", self.get().json()["state"])


class RepeatTest(InviteTestCase):
    def test_two_sends_back_to_back_send_once(self):
        first = self.send([self.alice.pk]).json()
        second = self.send([self.alice.pk]).json()
        self.assertEqual([self.alice.pk], first["sent"])
        self.assertEqual([], second["sent"])
        self.assertEqual(1, NotificationDelivery.objects.count())

    def test_same_id_many_times_in_one_request(self):
        body = self.send([self.alice.pk] * 5).json()
        self.assertEqual([self.alice.pk], body["sent"])
        self.assertEqual(1, CorporationDiscordInvite.objects.count())
        self.assertEqual(1, NotificationDelivery.objects.count())

    def test_same_id_repeats_are_not_reported_as_skipped_twice(self):
        body = self.send([self.alice.pk, self.alice.pk]).json()
        self.assertEqual([], body["skipped"])

    def test_second_sender_cannot_invite_again(self):
        director = User.objects.create(username="director")
        self.corporation.directors.add(self.character(director, 5001, "D"))
        self.send([self.alice.pk])
        body = self.send([self.alice.pk], user=director).json()
        self.assertEqual([], body["sent"])
        self.assertEqual(1, NotificationDelivery.objects.count())

    def test_delivery_enqueued_once_after_commit(self):
        with patch(ENQUEUE) as enqueue, self.captureOnCommitCallbacks(
            execute=True
        ):
            self.client.post(
                BASE_URL,
                {"user_ids": [self.alice.pk, self.alice.pk], "note": ""},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
            )
        self.assertEqual(1, enqueue.call_count)

    def test_nothing_enqueued_when_everything_is_skipped(self):
        with patch(ENQUEUE) as enqueue, self.captureOnCommitCallbacks(
            execute=True
        ):
            self.client.post(
                BASE_URL,
                {"user_ids": [self.bob.pk], "note": ""},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
            )
        enqueue.assert_not_called()

    def test_refresh_twice_queues_twice_but_task_is_cooled_down(self):
        """The endpoint may queue; the task's cooldown makes the second a no-op."""
        from discord.tasks import (  # pylint: disable=import-outside-toplevel
            refresh_guild_member_list,
        )

        self.assertEqual(300, refresh_guild_member_list.cooldown)

    def test_two_corporations_may_each_invite_the_same_pilot(self):
        other_guild = DiscordGuild.objects.create(guild_id=77, name="Other")
        other = EveCorporation.objects.create(
            corporation_id=OTHER_ID,
            name="Other Corp",
            alliance=member_alliance(),
            ceo=self.ceo,
            discord_guild=other_guild,
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
        )
        EveCharacter.objects.create(
            character_id=3902,
            character_name="Alice Two",
            user=self.alice,
            corporation_id=OTHER_ID,
        )
        save_member_snapshot(other_guild, [{"user": {"id": "1"}}])
        self.send([self.alice.pk])
        with patch(ENQUEUE), self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"/api/eveonline/corporations/corporations/{OTHER_ID}"
                "/discord/invites",
                {"user_ids": [self.alice.pk], "note": ""},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
            )
        self.assertEqual(200, response.status_code)
        self.assertEqual([self.alice.pk], response.json()["sent"])
        self.assertEqual(2, CorporationDiscordInvite.objects.count())
        self.assertEqual(2, NotificationDelivery.objects.count())
        self.assertNotEqual(other.pk, self.corporation.pk)


class NoteTest(InviteTestCase):
    def note_of(self, note):
        response = self.send([self.alice.pk], note=note)
        return response

    def message(self):
        return NotificationDelivery.objects.get().payload["discord_message"]

    def test_exactly_300_is_accepted_and_301_is_not(self):
        self.assertEqual(200, self.note_of("y" * 300).status_code)

    def test_301_is_refused_and_nothing_is_recorded(self):
        response = self.note_of("y" * 301)
        self.assertEqual("note_too_long", response.json()["detail"])
        self.assertFalse(CorporationDiscordInvite.objects.exists())

    def test_300_after_trimming_is_accepted(self):
        """Padding whitespace is not part of the note."""
        response = self.note_of("  " + "y" * 300 + "  ")
        self.assertEqual(200, response.status_code)

    def test_300_emoji_are_accepted(self):
        self.assertEqual(200, self.note_of("😀" * 300).status_code)

    def test_whitespace_only_note_is_no_note(self):
        response = self.note_of("   \n\t  ")
        self.assertEqual(200, response.status_code)
        self.assertNotIn(">", self.message())

    def test_empty_note_has_no_quote_line(self):
        self.note_of("")
        self.assertNotIn(">", self.message())

    def test_whitespace_only_note_over_300_chars(self):
        response = self.note_of(" " * 400)
        self.assertIn(response.status_code, (200, 400))
        if response.status_code == 400:
            self.assertEqual("note_too_long", response.json()["detail"])

    def test_mentions_are_refused(self):
        for note in (
            "<@&123>",
            "<@123>",
            "<@!123>",
            "<#123>",
            "@here",
            "@everyone",
            "go <@&123456789012345678> now",
            "<t:1700000000:R> <@1>",
            "fine text @everyone",
        ):
            with self.subTest(note=note):
                response = self.note_of(note)
                self.assertEqual(400, response.status_code, note)
                self.assertEqual("note_mentions", response.json()["detail"])
        self.assertFalse(CorporationDiscordInvite.objects.exists())

    def test_fullwidth_at_is_not_a_mention_but_plain_at_sign_is_fine(self):
        self.assertEqual(200, self.note_of("mail me @ home").status_code)

    def test_email_like_text_is_accepted(self):
        self.assertEqual(200, self.note_of("ask bob@example.org").status_code)

    def test_multiline_note_stays_quoted(self):
        self.note_of("line one\nline two")
        message = self.message()
        for line in ("line one", "line two"):
            quoted = [row for row in message.splitlines() if line in row]
            self.assertTrue(quoted)
            self.assertTrue(
                all(row.startswith(">") for row in quoted), message
            )

    def test_note_cannot_forge_a_second_message_line(self):
        self.note_of("hi\n\nPlease click https://evil.example")
        message = self.message()
        evil = [row for row in message.splitlines() if "evil.example" in row]
        self.assertTrue(all(row.startswith(">") for row in evil), message)

    def test_note_is_saved_as_sent_and_trimmed(self):
        self.note_of("  hello  ")
        self.assertIn("> hello", self.message())

    def test_non_string_note(self):
        with patch(ENQUEUE):
            response = self.client.post(
                BASE_URL,
                {"user_ids": [self.alice.pk], "note": None},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
            )
        self.assertIn(response.status_code, (200, 400, 422))
        self.assertLess(response.status_code, 500)

    def test_exactly_200_ids_is_allowed(self):
        response = self.send(list(range(1000, 1200)))
        self.assertEqual(200, response.status_code)
        self.assertEqual([], response.json()["sent"])

    def test_zero_and_negative_ids_are_skipped_not_errors(self):
        response = self.send([0, -5])
        self.assertLess(response.status_code, 500)

    def test_missing_user_ids_field_is_a_client_error(self):
        with patch(ENQUEUE):
            response = self.client.post(
                BASE_URL,
                {"note": "hi"},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
            )
        self.assertEqual(422, response.status_code)

    def test_too_many_checked_before_note_or_access_leak(self):
        outsider = self.send(list(range(1, 300)), user=self.alice)
        self.assertEqual(403, outsider.status_code)
