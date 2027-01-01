"""People invited to a campaign who aren't on the site get an Eve mail,
unless the inviter switched it off: what they were added to, how to sign in, and where to go.
"""

import html
from datetime import timedelta
from unittest.mock import patch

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
from campaigns.tests.helpers import auth_headers, grant, make_campaign
from eveonline.models import EveCharacter, EvePlayer
from notifications import eve_mail
from notifications.channels import EveMailRefused
from notifications.models import CharacterMail, NotificationDelivery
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

    def _mailed(self, row, **ago):
        """The row was mailed some time ago."""
        at = timezone.now() - timedelta(**ago)
        CharacterMail.objects.create(
            key=invite_mail.key(row),
            character_id=row.character_id,
            status="sent",
            queued_at=at,
            sent_at=at,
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
        self.assertEqual(CharacterMail.objects.get().status, "sent")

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

    def test_removing_and_adding_again_does_not_mail_twice(self):
        with patch.object(coordinators, "lookup", return_value=STRANGER):
            for _ in range(2):
                CampaignRoleMember.objects.all().delete()
                self._post(
                    "roles/recon/members", {"character_name": "Stranger"}
                )
        self.mail.assert_called_once()

    def test_picking_them_from_the_server_later_does_not_mail_twice(self):
        self._mailed(self._role_row(), days=1)
        suggestion = {**STRANGER, "discord_name": "Stranger"}
        with patch(
            "campaigns.services.role_suggestions.find",
            return_value=suggestion,
        ), patch.object(coordinators, "lookup", return_value=STRANGER):
            response = self._post(
                "roles/recon/members",
                {"character_name": "Stranger", "discord_user_id": "222"},
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(CampaignRoleMember.objects.get().discord_user_id, 222)
        self.mail.assert_not_called()

    def test_nobody_is_mailed_with_the_switch_off(self):
        suggestion = {**STRANGER, "discord_name": "Stranger"}
        off = {"character_name": "Stranger", "send_mail": False}
        with patch(
            "campaigns.services.role_suggestions.find",
            return_value=suggestion,
        ), patch.object(coordinators, "lookup", return_value=STRANGER):
            for path, payload in (
                ("roles/recon/members", off),
                ("roles/fc/members", {**off, "discord_user_id": "222"}),
                ("coordinators", off),
            ):
                with self.subTest(path=path):
                    response = self._post(path, payload)
                    self.assertEqual(
                        response.status_code, 200, response.content
                    )
        self.assertEqual(CampaignRoleMember.objects.count(), 2)
        self.mail.assert_not_called()
        # They can still be mailed from their row.
        row = CampaignCoordinator.objects.get()
        self.assertEqual(
            self._post(f"coordinators/{row.id}/invite").status_code, 200
        )
        self.mail.assert_called_once()

    def test_someone_on_the_site_is_never_mailed(self):
        self._signs_in()
        with patch.object(coordinators, "lookup", return_value=STRANGER):
            self._post("roles/recon/members", {"character_name": "Stranger"})
            self._post("coordinators", {"character_name": "Stranger"})
        row = CampaignRoleMember.objects.get()
        self._post(f"roles/recon/members/{row.id}/invite")
        channels = set(
            NotificationDelivery.objects.values_list("channel", flat=True)
        )
        self.assertIn("discord", channels)
        self.assertNotIn("eve_mail", channels)
        self.mail.assert_not_called()

    def test_signing_in_later_sends_no_mail(self):
        self._role_row()
        self._coordinator()
        channels = self._signs_in()
        self.assertIn("discord", channels)
        self.assertNotIn("eve_mail", channels)
        self.mail.assert_not_called()

    def test_nobody_is_mailed_once_the_campaign_is_over(self):
        row = self._coordinator()
        with patch("notifications.tasks.deliver_character_mail.delay"):
            self.assertTrue(invite_mail.queue(row))
        mail = CharacterMail.objects.get()
        self.campaign.status = CampaignStatus.COMPLETED
        self.campaign.save(update_fields=["status"])
        # Neither one already queued nor a new one.
        self.assertEqual(eve_mail.deliver(mail.pk), "not_needed")
        self.assertFalse(invite_mail.queue(CampaignCoordinator.objects.get()))
        self.mail.assert_not_called()

    def test_an_invite_taken_back_is_not_mailed(self):
        row = self._role_row()
        self.assertTrue(invite_mail.queue(row))
        row.delete()
        self.assertEqual(
            eve_mail.deliver(CharacterMail.objects.get().pk), "not_needed"
        )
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
        row = self._role_row()
        self._mailed(row, days=2)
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

    def test_the_roster_says_who_can_be_mailed_and_what_went_wrong(self):
        self.mail.side_effect = EveMailRefused("CSPA")
        row = self._role_row()
        response = self._post(f"roles/recon/members/{row.id}/invite")
        recon = next(
            r for r in response.json()["roles"] if r["kind"] == "recon"
        )
        self.assertTrue(recon["members"][0]["can_mail"])
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/roles", **auth_headers(self.manager)
        )
        recon = next(
            r for r in response.json()["roles"] if r["kind"] == "recon"
        )
        self.assertEqual(recon["members"][0]["mail_error"], eve_mail.REFUSED)

    def test_a_mail_on_its_way_is_shown_and_not_queued_twice(self):
        row = self._coordinator()
        path = f"coordinators/{row.id}/invite"
        with patch(
            "notifications.tasks.deliver_character_mail.delay"
        ) as delay:
            self.assertTrue(self._post(path).json()[0]["mail_sending"])
            self.assertEqual(self._post(path).status_code, 400)
        delay.assert_called_once()

    def test_the_link_ends_on_the_campaign(self):
        row = self._coordinator()
        invite_mail.queue(row)
        eve_mail.deliver(CharacterMail.objects.get().pk)
        self.assertIn(
            html.escape(eve_mail.sign_in_url("/campaigns/operation-anvil/")),
            self.mail.call_args.args[2],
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
