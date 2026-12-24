"""Who is in a tribe group, changed by an assistant as on the site (#3850):
the same rights, and nothing done that a person has to approve."""

from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import Group, Permission
from django.utils import timezone

from agent_access.refusals import FITTING_VALUE, ONE_TARGET, SITE
from agent_access.tests.test_change_tools import ChangeCase
from app.testing import auth_headers
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from manage_hub.models import AssistantRequest
from tribes.models import (
    TribeChiefVolunteer,
    TribeGroupChief,
    TribeGroupInvitation,
    TribeGroupMembership,
    TribeGroupRank,
)

ACTIVE = TribeGroupMembership.STATUS_ACTIVE
PENDING = TribeGroupMembership.STATUS_PENDING
INACTIVE = TribeGroupMembership.STATUS_INACTIVE


class TribeToolCase(ChangeCase):
    """`self.group` is Freighters, led by `self.chief`; `self.pilot` is an
    alliance member outside it. `as_user` picks who the assistant is for."""

    def setUp(self):
        super().setUp()
        self.group = self.group_led_by()
        self.pilot_key = self.key
        self.main_in(self.pilot, 9100, None)
        self.addCleanup(mock.patch.stopall)

    def group_led_by(self):
        self.chief = self.member("chief")
        self.main_in(self.chief, 9200, None)
        return self.freighters(chief=self.chief)

    def as_user(self, user):
        self.key = self.token(user)
        return self

    def person(self, name, character_id):
        user = self.member(name)
        self.main_in(user, character_id, None)
        return user

    def join(self, user, status=ACTIVE):
        return TribeGroupMembership.objects.create(
            user=user, tribe_group=self.group, status=status
        )

    def status(self, user):
        return (
            TribeGroupMembership.objects.filter(
                user=user, tribe_group=self.group
            )
            .values_list("status", flat=True)
            .first()
        )

    def save(self, tool, /, **args):
        """Preview and save, without comparing the words after."""
        preview = self.preview(tool, **args)
        data, result = self.result(tool, **args, **self.confirmed(preview))
        self.assertFalse(result["isError"], result)
        return data

    def file(self, tool, /, **args):
        """Ask for something a person approves; the request."""
        data = self.save(tool, **args)
        self.assertFalse(data["saved"])
        return AssistantRequest.objects.get(pk=data["request"])

    def approve(self, request, user):
        headers = auth_headers(user)
        url = f"/api/manage/requests/{request.pk}"
        page = self.client.get(url, **headers)
        if page.status_code != 200:
            return page.status_code
        done = self.client.post(
            f"{url}/approve",
            data={
                "changes": [
                    {"id": row["id"], "now": row["now"]}
                    for row in page.json()["changes"]
                ]
            },
            content_type="application/json",
            **headers,
        )
        return done.status_code


class ApplyTest(TribeToolCase):
    TOOL = "apply_to_tribe"

    def args(self, action="apply", characters="First Pilot"):
        args = {"group_id": self.group.pk, "action": action}
        return {**args, "characters": characters} if characters else args

    def test_a_pilot_applies_with_the_characters_they_name(self):
        self.change(self.TOOL, **self.args())
        self.assertEqual(self.status(self.pilot), PENDING)
        names = TribeGroupMembership.objects.get().characters.values_list(
            "character__character_name", flat=True
        )
        self.assertEqual(list(names), ["First Pilot"])

    def test_someone_elses_character_is_refused(self):
        self.refused(ONE_TARGET, self.TOOL, **self.args(characters="9200"))
        self.assertIsNone(self.status(self.pilot))

    def test_the_sites_refusal_is_the_tools(self):
        self.group.require_off_trial = True
        self.group.save()
        self.set_status(self.pilot, "trial")
        preview = self.preview(self.TOOL, **self.args())
        text = self.refused(
            SITE, self.TOOL, **self.args(), **self.confirmed(preview)
        )
        self.assertIn("trial", text.lower())
        self.assertIsNone(self.status(self.pilot))

    def invited(self):
        return TribeGroupInvitation.objects.create(
            tribe_group=self.group,
            user=self.pilot,
            invited_by=self.chief,
            expires_at=timezone.now() + timedelta(days=3),
        )

    def test_a_pilot_says_yes_or_no_to_an_invite(self):
        invite = self.invited()
        self.change(self.TOOL, **self.args("decline_invite", None))
        invite.refresh_from_db()
        self.assertEqual(invite.status, TribeGroupInvitation.STATUS_DECLINED)
        self.invited()
        self.change(self.TOOL, **self.args("accept_invite"))
        self.assertEqual(self.status(self.pilot), ACTIVE)

    def test_there_must_be_an_invite(self):
        self.refused(FITTING_VALUE, self.TOOL, **self.args("accept_invite"))

    def test_characters_are_added_and_taken_out(self):
        self.join(self.pilot)
        self.change(self.TOOL, **self.args("add_character"))
        self.change(self.TOOL, **self.args("remove_character"))
        self.assertEqual(
            0, TribeGroupMembership.objects.get().characters.count()
        )
        self.refused(ONE_TARGET, self.TOOL, **self.args("remove_character"))


class VolunteerTest(TribeToolCase):
    TOOL = "volunteer_as_chief"

    def args(self, action="volunteer", group=False, **more):
        args = {"tribe_id": self.group.tribe_id, "action": action, **more}
        return {**args, "group_id": self.group.pk} if group else args

    def setUp(self):
        super().setUp()
        self.executor = self.person("executor", 9300)
        mock.patch(
            "tribes.helpers.chiefs.executor_user", return_value=self.executor
        ).start()
        self.pilot.user_permissions.add(
            Permission.objects.get(codename="add_tribegroupmembership")
        )
        clear_feature_cache()

    def test_an_offer_waits_for_the_pilot_then_goes_out(self):
        request = self.file(self.TOOL, **self.args(note="I have the time"))
        self.assertFalse(TribeChiefVolunteer.objects.exists())
        self.assertEqual(404, self.approve(request, self.chief))
        self.assertEqual(200, self.approve(request, self.pilot))
        offer = TribeChiefVolunteer.objects.get()
        self.assertEqual(
            (self.pilot, "I have the time"), (offer.user, offer.note)
        )

    def test_only_members_offer_to_lead_a_group(self):
        self.refused(FITTING_VALUE, self.TOOL, **self.args(group=True))

    def test_a_filled_seat_is_not_offered(self):
        self.group.tribe.chief = self.chief
        self.group.tribe.save()
        self.refused(FITTING_VALUE, self.TOOL, **self.args())

    def test_a_chief_steps_down(self):
        self.as_user(self.chief)
        request = self.file(self.TOOL, **self.args("step_down", group=True))
        self.assertTrue(TribeGroupChief.objects.exists())
        self.assertEqual(200, self.approve(request, self.chief))
        self.assertFalse(TribeGroupChief.objects.exists())

    def test_only_a_chief_steps_down(self):
        self.refused(
            FITTING_VALUE, self.TOOL, **self.args("step_down", group=True)
        )


class DecideTest(TribeToolCase):
    TOOL = "decide_tribe_application"

    def setUp(self):
        super().setUp()
        self.applicant = self.person("applicant", 9400)
        self.join(self.applicant, PENDING)
        self.as_user(self.chief)

    def args(self, action="accept", **more):
        return {
            "group_id": self.group.pk,
            "pilot": "Pilot 9400",
            "action": action,
            **more,
        }

    def test_accept_makes_the_applicant_a_member(self):
        self.save(self.TOOL, **self.args(message="Welcome aboard"))
        self.assertEqual(self.status(self.applicant), ACTIVE)

    def test_the_message_is_the_one_sent(self):
        with mock.patch(
            "tribes.endpoints.memberships.post_membership_approve."
            "TribeGroupMembership.save",
            autospec=True,
        ) as save:
            save.side_effect = lambda row, **_: self.assertEqual(
                row.history_message, "Welcome aboard"
            )
            self.save(self.TOOL, **self.args(message="Welcome aboard"))
        save.assert_called()

    def test_decline_keeps_the_reason_and_the_wait(self):
        self.save(
            self.TOOL,
            **self.args(
                "decline",
                decline_reason="missing_skills",
                wait_days=14,
                message="Train Freighters first",
            ),
        )
        row = TribeGroupMembership.objects.get()
        self.assertEqual(row.status, INACTIVE)
        self.assertIsNotNone(row.reapply_after)

    def test_a_wait_the_site_doesnt_have_is_refused(self):
        self.refused(
            FITTING_VALUE, self.TOOL, **self.args("decline", wait_days=3)
        )

    def test_a_link_in_the_message_is_refused(self):
        preview = self.result(
            self.TOOL, **self.args(message="See https://evil.example/x")
        )[1]
        self.assertTrue(preview["isError"])

    def test_a_chief_decides_only_for_their_own_groups(self):
        other = self.person("other_chief", 9500)
        self.readiness_tribe(other)
        self.as_user(other)
        self.refused(FITTING_VALUE, self.TOOL, **self.args())
        self.assertEqual(self.status(self.applicant), PENDING)

    def test_a_pilot_who_didnt_apply_is_refused(self):
        self.refused(
            ONE_TARGET, self.TOOL, **{**self.args(), "pilot": "Pilot 9100"}
        )


class InviteTest(TribeToolCase):
    TOOL = "invite_to_group"

    def args(self, pilots="Pilot 9100", **more):
        return {
            "group_id": self.group.pk,
            "action": "invite",
            "pilots": pilots,
            **more,
        }

    def test_an_invite_goes_out_once_the_chief_approves(self):
        self.as_user(self.chief)
        request = self.file(self.TOOL, **self.args(note="Come haul"))
        self.assertFalse(TribeGroupInvitation.objects.exists())
        self.assertEqual(200, self.approve(request, self.chief))
        invite = TribeGroupInvitation.objects.get()
        self.assertEqual(
            (self.pilot, self.chief, "Come haul"),
            (invite.user, invite.invited_by, invite.note),
        )

    def test_a_member_cannot_be_invited(self):
        self.join(self.pilot)
        self.as_user(self.chief)
        text = self.refused(FITTING_VALUE, self.TOOL, **self.args())
        self.assertIn("already a member", text)

    def test_a_chief_who_stepped_down_cannot_approve_it(self):
        self.as_user(self.chief)
        request = self.file(self.TOOL, **self.args())
        TribeGroupChief.objects.all().delete()
        self.approve(request, self.chief)
        self.assertFalse(TribeGroupInvitation.objects.exists())


class LeaveTest(TribeToolCase):
    TOOL = "leave_or_remove_member"

    def args(self, action="leave", **more):
        return {"group_id": self.group.pk, "action": action, **more}

    def test_a_pilot_leaves_once_they_approve(self):
        self.join(self.pilot)
        request = self.file(self.TOOL, **self.args())
        self.assertEqual(self.status(self.pilot), ACTIVE)
        self.assertEqual(200, self.approve(request, self.pilot))
        self.assertEqual(self.status(self.pilot), INACTIVE)

    def test_a_member_cannot_remove_another(self):
        other = self.person("other", 9600)
        self.join(self.pilot)
        self.join(other)
        for action in ("remove", "mark_inactive"):
            self.refused(
                FITTING_VALUE,
                self.TOOL,
                **self.args(action, member="Pilot 9600"),
            )
        self.assertEqual(self.status(other), ACTIVE)

    def test_a_chief_removes_a_member_with_a_chiefs_approval(self):
        self.join(self.pilot)
        self.as_user(self.chief)
        request = self.file(
            self.TOOL, **self.args("remove", member="Pilot 9100")
        )
        self.assertEqual(404, self.approve(request, self.pilot))
        self.assertEqual(self.status(self.pilot), ACTIVE)
        self.assertEqual(200, self.approve(request, self.chief))
        self.assertEqual(self.status(self.pilot), INACTIVE)


class RankTest(TribeToolCase):
    TOOL = "change_group_rank"

    def args(self, action, rank, **more):
        return {
            "group_id": self.group.pk,
            "action": action,
            "rank": rank,
            **more,
        }

    def test_a_rank_is_created_and_given_by_the_chiefs(self):
        member = self.join(self.pilot)
        self.as_user(self.chief)
        made = self.file(self.TOOL, **self.args("create", "Navigator"))
        self.assertFalse(self.group.ranks.exists())
        self.assertEqual(200, self.approve(made, self.chief))
        self.assertIsNone(self.group.ranks.get().group_id)
        given = self.file(
            self.TOOL, **self.args("give", "Navigator", member="Pilot 9100")
        )
        self.assertEqual(200, self.approve(given, self.chief))
        member.refresh_from_db()
        self.assertEqual("Navigator", member.rank.name)

    def test_a_chief_cannot_give_a_rank_with_a_discord_role(self):
        self.join(self.pilot)
        TribeGroupRank.objects.create(
            tribe_group=self.group,
            name="Boss",
            code="boss",
            group=Group.objects.create(name="Boss role"),
        )
        self.as_user(self.chief)
        text = self.refused(
            FITTING_VALUE,
            self.TOOL,
            **self.args("give", "Boss", member="Pilot 9100"),
        )
        self.assertIn("People Team", text)


class ChiefTest(TribeToolCase):
    TOOL = "change_tribe_chief"

    def setUp(self):
        super().setUp()
        self.people = self.person("people", 9700)
        self.people.groups.add(
            Group.objects.get_or_create(name="People Team")[0]
        )
        SyncCommand().handle()
        clear_feature_cache()
        self.join(self.pilot)
        self.boss = self.superuser()
        self.as_user(self.people)

    def args(self, **more):
        return {
            "tribe_id": self.group.tribe_id,
            "group_id": self.group.pk,
            "action": "set",
            "pilot": "Pilot 9100",
            **more,
        }

    def chiefs(self):
        return set(
            TribeGroupChief.objects.values_list("user__username", flat=True)
        )

    def test_a_superuser_approves_the_new_chief(self):
        request = self.file(self.TOOL, **self.args(replaces="Pilot 9200"))
        self.assertNotEqual(200, self.approve(request, self.people))
        self.assertEqual({"chief"}, self.chiefs())
        self.assertEqual(200, self.approve(request, self.boss))
        self.assertEqual({"pilot"}, self.chiefs())

    def test_a_group_can_gain_a_chief(self):
        request = self.file(self.TOOL, **self.args())
        self.assertEqual(200, self.approve(request, self.boss))
        self.assertEqual({"chief", "pilot"}, self.chiefs())

    def test_a_group_chief_is_not_offered_it(self):
        self.as_user(self.chief)
        reply = self.call_tool(self.key, self.TOOL, self.args()).json()
        self.assertIn("error", reply)
