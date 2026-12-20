"""FC mail: an FC mails their fleet's pilots from their own character
(docs/fleets/fc-mail.md). ESI is mocked; no mail leaves the test."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db.models import signals
from django.test import Client
from django.utils import timezone
from esi.models import Scope, Token

from app.test import TestCase
from app.testing import make_token
from eveonline.client import EsiResponse
from eveonline.models import EveCharacter
from fleets.helpers import fleet_mail
from fleets.models import (
    EveFleet,
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetInstanceMemberRole,
    EveFleetMail,
    EveFleetMailBatch,
    EveFleetRoleVolunteer,
    EveFleetShipVolunteer,
)
from fleets.tasks import send_fleet_mail_batch
from fleets.tests import make_test_fleet, setup_fleet_reference_data
from tribes.tests.publishing_fixtures import (
    add_member,
    make_tribe_group,
    make_user,
)
from tribes.models import TribeGroupChief

BASE_URL = "/api/fleets"
MAIL_SCOPE = "esi-mail.send_mail.v1"
SENDER = 7001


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


def esi_error(code, text=""):
    return EsiResponse(response_code=code, response=Exception(text))


class FleetMailTestBase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        setup_fleet_reference_data()
        self.client = Client()
        self.fleet = make_test_fleet("Mail op", self.user)
        # Everyone below holds the feature unless a test removes them.
        self.featured = {self.user.pk}
        patcher = patch(
            "fleets.helpers.fleet_mail.can_use_feature",
            side_effect=lambda user, code, **kw: (
                code == "fleets.mail"
                and (user.is_superuser or user.pk in self.featured)
            ),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sender = self.make_sender(self.user, SENDER)

    def make_sender(self, user, character_id, scope=True):
        token = Token.objects.create(user=user, character_id=character_id)
        if scope:
            token.scopes.add(Scope.objects.get_or_create(name=MAIL_SCOPE)[0])
        return EveCharacter.objects.create(
            character_id=character_id,
            character_name=f"Sender {character_id}",
            user=user,
            token=token,
        )

    def add_members(self, *ids, fleet=None):
        fleet = fleet or self.fleet
        instance, _ = EveFleetInstance.objects.get_or_create(
            id=9000 + fleet.id, eve_fleet=fleet
        )
        members = []
        for character_id in ids:
            members.append(
                EveFleetInstanceMember.objects.create(
                    eve_fleet_instance=instance,
                    character_id=character_id,
                    character_name=f"Pilot {character_id}",
                    role="squad_member",
                    role_name="Squad Member",
                    ship_type_id=587,
                    ship_name="Rifter",
                    solar_system_id=1,
                    solar_system_name="Amamake",
                    squad_id=1,
                    wing_id=1,
                )
            )
        return members

    def sign_up(self, *ids, fleet=None):
        for character_id in ids:
            EveFleetShipVolunteer.objects.create(
                eve_fleet=fleet or self.fleet,
                character_id=character_id,
                character_name=f"Pilot {character_id}",
                ship_type_id=587,
                ship_name="Rifter",
            )

    def call(self, method, path, user=None, data=None):
        headers = {}
        if user is not False:
            headers["HTTP_AUTHORIZATION"] = (
                f"Bearer {make_token(user or self.user)}"
            )
        kwargs = dict(headers)
        if data is not None:
            kwargs["data"] = data
            kwargs["content_type"] = "application/json"
        return getattr(self.client, method)(f"{BASE_URL}{path}", **kwargs)

    def payload(self, **fields):
        values = {
            "sender_character_id": SENDER,
            "subject": "Thanks for flying",
            "body": "Good fleet, o7",
            "recipients": "all",
        }
        values.update(fields)
        return values

    def post_mail(self, user=None, fleet=None, **fields):
        fleet = fleet or self.fleet
        with patch(
            "fleets.endpoints.fleet.post_fleet_mail.on_commit_enqueue"
        ) as queue:
            response = self.call(
                "post",
                f"/{fleet.id}/mails",
                user,
                self.payload(**fields),
            )
        return response, queue


class RecipientsTests(FleetMailTestBase):
    def test_all_is_everyone_seen_in_fleet_once(self):
        self.add_members(11, 12, 13)
        self.assertEqual(
            fleet_mail.recipient_ids(self.fleet, "all"), [11, 12, 13]
        )

    def test_signed_up_joins_ship_and_role_signups_without_duplicates(self):
        self.sign_up(11, 12)
        EveFleetRoleVolunteer.objects.create(
            eve_fleet=self.fleet,
            character_id=12,
            character_name="Pilot 12",
            role="cyno",
        )
        EveFleetRoleVolunteer.objects.create(
            eve_fleet=self.fleet,
            character_id=14,
            character_name="Pilot 14",
            role="scout",
        )
        self.assertEqual(
            fleet_mail.recipient_ids(self.fleet, "signed_up"), [11, 12, 14]
        )

    def test_missed_is_signed_up_but_never_in_fleet(self):
        self.sign_up(11, 12)
        self.add_members(11)
        self.assertEqual(fleet_mail.recipient_ids(self.fleet, "missed"), [12])

    def test_role_uses_filled_and_volunteered_roles(self):
        member = self.add_members(21, 22)[0]
        EveFleetInstanceMemberRole.objects.create(
            eve_fleet_instance_member=member, role="links"
        )
        EveFleetRoleVolunteer.objects.create(
            eve_fleet=self.fleet,
            character_id=23,
            character_name="Pilot 23",
            role="links",
        )
        self.assertEqual(
            fleet_mail.recipient_ids(self.fleet, "role", "links"), [21, 23]
        )
        with self.assertRaises(fleet_mail.FleetMailError):
            fleet_mail.recipient_ids(self.fleet, "role", "bogus")

    def test_other_fleets_pilots_are_not_recipients(self):
        other = make_test_fleet("Other", self.user)
        self.add_members(31, fleet=other)
        self.add_members(32)
        self.assertEqual(fleet_mail.recipient_ids(self.fleet, "all"), [32])

    def test_batches_hold_at_most_fifty_and_dedupe(self):
        ids = list(range(1, 121)) + [5, 6]
        batches = fleet_mail.split_batches(ids)
        self.assertEqual([len(b) for b in batches], [50, 50, 20])
        self.assertEqual(sum(batches, []), list(range(1, 121)))


class DetailsTests(FleetMailTestBase):
    def test_details_are_built_on_the_server(self):
        text = fleet_mail.fleet_details_text(self.fleet)
        self.assertIn("EVE", text)
        self.assertIn("AARs: https://discord.com/channels/", text)
        self.assertIn("/ships/srp/", text)

    def test_details_count_toward_the_body_limit(self):
        body = "x" * (fleet_mail.BODY_MAX_LENGTH - 5)
        with self.assertRaises(fleet_mail.FleetMailError):
            fleet_mail.compose_body(self.fleet, body, True)
        self.assertEqual(
            len(fleet_mail.compose_body(self.fleet, body, False)),
            len(body),
        )


class PostMailTests(FleetMailTestBase):
    def test_fc_creates_a_mail_split_into_spaced_batches(self):
        self.add_members(*range(100, 223))
        response, queue = self.post_mail()
        self.assertEqual(response.status_code, 201, response.content)
        mail = EveFleetMail.objects.get()
        self.assertEqual(mail.sender_character_id, SENDER)
        self.assertEqual(mail.sender_user, self.user)
        self.assertEqual(mail.recipient_count, 123)
        sizes = [len(b.recipient_ids) for b in mail.batches.all()]
        self.assertEqual(sizes, [50, 50, 23])
        countdowns = [c.kwargs["countdown"] for c in queue.call_args_list]
        self.assertEqual(countdowns, [0, 10, 20])
        body = response.json()
        self.assertEqual(body["counts"]["queued"], 3)

    def test_sender_is_left_out_of_the_recipients(self):
        self.add_members(SENDER, 5)
        self.post_mail()
        self.assertEqual(EveFleetMailBatch.objects.get().recipient_ids, [5])

    def test_details_are_appended_when_asked(self):
        self.add_members(5)
        self.post_mail(include_details=True)
        self.assertIn("SRP:", EveFleetMail.objects.get().body)

    def test_nobody_to_mail_is_refused(self):
        response, _ = self.post_mail()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(EveFleetMail.objects.exists())

    def test_superuser_may_mail_a_fleet_they_did_not_create(self):
        boss = User.objects.create(username="boss", is_superuser=True)
        self.make_sender(boss, 7002)
        self.add_members(5)
        response, _ = self.post_mail(boss, sender_character_id=7002)
        self.assertEqual(response.status_code, 201, response.content)

    def test_group_manager_may_mail_a_group_fleet(self):
        group = make_tribe_group()
        fc = make_user("group_fc")
        chief = make_user("chief")
        TribeGroupChief.objects.create(
            tribe_group=group, region="US", user=chief
        )
        add_member(group, fc)
        fleet = make_test_fleet("Group op", fc)
        fleet.host_group = group
        fleet.save(update_fields=["host_group"])
        self.featured.update({fc.pk, chief.pk})
        self.make_sender(chief, 7003)
        self.add_members(5, fleet=fleet)
        response, _ = self.post_mail(
            chief, fleet=fleet, sender_character_id=7003
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_denied_for_a_member_who_is_not_the_fc(self):
        member = User.objects.create(username="member")
        self.featured.add(member.pk)
        self.make_sender(member, 7004)
        self.add_members(5)
        response, queue = self.post_mail(member, sender_character_id=7004)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(EveFleetMail.objects.exists())
        queue.assert_not_called()

    def test_denied_for_the_fc_of_another_fleet(self):
        other_fc = User.objects.create(username="other_fc")
        self.featured.add(other_fc.pk)
        self.make_sender(other_fc, 7005)
        make_test_fleet("Theirs", other_fc)
        self.add_members(5)
        response, _ = self.post_mail(other_fc, sender_character_id=7005)
        self.assertEqual(response.status_code, 403)

    def test_denied_without_the_feature(self):
        self.featured.clear()
        self.add_members(5)
        response, _ = self.post_mail()
        self.assertEqual(response.status_code, 403)

    def test_denied_when_anonymous(self):
        response = self.call(
            "post", f"/{self.fleet.id}/mails", False, self.payload()
        )
        self.assertIn(response.status_code, (401, 403))

    def test_denied_for_a_character_the_fc_does_not_own(self):
        stranger = User.objects.create(username="stranger")
        self.make_sender(stranger, 7006)
        self.add_members(5)
        response, _ = self.post_mail(sender_character_id=7006)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(EveFleetMail.objects.exists())

    def test_sender_without_the_mail_scope_is_refused(self):
        self.make_sender(self.user, 7007, scope=False)
        self.add_members(5)
        response, _ = self.post_mail(sender_character_id=7007)
        self.assertEqual(response.status_code, 400)
        self.assertIn("scope", response.json()["detail"])

    def test_fourth_mail_is_refused(self):
        self.add_members(5)
        for _ in range(3):
            response, _ = self.post_mail()
            self.assertEqual(response.status_code, 201)
        response, queue = self.post_mail()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(EveFleetMail.objects.count(), 3)
        queue.assert_not_called()

    def test_body_and_subject_limits_are_enforced(self):
        self.add_members(5)
        response, _ = self.post_mail(body="x" * 10001)
        self.assertEqual(response.status_code, 422)
        response, _ = self.post_mail(subject="s" * 1001)
        self.assertEqual(response.status_code, 422)
        response, _ = self.post_mail(body="x" * 10000, subject="s" * 1000)
        self.assertEqual(response.status_code, 201, response.content)

    def test_details_pushing_the_body_over_the_limit_are_refused(self):
        self.add_members(5)
        response, _ = self.post_mail(body="x" * 10000, include_details=True)
        self.assertEqual(response.status_code, 400)

    def test_unknown_recipients_and_missing_role_are_refused(self):
        self.add_members(5)
        response, _ = self.post_mail(recipients="everyone")
        self.assertEqual(response.status_code, 422)
        response, _ = self.post_mail(recipients="role")
        self.assertEqual(response.status_code, 400)

    def test_unknown_fleet_is_404(self):
        response = self.call("post", "/99999/mails", None, self.payload())
        self.assertEqual(response.status_code, 404)


class OverviewTests(FleetMailTestBase):
    def test_lists_senders_counts_and_history(self):
        self.make_sender(self.user, 7008, scope=False)
        self.add_members(11, 12)
        self.sign_up(12, 13)
        self.post_mail()
        response = self.call("get", f"/{self.fleet.id}/mails")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["mails_left"], 2)
        self.assertEqual(
            {s["character_id"]: s["can_send"] for s in data["senders"]},
            {SENDER: True, 7008: False},
        )
        self.assertEqual(data["recipient_counts"]["all"], 2)
        self.assertEqual(data["recipient_counts"]["missed"], 1)
        self.assertEqual(len(data["mails"]), 1)
        self.assertNotIn("body", data["mails"][0])

    def test_denied_to_a_member_and_to_anonymous(self):
        member = User.objects.create(username="member")
        self.featured.add(member.pk)
        self.assertEqual(
            self.call("get", f"/{self.fleet.id}/mails", member).status_code,
            403,
        )
        self.assertIn(
            self.call("get", f"/{self.fleet.id}/mails", False).status_code,
            (401, 403),
        )


@patch("fleets.helpers.fleet_mail.EsiClient")
class SendBatchTests(FleetMailTestBase):
    def make_batch(self, ids=(11, 12)):
        mail = EveFleetMail.objects.create(
            eve_fleet=self.fleet,
            sender_user=self.user,
            sender_character_id=SENDER,
            subject="Hi",
            body="Body",
            recipient_count=len(ids),
        )
        return EveFleetMailBatch.objects.create(
            mail=mail, recipient_ids=list(ids)
        )

    def test_success_sends_character_recipients_with_zero_cost(self, esi):
        esi.return_value.send_evemail.return_value = EsiResponse(0, data=123)
        batch = self.make_batch()
        reason, wait, extra = fleet_mail.send_batch(batch)
        self.assertEqual((reason, wait, extra), ("ok", 0, []))
        batch.refresh_from_db()
        self.assertEqual(batch.status, "sent")
        self.assertIsNotNone(batch.sent_at)
        esi.assert_called_once_with(SENDER)
        sent = esi.return_value.send_evemail.call_args.args[0]
        self.assertEqual(sent["approved_cost"], 0)
        self.assertEqual(
            sent["recipients"],
            [
                {"recipient_id": 11, "recipient_type": "character"},
                {"recipient_id": 12, "recipient_type": "character"},
            ],
        )

    def test_a_character_that_moved_or_a_closed_account_sends_nothing(
        self, esi
    ):
        batch = self.make_batch()
        other = make_user("someone-else")
        EveCharacter.objects.filter(character_id=SENDER).update(user=other)
        reason, _, _ = fleet_mail.send_batch(batch)
        self.assertEqual(reason, "permanent")
        batch.refresh_from_db()
        self.assertEqual(batch.status, "failed")
        EveCharacter.objects.filter(character_id=SENDER).update(user=self.user)
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        batch.status = "queued"
        batch.save()
        self.assertEqual(fleet_mail.send_batch(batch)[0], "permanent")
        esi.return_value.send_evemail.assert_not_called()

    def test_rate_limit_retries_with_backoff(self, esi):
        esi.return_value.send_evemail.return_value = esi_error(429)
        batch = self.make_batch()
        reason, wait, _ = fleet_mail.send_batch(batch)
        self.assertEqual((reason, wait), ("retry", 60))
        batch.refresh_from_db()
        self.assertEqual((batch.status, batch.attempts), ("retrying", 1))

    def test_mail_spam_refusal_waits_longer(self, esi):
        esi.return_value.send_evemail.return_value = esi_error(
            906, "520 MailStopSpamming"
        )
        batch = self.make_batch()
        reason, wait, _ = fleet_mail.send_batch(batch)
        self.assertEqual((reason, wait), ("spam", 300))

    def test_fails_after_three_retries(self, esi):
        esi.return_value.send_evemail.return_value = esi_error(503)
        batch = self.make_batch()
        waits = []
        for _ in range(4):
            _, wait, _ = fleet_mail.send_batch(batch)
            waits.append(wait)
        self.assertEqual(waits, [60, 300, 900, 0])
        batch.refresh_from_db()
        self.assertEqual((batch.status, batch.attempts), ("failed", 4))
        self.assertTrue(batch.error)

    def test_a_permanent_refusal_does_not_retry(self, esi):
        esi.return_value.send_evemail.return_value = esi_error(403)
        batch = self.make_batch()
        self.assertEqual(fleet_mail.send_batch(batch)[0], "permanent")
        batch.refresh_from_db()
        self.assertEqual((batch.status, batch.attempts), ("failed", 1))

    def test_a_held_bucket_waits_without_spending_an_attempt(self, esi):
        with patch(
            "fleets.helpers.fleet_mail.pause_remaining", return_value=90
        ):
            batch = self.make_batch()
            reason, wait, _ = fleet_mail.send_batch(batch)
        self.assertEqual((reason, wait), ("retry", 90))
        esi.return_value.send_evemail.assert_not_called()
        batch.refresh_from_db()
        self.assertEqual((batch.status, batch.attempts), ("retrying", 0))

    def test_a_low_error_budget_waits_without_spending_an_attempt(self, esi):
        batch = self.make_batch()
        with patch("fleets.helpers.fleet_mail.can_spend", return_value=False):
            reason, wait, _ = fleet_mail.send_batch(batch)
        self.assertEqual(
            (reason, wait), ("retry", fleet_mail.ERROR_BUDGET_WAIT_SECONDS)
        )
        esi.return_value.send_evemail.assert_not_called()
        batch.refresh_from_db()
        self.assertEqual((batch.status, batch.attempts), ("retrying", 0))

    def test_cspa_refusal_halves_the_batch_down_to_one_pilot(self, esi):
        def send(mail):
            if 12 in [r["recipient_id"] for r in mail["recipients"]]:
                return esi_error(400, "ContactCostNotApproved")
            return EsiResponse(0, data=1)

        esi.return_value.send_evemail.side_effect = send
        batch = self.make_batch(ids=(11, 12, 13, 14))
        queue = [batch]
        while queue:
            current = queue.pop(0)
            _, _, extra = fleet_mail.send_batch(current)
            queue.extend(extra)
        statuses = {
            tuple(b.recipient_ids): (b.status, b.refused_ids)
            for b in EveFleetMailBatch.objects.all()
        }
        self.assertEqual(statuses[(12,)], ("failed", [12]))
        sent = [ids for ids, (st, _) in statuses.items() if st == "sent"]
        self.assertEqual(
            sorted(sum((list(i) for i in sent), [])), [11, 13, 14]
        )
        # The charge-refused pilot is not offered for retry.
        mail = batch.mail
        self.assertEqual(list(fleet_mail.failed_batches(mail)), [])
        self.assertEqual(fleet_mail.mail_summary(mail)["refused_ids"], [12])

    def test_task_sends_and_skips_sent_or_failed_batches(self, esi):
        esi.return_value.send_evemail.return_value = EsiResponse(0, data=1)
        batch = self.make_batch()
        self.assertEqual(send_fleet_mail_batch(batch.id), "ok")
        self.assertIsNone(send_fleet_mail_batch(batch.id))
        self.assertEqual(esi.return_value.send_evemail.call_count, 1)

    def test_a_cspa_split_requeues_after_the_batch_spacing(self, esi):
        esi.return_value.send_evemail.return_value = esi_error(
            400, "ContactCostNotApproved"
        )
        batch = self.make_batch(ids=(11, 12, 13, 14))
        with patch.object(send_fleet_mail_batch, "apply_async") as queued:
            send_fleet_mail_batch(batch.id)
        calls = queued.call_args_list
        self.assertEqual(len(calls), 2)
        # The run still holds the exclusive lock for its own batch id, so
        # even the first requeue waits a full spacing.
        self.assertEqual(
            [c.kwargs["countdown"] for c in calls],
            [
                fleet_mail.BATCH_SPACING_SECONDS,
                2 * fleet_mail.BATCH_SPACING_SECONDS,
            ],
        )
        self.assertIn(batch.id, [c.kwargs["args"][0] for c in calls])

    def test_task_retries_a_transient_failure(self, esi):
        esi.return_value.send_evemail.return_value = esi_error(502)
        batch = self.make_batch()
        with patch.object(
            send_fleet_mail_batch, "retry", side_effect=RuntimeError("retry")
        ) as retry:
            with self.assertRaises(RuntimeError):
                send_fleet_mail_batch(batch.id)
        self.assertEqual(retry.call_args.kwargs["countdown"], 60)


@patch("fleets.helpers.fleet_mail.EsiClient", MagicMock())
class RetryTests(FleetMailTestBase):
    def failed_mail(self):
        mail = EveFleetMail.objects.create(
            eve_fleet=self.fleet,
            sender_user=self.user,
            sender_character_id=SENDER,
            subject="Hi",
            body="Body",
            recipient_count=3,
        )
        EveFleetMailBatch.objects.create(
            mail=mail, recipient_ids=[1, 2], status="failed", attempts=4
        )
        EveFleetMailBatch.objects.create(
            mail=mail,
            recipient_ids=[3],
            status="failed",
            refused_ids=[3],
        )
        return mail

    def retry(self, mail, user=None, fleet=None):
        with patch(
            "fleets.endpoints.fleet.post_fleet_mail_retry.on_commit_enqueue"
        ) as queue:
            response = self.call(
                "post",
                f"/{(fleet or self.fleet).id}/mails/{mail.id}/retry",
                user,
            )
        return response, queue

    def test_retry_requeues_failed_batches_but_not_charge_refusals(self):
        mail = self.failed_mail()
        response, queue = self.retry(mail)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(queue.call_count, 1)
        statuses = sorted(mail.batches.values_list("status", flat=True))
        self.assertEqual(statuses, ["failed", "queued"])
        self.assertEqual(mail.batches.get(status="queued").attempts, 0)

    def test_retry_with_nothing_to_retry_is_refused(self):
        mail = self.failed_mail()
        mail.batches.filter(refused_ids=[]).delete()
        response, queue = self.retry(mail)
        self.assertEqual(response.status_code, 400)
        queue.assert_not_called()

    def test_retry_is_denied_to_others_and_scoped_to_its_fleet(self):
        mail = self.failed_mail()
        member = User.objects.create(username="member")
        self.featured.add(member.pk)
        response, _ = self.retry(mail, member)
        self.assertEqual(response.status_code, 403)
        other = make_test_fleet("Other", self.user)
        response, _ = self.retry(mail, fleet=other)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(mail.batches.filter(status="queued").count(), 0)

    def test_retry_needs_the_sender_to_still_hold_the_scope(self):
        mail = self.failed_mail()
        self.sender.token.scopes.clear()
        response, _ = self.retry(mail)
        self.assertEqual(response.status_code, 400)

    def test_mail_older_than_a_day_is_still_listed(self):
        mail = self.failed_mail()
        EveFleetMail.objects.filter(pk=mail.pk).update(
            created_at=timezone.now() - timedelta(days=30)
        )
        data = self.call("get", f"/{self.fleet.id}/mails").json()
        self.assertEqual(data["mails"][0]["can_retry"], True)

    def test_overview_names_the_pilots_refused_for_a_charge(self):
        self.failed_mail()
        self.add_members(3)
        data = self.call("get", f"/{self.fleet.id}/mails").json()
        self.assertEqual(
            data["mails"][0]["refused"],
            [{"character_id": 3, "character_name": "Pilot 3"}],
        )
