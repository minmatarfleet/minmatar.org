"""People invited to a campaign get an Eve mail, above all those not on the
site: what they were added to, how to sign in, and where to go."""

from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from celery.exceptions import Retry
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, SimpleTestCase, TestCase
from django.utils import timezone

from campaigns.models import (
    CampaignCoordinator,
    CampaignRoleMember,
    CampaignStatus,
)
from campaigns.services import coordinators, invite_mail, role_invites
from campaigns.services import roles as role_service
from campaigns.tasks import mail_campaign_invite
from campaigns.tests.helpers import auth_headers, grant, make_campaign
from eveonline.models import EveCharacter, EvePlayer
from notifications.channels import ChannelSendError, EveMailRefused
from notifications.models import NotificationDelivery
from notifications.types.campaigns import (
    ROLE_ACCESS,
    render_coordinator_invited,
)

BASE = "/api/campaigns"
JOIN = "https://discord.gg/abc123"
SEND = "notifications.channels.send_eve_mail_to_character"
STRANGER = {
    "character_id": 9999,
    "character_name": "Stranger",
    "corporation_name": "",
    "alliance_name": "",
}


class InviteMailTestCase(TestCase):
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
        self.manager = User.objects.create(username="director")
        grant(self.manager, "view_campaign", "change_campaign")
        main = EveCharacter.objects.create(
            character_id=4000, character_name="Director", user=self.manager
        )
        EvePlayer.objects.create(user=self.manager, primary_character=main)
        self.recon = role_service.ensure_roles(self.campaign)[3]
        for target in (
            patch.object(role_invites, "join_url", return_value=JOIN),
            patch.object(role_invites, "is_on_server", return_value=False),
            patch("campaigns.tasks.sync_campaign_roles.delay"),
            patch("notifications.service._enqueue_delivery"),
        ):
            target.start()
            self.addCleanup(target.stop)
        mail = patch(SEND)
        self.mail = mail.start()
        self.addCleanup(mail.stop)

    def _role_row(self, **fields):
        return CampaignRoleMember.objects.create(
            role=self.recon,
            source=CampaignRoleMember.Source.SITE,
            character_id=9999,
            character_name="Stranger",
            added_by=self.manager,
            **fields,
        )

    def _coordinator(self, **fields):
        return CampaignCoordinator.objects.create(
            campaign=self.campaign,
            character_id=9999,
            character_name="Stranger",
            invited_by=self.manager,
            **fields,
        )

    def _post(self, path, payload=None):
        # Mail tasks run as the request commits.
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"{BASE}/{self.campaign.slug}/{path}",
                payload or {},
                content_type="application/json",
                **auth_headers(self.manager),
            )

    def _signs_in(self):
        pilot = User.objects.create(username="stranger")
        with self.captureOnCommitCallbacks(execute=True):
            EveCharacter.objects.create(
                character_id=9999, character_name="Stranger", user=pilot
            )
        return set(
            NotificationDelivery.objects.filter(user=pilot).values_list(
                "channel", flat=True
            )
        )

    # Inviting -----------------------------------------------------------

    def test_someone_not_on_the_site_is_mailed_when_given_a_role(self):
        with patch.object(coordinators, "lookup", return_value=STRANGER):
            response = self._post(
                "roles/recon/members", {"character_name": "Stranger"}
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.mail.assert_called_once()
        character_id, subject, body = self.mail.call_args.args
        self.assertEqual(character_id, 9999)
        self.assertIn("Operation Anvil", subject)
        self.assertIn("Director added you to Operation Anvil", body)
        self.assertIn("as Recon", body)
        self.assertIn(JOIN, body)
        self.assertIsNotNone(CampaignRoleMember.objects.get().mailed_at)

    def test_someone_not_on_the_site_is_mailed_when_made_coordinator(self):
        with patch.object(coordinators, "lookup", return_value=STRANGER):
            response = self._post(
                "coordinators", {"character_name": "Stranger"}
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.mail.assert_called_once()
        self.assertIn("as a coordinator", self.mail.call_args.args[2])

    def test_inviting_again_does_not_mail_twice(self):
        with patch.object(coordinators, "lookup", return_value=STRANGER):
            for _ in range(2):
                self._post(
                    "roles/recon/members", {"character_name": "Stranger"}
                )
        self.mail.assert_called_once()

    def test_someone_on_the_site_gets_the_notification_by_mail_too(self):
        self._role_row()
        self.assertIn("eve_mail", self._signs_in())
        self.mail.assert_not_called()

    def test_signing_in_from_the_mail_sends_no_second_mail(self):
        for row in (self._role_row, self._coordinator):
            row(mailed_at=timezone.now())
        channels = self._signs_in()
        self.assertIn("discord", channels)
        self.assertNotIn("eve_mail", channels)

    def test_nobody_is_mailed_once_the_campaign_is_over(self):
        self.campaign.status = CampaignStatus.COMPLETED
        self.campaign.save(update_fields=["status"])
        row = self._coordinator()
        self.assertFalse(invite_mail.queue(row))
        self.assertFalse(mail_campaign_invite("coordinator", row.id))
        self.mail.assert_not_called()

    def test_removed_or_signed_in_before_the_mail_went_out(self):
        row = self._role_row()
        EveCharacter.objects.create(
            character_id=9999, character_name="Stranger", user=self.manager
        )
        self.assertFalse(mail_campaign_invite("role", row.id))
        self.assertFalse(mail_campaign_invite("role", 123456))
        self.mail.assert_not_called()

    # Mailing people already invited --------------------------------------

    def test_a_coordinator_invited_earlier_can_be_mailed(self):
        row = self._coordinator()
        response = self._post(f"coordinators/{row.id}/invite")
        self.assertEqual(response.status_code, 200, response.content)
        self.mail.assert_called_once()
        out = response.json()[0]
        self.assertTrue(out["can_mail"])
        # A second press within the hour is refused.
        response = self._post(f"coordinators/{row.id}/invite")
        self.assertEqual(response.status_code, 400)
        self.mail.assert_called_once()

    def test_a_role_holder_not_on_the_site_can_be_mailed_again(self):
        row = self._role_row(mailed_at=timezone.now() - timedelta(days=2))
        path = f"roles/recon/members/{row.id}/invite"
        self.assertEqual(self._post(path).status_code, 200)
        self.mail.assert_called_once()
        self.assertEqual(self._post(path).status_code, 400)
        self.mail.assert_called_once()

    def test_a_coordinator_who_signed_in_is_not_mailed(self):
        row = self._coordinator()
        self._signs_in()
        response = self._post(f"coordinators/{row.id}/invite")
        self.assertEqual(response.status_code, 400)
        self.mail.assert_not_called()

    def test_only_managers_mail_coordinators(self):
        row = self._coordinator()
        member = User.objects.create(username="member")
        grant(member, "view_campaign")
        url = f"{BASE}/{self.campaign.slug}/coordinators/{row.id}/invite"
        response = self.client.post(url, **auth_headers(member))
        self.assertIn(response.status_code, (403, 404))
        self.assertEqual(self.client.post(url).status_code, 401)
        self.mail.assert_not_called()

    def test_the_roster_says_who_can_be_mailed(self):
        self._role_row(mail_error=invite_mail.REFUSED)
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/roles", **auth_headers(self.manager)
        )
        recon = next(
            r for r in response.json()["roles"] if r["kind"] == "recon"
        )
        member = recon["members"][0]
        self.assertTrue(member["can_mail"])
        self.assertEqual(member["mail_error"], invite_mail.REFUSED)

    # When EVE says no ---------------------------------------------------

    def test_a_refused_mail_says_why_and_a_later_one_clears_it(self):
        row = self._coordinator()
        self.mail.side_effect = EveMailRefused("CSPA")
        self.assertFalse(mail_campaign_invite("coordinator", row.id))
        row.refresh_from_db()
        self.assertEqual(row.mail_error, invite_mail.REFUSED)
        self.assertIsNone(row.mailed_at)
        self.mail.side_effect = None
        self.assertTrue(mail_campaign_invite("coordinator", row.id))
        row.refresh_from_db()
        self.assertIsNone(row.mail_error)

    def test_a_failing_mail_is_tried_again_then_given_up(self):
        row = self._coordinator()
        self.mail.side_effect = ChannelSendError("busy", retry_after=30)
        task = mail_campaign_invite
        with patch.object(task, "retry", side_effect=Retry) as retry:
            with self.assertRaises(Retry):
                task("coordinator", row.id)
            # EVE's own wait wins over the shorter backoff.
            self.assertEqual(retry.call_args.kwargs["countdown"], 30)
            row.refresh_from_db()
            self.assertIsNone(row.mail_error)
            task.push_request(retries=task.max_retries)
            try:
                self.assertFalse(task.run("coordinator", row.id))
            finally:
                task.pop_request()
        row.refresh_from_db()
        self.assertEqual(row.mail_error, invite_mail.FAILED)

    def test_a_mail_esi_rejects_is_not_tried_again(self):
        row = self._coordinator()
        self.mail.side_effect = ChannelSendError("400", retryable=False)
        mail_campaign_invite.apply(args=["coordinator", row.id], throw=False)
        self.mail.assert_called_once()
        row.refresh_from_db()
        self.assertEqual(row.mail_error, invite_mail.FAILED)

    def test_the_invite_is_saved_when_the_queue_is_down(self):
        with patch.object(
            coordinators, "lookup", return_value=STRANGER
        ), patch.object(
            mail_campaign_invite, "delay", side_effect=ConnectionError
        ):
            response = self._post(
                "roles/recon/members", {"character_name": "Stranger"}
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CampaignRoleMember.objects.count(), 1)

    # Where the link goes -------------------------------------------------

    def test_the_link_signs_in_then_adds_the_character_then_opens_it(self):
        sign_in = urlsplit(invite_mail.sign_in_url(self.campaign))
        self.assertEqual(sign_in.path, "/redirects/auth_init")
        add = urlsplit(parse_qs(sign_in.query)["redirect_url"][0])
        self.assertEqual(add.path, "/redirects/add_character_init")
        self.assertEqual(
            parse_qs(add.query)["redirect"], ["/campaigns/operation-anvil/"]
        )


class InviteMailTextTestCase(SimpleTestCase):
    def test_every_role_says_what_it_is_for(self):
        self.assertEqual(set(ROLE_ACCESS), set(role_service.KINDS))

    def test_names_people_typed_are_escaped(self):
        name = '<a href="https://x.example">Click</a>'
        body = render_coordinator_invited(
            {
                "campaign_name": name,
                "character_name": name,
                "inviter": name,
                "url": "https://my.minmatar.org/campaigns/anvil/",
                "scopes": ["sides", "structures", "timers"],
            }
        )["eve_mail_body"]
        self.assertNotIn('x.example">', body)
        self.assertIn("You can see its sides, structures and timers.", body)

    def test_someone_on_the_site_is_not_told_how_to_sign_in(self):
        body = render_coordinator_invited(
            {
                "campaign_name": "Anvil",
                "character_name": "Pilot",
                "url": "https://my.minmatar.org/campaigns/anvil/",
                "role": "fc",
            }
        )["eve_mail_body"]
        self.assertIn("Open the campaign", body)
        self.assertNotIn("sign in", body.lower())
