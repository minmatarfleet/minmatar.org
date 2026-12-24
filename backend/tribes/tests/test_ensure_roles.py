"""Every active tribe and group has a Discord role its members hold."""

from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.test import TestCase

from discord.exceptions import DiscordRoleAssignmentError
from discord.models import DiscordGuild
from tribes.helpers.ensure_roles import _give_role
from tribes.models import (
    Tribe,
    TribeExternalGuild,
    TribeGroup,
    TribeGroupMembership,
)
from tribes.tasks import ensure_tribe_discord_roles
from tribes.tests.test_signals import (  # noqa: F401  # pylint: disable=unused-import
    setUpModule,
)


class EnsureTribeRolesTests(TestCase):
    def setUp(self):
        # Migrations seed tribes and groups of their own.
        TribeGroup.objects.all().delete()
        Tribe.objects.all().delete()
        self.tribe = Tribe.objects.create(
            name="Field",
            slug="field",
            group=Group.objects.create(name="Tribe - Field"),
        )
        discord = patch("tribes.helpers.structure.DiscordClient")
        self.get_roles = discord.start().return_value.get_roles
        self.get_roles.return_value = []
        self.addCleanup(discord.stop)

    def _group(self, name="Lookouts", **fields):
        return TribeGroup.objects.create(tribe=self.tribe, name=name, **fields)

    def _member(self, tribe_group, username="pilot", status="active"):
        user = User.objects.create_user(username=username)
        TribeGroupMembership.objects.create(
            user=user, tribe_group=tribe_group, status=status
        )
        return user

    def _names(self, user):
        return set(user.groups.values_list("name", flat=True))

    def test_group_without_a_role_gets_one_and_members_hold_it(self):
        lookouts = self._group()
        member = self._member(lookouts)
        applicant = self._member(lookouts, "applicant", "pending")
        former = self._member(lookouts, "former", "inactive")

        result = ensure_tribe_discord_roles()

        lookouts.refresh_from_db()
        self.assertEqual(lookouts.group.name, "Lookouts")
        self.assertEqual(self._names(member), {"Tribe - Field", "Lookouts"})
        self.assertEqual(self._names(applicant), set())
        self.assertEqual(self._names(former), set())
        self.assertEqual(result, {"created": 1, "given": 1, "failed": 0})

    def test_tribe_without_a_role_gets_one(self):
        self.tribe.group = None
        self.tribe.save()
        member = self._member(self._group())

        ensure_tribe_discord_roles()

        self.assertEqual(self._names(member), {"Field", "Lookouts"})

    def test_member_who_missed_an_existing_role_gets_it(self):
        lookouts = self._group(group=Group.objects.create(name="Lookouts"))
        member = self._member(lookouts)
        member.groups.clear()

        ensure_tribe_discord_roles()

        self.assertEqual(self._names(member), {"Tribe - Field", "Lookouts"})

    def test_group_with_an_external_discord_gets_no_role(self):
        fishers = self._group("Fishers")
        member = self._member(fishers)
        TribeExternalGuild.objects.create(
            tribe_group=fishers,
            guild=DiscordGuild.objects.create(guild_id=77, name="Fishers"),
            member_role_id=78,
        )

        for is_active in (True, False):
            with self.subTest(is_active=is_active):
                TribeExternalGuild.objects.update(is_active=is_active)
                ensure_tribe_discord_roles()
                fishers.refresh_from_db()
                self.assertIsNone(fishers.group)
                self.assertEqual(self._names(member), {"Tribe - Field"})

    def test_group_renamed_during_the_name_check_waits_for_the_next_run(self):
        lookouts = self._group()

        def rename():
            TribeGroup.objects.filter(pk=lookouts.pk).update(name="Officers")
            return []

        self.get_roles.side_effect = rename

        self.assertEqual(ensure_tribe_discord_roles()["created"], 0)
        self.assertFalse(Group.objects.filter(name="Officers").exists())

    def test_archived_tribes_and_groups_are_left_alone(self):
        archived = self._group(is_active=False)
        old_tribe = Tribe.objects.create(
            name="Old", slug="old", is_active=False
        )
        inside = TribeGroup.objects.create(tribe=old_tribe, name="Inside")

        self.assertEqual(ensure_tribe_discord_roles()["created"], 0)

        for row in (archived, old_tribe, inside):
            row.refresh_from_db()
            self.assertIsNone(row.group)

    def test_taken_name_is_not_linked_and_others_still_get_theirs(self):
        self.get_roles.return_value = [{"id": "5", "name": "lookouts"}]
        lookouts = self._group()
        other = self._group("Signals")

        with self.assertLogs("tribes.helpers.ensure_roles", "ERROR"):
            result = ensure_tribe_discord_roles()

        lookouts.refresh_from_db()
        other.refresh_from_db()
        self.assertIsNone(lookouts.group)
        self.assertEqual(other.group.name, "Signals")
        self.assertEqual(result["created"], 1)

    def test_one_refused_pilot_does_not_stop_the_rest(self):
        lookouts = self._group()
        refused = self._member(lookouts, "refused")
        member = self._member(lookouts, "member")

        def refuse(active, user_id, group_id):
            if user_id == refused.pk:
                raise DiscordRoleAssignmentError("no DiscordUser")
            return _give_role(active, user_id, group_id)

        with patch(
            "tribes.helpers.ensure_roles._give_role", side_effect=refuse
        ):
            result = ensure_tribe_discord_roles()

        self.assertEqual(result["failed"], 1)
        self.assertIn("Lookouts", self._names(member))
        self.assertNotIn("Lookouts", self._names(refused))

    def test_second_run_changes_nothing_and_does_not_ask_discord(self):
        self._member(self._group())
        ensure_tribe_discord_roles()
        self.get_roles.reset_mock()

        self.assertEqual(
            ensure_tribe_discord_roles(),
            {"created": 0, "given": 0, "failed": 0},
        )
        self.get_roles.assert_not_called()
