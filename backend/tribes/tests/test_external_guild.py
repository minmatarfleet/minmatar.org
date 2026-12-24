"""Tests for isolated tribe-group external Discord guild seats."""

from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import jwt
import requests
from django.conf import settings
from django.core.cache import cache
from django.contrib.auth.models import Group, User
from django.db.models import signals as django_signals
from django.test import TestCase, override_settings
from django.utils import timezone

from discord.models import DiscordGuild, DiscordUser
from discord.signals import group_post_save, user_group_changed
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from tribes.helpers.external_guild import (
    allowlisted_redirect_url,
    site_url,
    CLEANUP_FAILURE_ALERT_THRESHOLD,
    CLEANUP_PERMISSION_RETRY,
    FISHERMEN_ALERT_CHANNEL_ID,
    FISHERMEN_MEMBER_ROLE_ID,
    append_query,
    apply_seat,
    build_pending_join_dm_message,
    decode_oauth_state,
    encode_oauth_state,
    expected_external_guild_nickname,
    join_seat_with_oauth_token,
    prepare_seats_for_user_delete,
    reconcile_external_guilds,
    seed_fishermen_external_guild,
    send_pending_join_dm,
)
from tribes.models import (
    TribeGroupChief,
    Tribe,
    TribeExternalGuild,
    TribeExternalGuildSeat,
    TribeGroup,
    TribeGroupMembership,
)
from users.helpers import offboard_user
from notifications.types.tribes import TRIBE_EXTERNAL_GUILD_CLEANUP_KEY
from taskboard.signals import is_task_refresh, other_callbacks


def setUpModule():
    django_signals.post_save.disconnect(
        group_post_save,
        sender=Group,
        dispatch_uid="group_post_save",
    )
    django_signals.m2m_changed.disconnect(
        user_group_changed,
        sender=User.groups.through,
        dispatch_uid="user_group_changed",
    )


def _missing_permissions_error() -> requests.exceptions.HTTPError:
    response = MagicMock()
    response.status_code = 403
    response.json.return_value = {
        "message": "Missing Permissions",
        "code": 50013,
    }
    err = requests.exceptions.HTTPError(
        "403 Client Error: Forbidden for url: https://discord.example/kick"
    )
    err.response = response
    return err


def _unknown_member_error() -> requests.exceptions.HTTPError:
    response = MagicMock()
    response.status_code = 404
    response.json.return_value = {"code": 10007}
    err = requests.exceptions.HTTPError("Unknown Member")
    err.response = response
    return err


class ExternalGuildSeatTestCase(TestCase):
    def setUp(self):
        django_signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        django_signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_private_data",
        )
        self.guild = DiscordGuild.objects.create(
            guild_id=834087499658952735,
            name="Fishermen",
            is_primary=False,
            is_active=True,
        )
        self.tribe = Tribe.objects.create(name="Pulse", slug="pulse")
        self.tribe_group = TribeGroup.objects.create(
            tribe=self.tribe,
            name="Fishermen",
            code="pulse.fishermen",
        )
        self.binding = TribeExternalGuild.objects.create(
            tribe_group=self.tribe_group,
            guild=self.guild,
            member_role_id=111,
            alert_channel_id=1543302547157286972,
            is_active=True,
        )
        self.user = User.objects.create_user(username="pilot")
        self.discord_user = DiscordUser.objects.create(
            id=124039469488799746,
            discord_tag="bearthatcares#0",
            user=self.user,
            nickname="[A-RAT] BearThatCares",
        )

    def _set_primary(self, name="Gray Vixen", character_id=2111111111):
        char = EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            user=self.user,
        )
        set_primary_character(self.user, char)
        return char

    def test_expected_external_guild_nickname_format(self):
        self.assertEqual(
            expected_external_guild_nickname("Gray Vixen"),
            "[FL33T] Gray Vixen",
        )
        self.assertEqual(expected_external_guild_nickname(""), "")
        long_name = "A" * 40
        nick = expected_external_guild_nickname(long_name)
        self.assertTrue(nick.startswith("[FL33T] "))
        self.assertLessEqual(len(nick), 32)
        self.assertTrue(nick.endswith("…"))

    @patch("tribes.helpers.external_guild.send_pending_join_dm")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_active_membership_creates_pending_join_seat(
        self, client_for_binding, send_dm
    ):
        client = client_for_binding.return_value
        client.get_user.side_effect = _unknown_member_error()
        with self.captureOnCommitCallbacks(execute=True):
            TribeGroupMembership.objects.create(
                user=self.user,
                tribe_group=self.tribe_group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        seat = TribeExternalGuildSeat.objects.get(binding=self.binding)
        self.assertEqual(seat.user_id, self.user.id)
        self.assertEqual(
            seat.status, TribeExternalGuildSeat.STATUS_PENDING_JOIN
        )
        send_dm.assert_called_once()

    @patch("tribes.helpers.external_guild.send_pending_join_dm")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_active_membership_skips_dm_when_already_in_guild(
        self, client_for_binding, send_dm
    ):
        client = client_for_binding.return_value
        client.get_user.return_value = {
            "user": {"id": str(self.discord_user.id), "username": "bear"},
            "nick": "Bear",
            "roles": [],
        }
        self._set_primary()
        with self.captureOnCommitCallbacks(execute=True):
            TribeGroupMembership.objects.create(
                user=self.user,
                tribe_group=self.tribe_group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        seat = TribeExternalGuildSeat.objects.get(binding=self.binding)
        self.assertEqual(seat.status, TribeExternalGuildSeat.STATUS_PRESENT)
        send_dm.assert_not_called()
        client.update_user.assert_called_once_with(
            self.discord_user.id, "[FL33T] Gray Vixen"
        )
        self.assertEqual(seat.discord_nickname, "[FL33T] Gray Vixen")

    @override_settings(
        DISCORD_EXTERNAL_GUILD_REDIRECT_URL=(
            "http://localhost:4321/redirects/external_guild_callback"
        ),
        DISCORD_CLIENT_ID="client-id",
        WEB_LINK_URL="https://my.minmatar.org",
    )
    @patch("tribes.helpers.external_guild.DiscordClient")
    def test_pending_join_dm_contains_oauth_link(self, discord_cls):
        seat = TribeExternalGuildSeat.objects.create(
            binding=self.binding,
            user=self.user,
            discord_user_id=self.discord_user.id,
            discord_username="bearthatcares",
            status=TribeExternalGuildSeat.STATUS_PENDING_JOIN,
        )
        message = build_pending_join_dm_message(seat)
        self.assertIn("Fishermen", message)
        self.assertIn("discord.com/api/oauth2/authorize", message)
        self.assertTrue(send_pending_join_dm(seat))
        discord_cls.return_value.send_dm.assert_called_once()

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_inactive_membership_kicks(self, client_for_binding):
        client = client_for_binding.return_value
        client.get_user.return_value = {
            "user": {"id": str(self.discord_user.id)},
            "roles": [],
        }
        TribeExternalGuildSeat.objects.create(
            binding=self.binding,
            user=self.user,
            discord_user_id=self.discord_user.id,
            discord_username="bearthatcares",
            status=TribeExternalGuildSeat.STATUS_PRESENT,
            invited=True,
        )
        membership = TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        membership.status = TribeGroupMembership.STATUS_INACTIVE
        membership.history_inactive_reason = "left"
        with self.captureOnCommitCallbacks(execute=True):
            membership.save()

        seat = TribeExternalGuildSeat.objects.get(binding=self.binding)
        self.assertEqual(seat.status, TribeExternalGuildSeat.STATUS_REMOVED)
        client.kick_guild_member.assert_called()

    @patch("tribes.helpers.external_guild.send_pending_join_dm")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_membership_change_queues_seat_sync_after_commit(
        self, client_for_binding, send_dm
    ):
        """Approving or removing a member never waits on Discord."""
        client = client_for_binding.return_value
        client.get_user.side_effect = _unknown_member_error()
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            TribeGroupMembership.objects.create(
                user=self.user,
                tribe_group=self.tribe_group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        client_for_binding.assert_not_called()
        send_dm.assert_not_called()
        self.assertFalse(TribeExternalGuildSeat.objects.exists())

        for callback in callbacks:
            callback()
        seat = TribeExternalGuildSeat.objects.get(binding=self.binding)
        self.assertEqual(
            seat.status, TribeExternalGuildSeat.STATUS_PENDING_JOIN
        )
        send_dm.assert_called_once()

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_membership_without_binding_queues_nothing(
        self, client_for_binding
    ):
        self.binding.is_active = False
        self.binding.save()
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            TribeGroupMembership.objects.create(
                user=self.user,
                tribe_group=self.tribe_group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        self.assertEqual([], other_callbacks(callbacks))
        client_for_binding.assert_not_called()

    def _present_seat(self) -> TribeExternalGuildSeat:
        return TribeExternalGuildSeat.objects.create(
            binding=self.binding,
            user=self.user,
            discord_user_id=self.discord_user.id,
            discord_username="pilot",
            status=TribeExternalGuildSeat.STATUS_PRESENT,
            invited=True,
        )

    @patch("tribes.helpers.external_guild.DiscordClient")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_kick_permission_denied_alerts_once(
        self, client_for_binding, discord_cls
    ):
        client = client_for_binding.return_value
        client.kick_guild_member.side_effect = _missing_permissions_error()
        self._present_seat()

        for _ in range(CLEANUP_FAILURE_ALERT_THRESHOLD - 1):
            reconcile_external_guilds()
        discord_cls.return_value.create_message.assert_not_called()

        reconcile_external_guilds()
        seat = TribeExternalGuildSeat.objects.get()
        self.assertEqual(
            seat.status, TribeExternalGuildSeat.STATUS_CLEANUP_FAILED
        )
        self.assertEqual(seat.failure_count, CLEANUP_FAILURE_ALERT_THRESHOLD)
        self.assertIn("Missing Permissions", seat.last_error)
        self.assertIn("still in the guild", seat.last_error)
        discord_cls.return_value.create_message.assert_called_once()
        discord_cls.return_value.send_dm.assert_not_called()

        kicks_when_alerted = client.kick_guild_member.call_count
        reconcile_external_guilds()
        seat.refresh_from_db()
        self.assertEqual(seat.failure_count, CLEANUP_FAILURE_ALERT_THRESHOLD)
        self.assertEqual(
            seat.status, TribeExternalGuildSeat.STATUS_CLEANUP_FAILED
        )
        self.assertEqual(
            client.kick_guild_member.call_count, kicks_when_alerted
        )
        discord_cls.return_value.create_message.assert_called_once()

        TribeExternalGuildSeat.objects.filter(pk=seat.pk).update(
            updated_at=timezone.now() - CLEANUP_PERMISSION_RETRY
        )
        client.kick_guild_member.side_effect = None
        reconcile_external_guilds()
        seat.refresh_from_db()
        self.assertEqual(seat.status, TribeExternalGuildSeat.STATUS_REMOVED)
        discord_cls.return_value.create_message.assert_called_once()

    @patch("tribes.helpers.external_guild.DiscordClient")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_permission_denied_retry_does_not_realert(
        self, client_for_binding, discord_cls
    ):
        client = client_for_binding.return_value
        client.kick_guild_member.side_effect = _missing_permissions_error()
        seat = self._present_seat()
        seat.status = TribeExternalGuildSeat.STATUS_CLEANUP_FAILED
        seat.failure_count = 52
        seat.last_error = (
            "kick: 403 Missing Permissions (code 50013). "
            "Member is still in the guild; the bot cannot kick them "
            "(role hierarchy or missing Kick Members)."
        )
        seat.save(
            update_fields=[
                "status",
                "failure_count",
                "last_error",
                "updated_at",
            ]
        )
        TribeExternalGuildSeat.objects.filter(pk=seat.pk).update(
            updated_at=timezone.now() - CLEANUP_PERMISSION_RETRY
        )

        reconcile_external_guilds()
        # Retried after the cooldown, but the chiefs' task already says so.
        self.assertEqual(client.kick_guild_member.call_count, 1)
        discord_cls.return_value.create_message.assert_not_called()
        discord_cls.return_value.send_dm.assert_not_called()
        seat.refresh_from_db()
        self.assertEqual(seat.failure_count, 53)
        self.assertEqual(
            seat.status, TribeExternalGuildSeat.STATUS_CLEANUP_FAILED
        )

    @patch("tribes.helpers.external_guild.DiscordClient")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_existing_cleanup_failed_seat_does_not_realert(
        self, client_for_binding, discord_cls
    ):
        client = client_for_binding.return_value
        client.kick_guild_member.side_effect = _missing_permissions_error()
        seat = self._present_seat()
        seat.status = TribeExternalGuildSeat.STATUS_CLEANUP_FAILED
        seat.failure_count = 52
        seat.last_error = "kick: old"
        seat.save(update_fields=["status", "failure_count", "last_error"])

        reconcile_external_guilds()
        discord_cls.return_value.create_message.assert_not_called()
        discord_cls.return_value.send_dm.assert_not_called()
        seat.refresh_from_db()
        self.assertEqual(seat.failure_count, 53)
        self.assertEqual(
            seat.status, TribeExternalGuildSeat.STATUS_CLEANUP_FAILED
        )
        self.assertIn("Missing Permissions", seat.last_error)

    @patch("tribes.helpers.external_guild.notify_users")
    @patch("tribes.helpers.external_guild.DiscordClient")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_cleanup_alert_channel_failure_notifies_chiefs_once(
        self, client_for_binding, discord_cls, notify_users
    ):
        TribeGroupChief.objects.create(
            tribe_group=self.tribe_group, region="US", user=self.user
        )
        client = client_for_binding.return_value
        client.kick_guild_member.side_effect = _missing_permissions_error()
        discord_cls.return_value.create_message.side_effect = (
            requests.exceptions.HTTPError("403 channel")
        )
        self._present_seat()

        for _ in range(CLEANUP_FAILURE_ALERT_THRESHOLD + 1):
            reconcile_external_guilds()

        discord_cls.return_value.create_message.assert_called_once()
        # Through the notification system, so a chief can turn it off.
        discord_cls.return_value.send_dm.assert_not_called()
        notify_users.assert_called_once()
        users, type_key, context = notify_users.call_args.args
        self.assertEqual(users, [self.user])
        self.assertEqual(type_key, TRIBE_EXTERNAL_GUILD_CLEANUP_KEY)
        self.assertEqual(context["group_name"], "Fishermen")
        self.assertIn("Missing Permissions", context["error"])

    @patch("tribes.helpers.external_guild.notify_users")
    @patch("tribes.helpers.external_guild.DiscordClient")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_cleanup_alert_without_channel_notifies_chiefs(
        self, client_for_binding, discord_cls, notify_users
    ):
        self.binding.alert_channel_id = None
        self.binding.save(update_fields=["alert_channel_id"])
        TribeGroupChief.objects.create(
            tribe_group=self.tribe_group, region="US", user=self.user
        )
        client = client_for_binding.return_value
        client.kick_guild_member.side_effect = _missing_permissions_error()
        self._present_seat()

        for _ in range(CLEANUP_FAILURE_ALERT_THRESHOLD):
            reconcile_external_guilds()

        discord_cls.return_value.create_message.assert_not_called()
        discord_cls.return_value.send_dm.assert_not_called()
        notify_users.assert_called_once()

    @patch("tribes.helpers.external_guild.notify_users")
    @patch("tribes.helpers.external_guild.DiscordClient")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_cleanup_failure_opens_the_chiefs_task_on_commit(
        self, client_for_binding, discord_cls, notify_users
    ):
        del discord_cls, notify_users
        client = client_for_binding.return_value
        client.kick_guild_member.side_effect = _missing_permissions_error()
        self._present_seat()

        for _ in range(CLEANUP_FAILURE_ALERT_THRESHOLD - 1):
            reconcile_external_guilds()
        with self.captureOnCommitCallbacks() as callbacks:
            reconcile_external_guilds()
        refreshes = [c for c in callbacks if is_task_refresh(c)]
        self.assertEqual(len(refreshes), 1)
        self.assertEqual(refreshes[0].args, ("external_guild_cleanup",))

    @patch("tribes.helpers.external_guild.client_for_binding")
    @patch("discord.signals.remove_all_roles_from_guild_member")
    def test_seat_survives_user_delete_with_username_snapshot(
        self, remove_roles_mock, client_for_binding
    ):
        del remove_roles_mock
        seat = TribeExternalGuildSeat.objects.create(
            binding=self.binding,
            user=self.user,
            discord_user_id=self.discord_user.id,
            discord_username="bearthatcares",
            discord_nickname="[A-RAT] BearThatCares",
            eve_name="BearThatCares",
            status=TribeExternalGuildSeat.STATUS_PRESENT,
            invited=True,
        )
        offboard_user(self.user.id)
        seat.refresh_from_db()
        self.assertIsNone(seat.user_id)
        self.assertEqual(seat.discord_username, "bearthatcares")
        client_for_binding.return_value.kick_guild_member.assert_called()

    def test_active_membership_without_binding_creates_no_seat(self):
        self.binding.delete()
        TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        self.assertFalse(TribeExternalGuildSeat.objects.exists())

    def test_seed_fishermen_external_guild_is_idempotent(self):
        existing_id = self.binding.pk
        binding = seed_fishermen_external_guild()
        self.assertEqual(binding.pk, existing_id)
        self.assertEqual(binding.member_role_id, 111)

    def test_seed_fishermen_external_guild_creates_missing_binding(self):
        self.binding.delete()
        binding = seed_fishermen_external_guild()
        self.assertIsNotNone(binding)
        self.assertEqual(binding.tribe_group_id, self.tribe_group.id)
        self.assertEqual(binding.member_role_id, FISHERMEN_MEMBER_ROLE_ID)
        self.assertEqual(binding.alert_channel_id, FISHERMEN_ALERT_CHANNEL_ID)
        self.assertTrue(binding.is_active)

    @patch("tribes.helpers.external_guild.send_pending_join_dm")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_reconciler_backfills_seats_for_active_members(
        self, client_for_binding, send_dm
    ):
        self.binding.delete()
        TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        self.assertFalse(TribeExternalGuildSeat.objects.exists())

        client = client_for_binding.return_value
        client.get_members.return_value = []
        client.get_user.side_effect = _unknown_member_error()
        stats = reconcile_external_guilds()

        self.assertEqual(stats["seats_ensured"], 1)
        seat = TribeExternalGuildSeat.objects.get()
        self.assertEqual(seat.user_id, self.user.id)
        self.assertEqual(
            seat.status, TribeExternalGuildSeat.STATUS_PENDING_JOIN
        )
        send_dm.assert_called_once()

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_reconciler_does_not_kick_unseated_role_holders(
        self, client_for_binding
    ):
        client = client_for_binding.return_value
        client.get_members.return_value = [
            {
                "user": {"id": "999", "username": "stray", "bot": False},
                "roles": [str(self.binding.member_role_id)],
            },
            {
                "user": {"id": "1000", "username": "normal", "bot": False},
                "roles": [],
            },
        ]
        stats = reconcile_external_guilds()
        self.assertEqual(stats["kicked"], 0)
        client.kick_guild_member.assert_not_called()

    @patch("tribes.helpers.external_guild.send_pending_join_dm")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_reconciler_dms_when_present_seat_leaves_guild(
        self, client_for_binding, send_dm
    ):
        client = client_for_binding.return_value
        client.get_user.side_effect = _unknown_member_error()
        with self.captureOnCommitCallbacks(execute=True):
            TribeGroupMembership.objects.create(
                user=self.user,
                tribe_group=self.tribe_group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        seat = TribeExternalGuildSeat.objects.get()
        seat.status = TribeExternalGuildSeat.STATUS_PRESENT
        seat.save(update_fields=["status", "updated_at"])
        send_dm.reset_mock()

        stats = reconcile_external_guilds()
        self.assertEqual(stats["kicked"], 0)
        seat.refresh_from_db()
        self.assertEqual(
            seat.status, TribeExternalGuildSeat.STATUS_PENDING_JOIN
        )
        send_dm.assert_called_once()

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_oauth_join_targets_binding_guild_only(self, client_for_binding):
        client = client_for_binding.return_value
        seat = TribeExternalGuildSeat.objects.create(
            binding=self.binding,
            user=self.user,
            discord_user_id=self.discord_user.id,
            discord_username="bearthatcares",
            status=TribeExternalGuildSeat.STATUS_PENDING_JOIN,
        )
        client.get_user.return_value = {
            "user": {
                "id": str(self.discord_user.id),
                "username": "bearthatcares",
            },
            "nick": "Bear",
            "roles": [],
        }
        self._set_primary()
        ok = join_seat_with_oauth_token(seat, "oauth-token")
        self.assertTrue(ok)
        client.add_guild_member.assert_called_once_with(
            self.discord_user.id, "oauth-token"
        )
        client.add_user_role.assert_called_once_with(
            self.discord_user.id, self.binding.member_role_id
        )
        client.update_user.assert_called_once_with(
            self.discord_user.id, "[FL33T] Gray Vixen"
        )
        seat.refresh_from_db()
        self.assertEqual(seat.status, TribeExternalGuildSeat.STATUS_PRESENT)
        self.assertEqual(seat.discord_nickname, "[FL33T] Gray Vixen")

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_apply_seat_skips_nick_patch_when_already_expected(
        self, client_for_binding
    ):
        client = client_for_binding.return_value
        self._set_primary()
        seat = TribeExternalGuildSeat.objects.create(
            binding=self.binding,
            user=self.user,
            discord_user_id=self.discord_user.id,
            discord_username="bearthatcares",
            discord_nickname="old",
            eve_name="Gray Vixen",
            status=TribeExternalGuildSeat.STATUS_PRESENT,
        )
        client.get_user.return_value = {
            "user": {
                "id": str(self.discord_user.id),
                "username": "bearthatcares",
            },
            "nick": "[FL33T] Gray Vixen",
            "roles": [str(self.binding.member_role_id)],
        }
        apply_seat(seat, entitled=True)
        client.update_user.assert_not_called()
        seat.refresh_from_db()
        self.assertEqual(seat.discord_nickname, "[FL33T] Gray Vixen")

    def _seat_in_guild(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self._set_primary()
        return TribeExternalGuildSeat.objects.create(
            binding=self.binding,
            user=self.user,
            discord_user_id=self.discord_user.id,
            discord_username="bearthatcares",
            eve_name="Gray Vixen",
            status=TribeExternalGuildSeat.STATUS_PRESENT,
        )

    def _member(self, roles):
        return {
            "user": {
                "id": str(self.discord_user.id),
                "username": "bearthatcares",
            },
            "nick": "Bear",
            "roles": roles,
        }

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_apply_seat_grants_the_role_only_when_missing(
        self, client_for_binding
    ):
        client = client_for_binding.return_value
        seat = self._seat_in_guild()

        client.get_user.return_value = self._member(
            [str(self.binding.member_role_id)]
        )
        apply_seat(seat, entitled=True)
        client.add_user_role.assert_not_called()

        client.get_user.return_value = self._member(["1"])
        apply_seat(seat, entitled=True)
        client.add_user_role.assert_called_once_with(
            self.discord_user.id, self.binding.member_role_id
        )

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_a_refused_nickname_waits_a_day_or_a_new_name(
        self, client_for_binding
    ):
        client = client_for_binding.return_value
        client.update_user.side_effect = _missing_permissions_error()
        seat = self._seat_in_guild()
        client.get_user.return_value = self._member([])

        apply_seat(seat, entitled=True)
        apply_seat(seat, entitled=True)
        self.assertEqual(client.update_user.call_count, 1)
        self.assertEqual(seat.status, TribeExternalGuildSeat.STATUS_PRESENT)

        # A new main is a new name: ask again.
        with patch(
            "tribes.helpers.external_guild._refresh_eve_name",
            side_effect=lambda seat: setattr(seat, "eve_name", "Red Vixen"),
        ):
            apply_seat(seat, entitled=True)
        self.assertEqual(client.update_user.call_count, 2)

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_a_nickname_error_that_may_pass_is_tried_again(
        self, client_for_binding
    ):
        client = client_for_binding.return_value
        client.update_user.side_effect = requests.ConnectionError("down")
        seat = self._seat_in_guild()
        client.get_user.return_value = self._member([])

        apply_seat(seat, entitled=True)
        apply_seat(seat, entitled=True)
        self.assertEqual(client.update_user.call_count, 2)

    @patch("tribes.helpers.external_guild.send_pending_join_dm")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_reconciler_backfills_nicks_for_present_seats(
        self, client_for_binding, send_dm
    ):
        del send_dm
        client = client_for_binding.return_value
        self._set_primary()
        client.get_user.side_effect = _unknown_member_error()
        with self.captureOnCommitCallbacks(execute=True):
            TribeGroupMembership.objects.create(
                user=self.user,
                tribe_group=self.tribe_group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        seat = TribeExternalGuildSeat.objects.get(binding=self.binding)
        self.assertEqual(
            seat.status, TribeExternalGuildSeat.STATUS_PENDING_JOIN
        )
        seat.status = TribeExternalGuildSeat.STATUS_PRESENT
        seat.discord_nickname = "[A-RAT] BearThatCares"
        seat.save(update_fields=["status", "discord_nickname", "updated_at"])
        client.get_user.side_effect = None
        client.get_user.return_value = {
            "user": {
                "id": str(self.discord_user.id),
                "username": "bearthatcares",
            },
            "nick": "[A-RAT] BearThatCares",
            "roles": [str(self.binding.member_role_id)],
        }
        client.get_members.return_value = [
            {
                "user": {
                    "id": str(self.discord_user.id),
                    "username": "bearthatcares",
                    "bot": False,
                },
                "nick": "[A-RAT] BearThatCares",
                "roles": [str(self.binding.member_role_id)],
            }
        ]
        client.update_user.reset_mock()
        stats = reconcile_external_guilds()
        self.assertGreaterEqual(stats["nicks_updated"], 1)
        client.update_user.assert_called_with(
            self.discord_user.id, "[FL33T] Gray Vixen"
        )
        seat.refresh_from_db()
        self.assertEqual(seat.discord_nickname, "[FL33T] Gray Vixen")

    @override_settings(WEB_LINK_URL="https://my.minmatar.org")
    def test_oauth_state_roundtrip(self):
        state = encode_oauth_state(
            group_id=19,
            user_id=92,
            redirect_url="https://my.minmatar.org/alliance/tribes/",
        )
        payload = decode_oauth_state(state)
        self.assertEqual(payload["group_id"], 19)
        self.assertEqual(payload["user_id"], 92)

    def test_append_query_without_second_question_mark(self):
        url = append_query(
            "http://localhost:4321/alliance/tribes/?tribe=pulse",
            external_guild="joined",
        )
        self.assertEqual(
            url,
            "http://localhost:4321/alliance/tribes/?tribe=pulse&external_guild=joined",
        )

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_prepare_seats_for_user_delete_direct(self, client_for_binding):
        seat = TribeExternalGuildSeat.objects.create(
            binding=self.binding,
            user=self.user,
            discord_user_id=self.discord_user.id,
            discord_username="bearthatcares",
            status=TribeExternalGuildSeat.STATUS_PRESENT,
            invited=True,
        )
        prepare_seats_for_user_delete(self.user)
        seat.refresh_from_db()
        self.assertIsNone(seat.user_id)
        client_for_binding.return_value.kick_guild_member.assert_called_once()

    def _leave(self):
        membership = TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        membership.status = TribeGroupMembership.STATUS_INACTIVE
        membership.history_inactive_reason = "left"
        with self.captureOnCommitCallbacks(execute=True):
            membership.save()

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_someone_already_on_the_server_is_never_kicked(
        self, client_for_binding
    ):
        client = client_for_binding.return_value
        client.get_user.return_value = {"roles": []}
        seat = self._present_seat()
        seat.invited = False
        seat.save(update_fields=["invited"])

        self._leave()

        client.kick_guild_member.assert_not_called()
        client.remove_user_role.assert_called_once_with(
            self.discord_user.id, self.binding.member_role_id
        )
        seat.refresh_from_db()
        self.assertEqual(seat.status, TribeExternalGuildSeat.STATUS_REMOVED)

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_rejoining_on_their_own_after_a_kick_is_never_kicked_again(
        self, client_for_binding
    ):
        client = client_for_binding.return_value
        client.get_user.return_value = {"roles": []}
        seat = self._present_seat()
        seat.invited = True
        seat.save(update_fields=["invited"])
        self._leave()
        client.kick_guild_member.assert_called_once()
        client.reset_mock()

        # Back in the group, and already on the server by their own doing.
        membership = TribeGroupMembership.objects.get(user=self.user)
        membership.status = TribeGroupMembership.STATUS_ACTIVE
        with self.captureOnCommitCallbacks(execute=True):
            membership.save()
        seat.refresh_from_db()
        self.assertFalse(seat.invited)

        membership.status = TribeGroupMembership.STATUS_INACTIVE
        membership.history_inactive_reason = "left"
        with self.captureOnCommitCallbacks(execute=True):
            membership.save()
        client.kick_guild_member.assert_not_called()
        client.remove_user_role.assert_called_once()

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_nothing_is_removed_from_the_alliance_server(
        self, client_for_binding
    ):
        client = client_for_binding.return_value
        self._present_seat()
        DiscordGuild.objects.filter(is_primary=True).update(is_primary=False)
        self.guild.is_primary = True
        self.guild.save(update_fields=["is_primary"])

        reconcile_external_guilds()

        client.kick_guild_member.assert_not_called()
        client.remove_user_role.assert_not_called()

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_a_switched_off_binding_is_paused(self, client_for_binding):
        seat = self._present_seat()
        seat.invited = True
        seat.save(update_fields=["invited"])
        self.binding.is_active = False
        self.binding.save(update_fields=["is_active"])

        self._leave()
        reconcile_external_guilds()
        prepare_seats_for_user_delete(self.user)

        client_for_binding.assert_not_called()
        seat.refresh_from_db()
        self.assertEqual(seat.status, TribeExternalGuildSeat.STATUS_PRESENT)

    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_joining_through_the_site_marks_who_the_binding_added(
        self, client_for_binding
    ):
        client = client_for_binding.return_value
        client.get_user.return_value = {"roles": []}
        for added in (False, True):
            with self.subTest(added=added):
                client.add_guild_member.return_value = added
                TribeExternalGuildSeat.objects.all().delete()
                seat = TribeExternalGuildSeat.objects.create(
                    binding=self.binding,
                    user=self.user,
                    discord_user_id=self.discord_user.id,
                )
                join_seat_with_oauth_token(seat, "oauth-token")
                seat.refresh_from_db()
                self.assertEqual(seat.invited, added)

    @patch("tribes.helpers.external_guild.INVITES_PER_RECONCILE", 2)
    @patch("tribes.helpers.external_guild.send_pending_join_dm")
    @patch("tribes.helpers.external_guild.client_for_binding")
    def test_invites_go_out_in_batches(self, client_for_binding, send_dm):
        client_for_binding.return_value.get_user.side_effect = (
            _unknown_member_error()
        )
        no_discord = User.objects.create_user(username="no-discord")
        users = [no_discord]
        for number in range(3):
            user = User.objects.create_user(username=f"member{number}")
            DiscordUser.objects.create(
                id=500 + number, discord_tag=f"m{number}#0", user=user
            )
            users.append(user)
        for user in users:
            TribeGroupMembership.objects.create(
                user=user,
                tribe_group=self.tribe_group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        TribeExternalGuildSeat.objects.all().delete()
        send_dm.reset_mock()

        reconcile_external_guilds()
        self.assertEqual(send_dm.call_count, 2)
        reconcile_external_guilds()
        self.assertEqual(send_dm.call_count, 3)


@override_settings(
    DISCORD_EXTERNAL_GUILD_REDIRECT_URL=(
        "http://localhost:4321/redirects/external_guild_callback"
    ),
    DISCORD_CLIENT_ID="client-id",
    WEB_LINK_URL="https://my.minmatar.org",
)
class ExternalGuildJoinEndpointTestCase(TestCase):
    """GET /api/tribes/external-guild/join tells the site why a join can't start."""

    URL = "/api/tribes/external-guild/join"

    def setUp(self):
        guild = DiscordGuild.objects.create(
            guild_id=834087499658952735,
            name="Fishermen",
            is_primary=False,
            is_active=True,
        )
        tribe = Tribe.objects.create(name="Pulse", slug="pulse")
        self.group = TribeGroup.objects.create(
            tribe=tribe, name="Fishermen", code="pulse.fishermen"
        )
        self.binding = TribeExternalGuild.objects.create(
            tribe_group=self.group,
            guild=guild,
            member_role_id=111,
            is_active=True,
        )
        self.user = User.objects.create_user(username="pilot")
        self.group_path = f"/alliance/tribes/{tribe.id}/{self.group.id}/"

    def _get(self, group_id=None, **params):
        token = jwt.encode(
            {"user_id": self.user.pk}, settings.SECRET_KEY, "HS256"
        )
        return self.client.get(
            self.URL,
            {"group_id": group_id or self.group.id, **params},
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

    def _seat(self, status):
        return TribeExternalGuildSeat.objects.create(
            binding=self.binding,
            user=self.user,
            discord_user_id=124039469488799746,
            discord_username="pilot",
            status=status,
        )

    def test_member_without_a_seat_gets_no_seat_and_the_group_page(self):
        response = self._get()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["code"], "no_seat")
        self.assertEqual(response.json()["return_path"], self.group_path)

    def test_group_without_binding_gets_no_binding(self):
        self.binding.is_active = False
        self.binding.save()

        response = self._get()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["code"], "no_binding")
        self.assertEqual(response.json()["return_path"], self.group_path)

    def test_unknown_group_has_no_return_path(self):
        response = self._get(group_id=999999)

        self.assertEqual(response.json()["code"], "no_binding")
        self.assertIsNone(response.json()["return_path"])

    def test_removed_seat_pending_cleanup_gets_seat_status(self):
        self._seat(TribeExternalGuildSeat.STATUS_PENDING_REMOVE)

        response = self._get()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "seat_status")

    @override_settings(DISCORD_EXTERNAL_GUILD_REDIRECT_URL="")
    def test_missing_oauth_settings_gets_misconfigured(self):
        response = self._get()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "misconfigured")

    def test_join_without_redirect_returns_to_the_group_page(self):
        self._seat(TribeExternalGuildSeat.STATUS_PENDING_JOIN)

        response = self._get()

        self.assertEqual(response.status_code, 200)
        state = parse_qs(urlsplit(response.json()["authorize_url"]).query)[
            "state"
        ][0]
        self.assertEqual(
            decode_oauth_state(state)["redirect_url"],
            f"https://my.minmatar.org{self.group_path}",
        )

    def test_expired_dm_link_lands_on_the_tribes_index_with_a_message(self):
        response = self.client.get(
            "/api/tribes/external-guild/callback",
            {"code": "abc", "state": "not-a-valid-or-expired-state"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            "https://my.minmatar.org/alliance/tribes/?external_guild=expired",
        )


class AllowlistedRedirectUrlTestCase(TestCase):
    """The return page signed into the OAuth state is always a page of this website."""

    def setUp(self):
        self.base = site_url()

    def test_site_paths_and_site_urls_are_kept(self):
        self.assertEqual(
            allowlisted_redirect_url("/alliance/tribes/"),
            f"{self.base.rstrip('/')}/alliance/tribes/",
        )
        own = f"{self.base.rstrip('/')}/alliance/tribes/1/2/"
        self.assertEqual(allowlisted_redirect_url(own), own)

    def test_other_hosts_and_hostless_schemes_become_the_site_root(self):
        for url in (
            "http:evil.example/x",
            "https:evil.example",
            "//evil.example/x",
            "https://evil.example/x",
            "javascript:alert(1)",
            "evil.example/x",
            f"https://user@evil.example@{urlsplit(self.base).netloc}/x",
            "ftp://" + urlsplit(self.base).netloc + "/x",
        ):
            with self.subTest(url=url):
                self.assertEqual(allowlisted_redirect_url(url), self.base)
