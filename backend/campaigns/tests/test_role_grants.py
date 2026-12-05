"""A role holder added by character gets the Discord role as soon as they
can: linking Discord queues a sync, and "Re-invite" gives it there and then
to a holder already on the server. When Discord refuses, the row says why
(``grant_error``) instead of "Waiting for Discord"."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import timezone
from requests.exceptions import HTTPError

from campaigns import tasks
from campaigns.models import CampaignRole, CampaignRoleMember, CampaignStatus
from campaigns.services import role_invites, role_suggestions
from campaigns.services import roles as role_service
from campaigns.tests.helpers import auth_headers, grant, make_campaign
from discord.models import DiscordUser
from eveonline.models import EveCharacter, EvePlayer

BASE = "/api/campaigns"
SERVER = 555
FC_ROLE = 7001


def _http_error(status: int, code: int | None = None) -> HTTPError:
    response = MagicMock(status_code=status)
    response.json.return_value = {"code": code} if code else {}
    return HTTPError(response=response)


def _member(discord_id, *role_ids):
    return {
        "user": {"id": str(discord_id), "username": f"user{discord_id}"},
        "nick": "",
        "roles": [str(role_id) for role_id in role_ids],
    }


class RoleGrantTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        now = timezone.now()
        self.campaign = make_campaign(
            slug="operation-anvil",
            short_code="ANV",
            name="Operation Anvil",
            kind="strategic",
            status=CampaignStatus.SCHEDULED,
            start_at=now + timedelta(days=7),
            end_at=now + timedelta(days=60),
            undisclosed=True,
        )
        self.campaign.coordination_guild_id = SERVER
        self.campaign.save(update_fields=["coordination_guild_id"])
        self.fc = CampaignRole.objects.create(
            campaign=self.campaign,
            kind="fc",
            discord_role_id=FC_ROLE,
            discord_role_name="FC",
        )
        self.manager = User.objects.create(username="director")
        grant(self.manager, "view_campaign", "change_campaign")
        self.pilot = User.objects.create(username="pilot")
        character = EveCharacter.objects.create(
            character_id=4001, character_name="Pilot Main", user=self.pilot
        )
        EvePlayer.objects.create(user=self.pilot, primary_character=character)

    def _link(self, user=None, discord_id=111):
        return DiscordUser.objects.create(
            id=discord_id, discord_tag="pilot", user=user or self.pilot
        )

    def _site_row(self, **fields):
        values = {
            "role": self.fc,
            "source": CampaignRoleMember.Source.SITE,
            "character_id": 4001,
            "character_name": "Pilot Main",
            "added_by": self.manager,
        }
        values.update(fields)
        return CampaignRoleMember.objects.create(**values)

    def _invite(self, member, client):
        with patch.object(
            role_service, "_client", return_value=client
        ), patch.object(
            role_invites, "is_on_server", return_value=True
        ), patch.object(
            role_invites, "join_url"
        ) as join, patch(
            "notifications.service.notify_user"
        ) as notify:
            response = self.client.post(
                f"{BASE}/{self.campaign.slug}/roles/fc/members/"
                f"{member.id}/invite",
                **auth_headers(self.manager),
            )
        join.assert_not_called()
        return response, notify

    def _sync(self, client):
        with patch.object(
            role_service, "_client", return_value=client
        ), patch.object(role_suggestions, "_in_eve", return_value={}):
            role_service.sync(self.campaign)

    def _roster_row(self):
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/roles", **auth_headers(self.manager)
        )
        self.assertEqual(response.status_code, 200, response.content)
        fc = next(r for r in response.json()["roles"] if r["kind"] == "fc")
        [row] = fc["members"]
        return row

    # Linking Discord --------------------------------------------------

    def test_linking_discord_queues_a_sync_for_their_pending_rows(self):
        self._site_row()
        with patch.object(
            tasks.sync_campaign_roles, "delay"
        ) as delay, self.captureOnCommitCallbacks(execute=True):
            self._link()
        delay.assert_called_once_with(self.campaign.id)

    def test_one_sync_per_campaign_however_many_rows(self):
        self._site_row()
        recon = CampaignRole.objects.create(
            campaign=self.campaign, kind="recon", discord_role_id=7002
        )
        self._site_row(role=recon, character_name="Zed Alt")
        with patch.object(
            tasks.sync_campaign_roles, "delay"
        ) as delay, self.captureOnCommitCallbacks(execute=True):
            self._link()
        delay.assert_called_once_with(self.campaign.id)

    def test_a_row_tied_to_the_user_counts_too(self):
        stranger = User.objects.create(username="alt-owner")
        self._site_row(character_id=9999, user=stranger)
        with patch.object(
            tasks.sync_campaign_roles, "delay"
        ) as delay, self.captureOnCommitCallbacks(execute=True):
            self._link(user=stranger, discord_id=222)
        delay.assert_called_once_with(self.campaign.id)

    def test_nothing_is_queued_without_a_pending_row_to_grant(self):
        # No Discord role picked: nothing a sync could give.
        self.fc.discord_role_id = None
        self.fc.save(update_fields=["discord_role_id"])
        self._site_row()
        finished = make_campaign(
            slug="done", short_code="DON", status=CampaignStatus.COMPLETED
        )
        done_fc = CampaignRole.objects.create(
            campaign=finished, kind="fc", discord_role_id=FC_ROLE
        )
        self._site_row(role=done_fc)
        with patch.object(
            tasks.sync_campaign_roles, "delay"
        ) as delay, self.captureOnCommitCallbacks(execute=True):
            self._link()
        delay.assert_not_called()

    def test_a_queue_failure_never_breaks_linking(self):
        self._site_row()
        with patch.object(
            tasks.sync_campaign_roles,
            "delay",
            side_effect=RuntimeError("broker down"),
        ), self.captureOnCommitCallbacks(execute=True):
            self._link()
        self.assertTrue(DiscordUser.objects.filter(id=111).exists())

    # Re-invite --------------------------------------------------------

    def test_reinvite_gives_an_on_server_linked_holder_the_role(self):
        self._link()
        member = self._site_row(user=self.pilot)
        client = MagicMock()
        response, notify = self._invite(member, client)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["granted"])
        client.add_user_role.assert_called_once_with(111, FC_ROLE)
        member.refresh_from_db()
        self.assertEqual(member.source, CampaignRoleMember.Source.DISCORD)
        self.assertEqual(member.discord_user_id, 111)
        # The DM still goes out, without a join link.
        notify.assert_called_once()
        self.assertEqual(notify.call_args.args[2]["join_url"], "")

    def test_reinvite_without_a_discord_role_only_sends_the_dm(self):
        self._link()
        self.fc.discord_role_id = None
        self.fc.save(update_fields=["discord_role_id"])
        member = self._site_row(user=self.pilot)
        client = MagicMock()
        response, notify = self._invite(member, client)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()["granted"])
        client.add_user_role.assert_not_called()
        notify.assert_called_once()

    # Grant failures ---------------------------------------------------

    def test_a_refused_grant_is_recorded_and_a_later_success_clears_it(self):
        self._link()
        member = self._site_row(user=self.pilot)
        client = MagicMock()
        client.get_members.return_value = [_member(111)]
        client.get_roles.return_value = []
        client.add_user_role.side_effect = _http_error(403, 50013)
        self._sync(client)
        member.refresh_from_db()
        self.assertEqual(member.source, CampaignRoleMember.Source.SITE)
        self.assertEqual(
            member.grant_error,
            "The bot can't give this role: move its role above FC or give "
            "it Manage Roles.",
        )
        self.assertIsNotNone(member.grant_failed_at)

        # Re-invite after the bot's role was moved up.
        response, _ = self._invite(member, MagicMock())
        self.assertTrue(response.json()["granted"])
        member.refresh_from_db()
        self.assertIsNone(member.grant_error)
        self.assertIsNone(member.grant_failed_at)

    def test_a_refused_reinvite_keeps_the_row_waiting_with_the_reason(self):
        self._link()
        member = self._site_row(user=self.pilot)
        client = MagicMock()
        client.add_user_role.side_effect = _http_error(500)
        response, notify = self._invite(member, client)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()["granted"])
        member.refresh_from_db()
        self.assertEqual(member.source, CampaignRoleMember.Source.SITE)
        self.assertIn("HTTP 500", member.grant_error)
        notify.assert_called_once()

    def test_a_sync_that_succeeds_replaces_the_failed_row(self):
        self._link()
        self._site_row(
            user=self.pilot,
            grant_error="The bot can't give this role.",
            grant_failed_at=timezone.now(),
        )
        client = MagicMock()
        client.get_members.return_value = [_member(111)]
        client.get_roles.return_value = []
        self._sync(client)
        [row] = CampaignRoleMember.objects.filter(role=self.fc)
        self.assertEqual(row.source, CampaignRoleMember.Source.DISCORD)
        self.assertIsNone(row.grant_error)

    def test_roles_endpoint_returns_the_grant_error(self):
        self._site_row(user=self.pilot, grant_error="The bot can't give it.")
        self.assertEqual(
            self._roster_row()["grant_error"], "The bot can't give it."
        )

    def test_roles_endpoint_grant_error_is_null_while_nothing_failed(self):
        self._site_row(user=self.pilot)
        row = self._roster_row()
        self.assertIsNone(row["grant_error"])
