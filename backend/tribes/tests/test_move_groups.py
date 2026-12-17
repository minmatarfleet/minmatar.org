"""Moving groups between tribes keeps every row and swaps tribe roles."""

from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.management import CommandError, call_command
from django.db.models import signals as django_signals
from django.test import TestCase

from discord.exceptions import DiscordRoleAssignmentError
from discord.models import DiscordGuild, DiscordRole
from discord.signals import (
    group_post_save,
    resolve_existing_discord_role_from_server,
    user_group_changed,
)
from tribes.helpers import move_groups
from tribes.helpers.move_groups import MoveError, MovePlan, move_tribe_groups
from tribes.models import (
    Tribe,
    TribeChiefVolunteer,
    TribeExternalGuild,
    TribeGroup,
    TribeGroupMembership,
    TribeGroupMembershipHistory,
)

ACTIVE = TribeGroupMembership.STATUS_ACTIVE
INACTIVE = TribeGroupMembership.STATUS_INACTIVE
CODES = ["capitals.dreads", "pulse.fleet-commanders"]


class MoveTribeGroupsTestCase(TestCase):
    def setUp(self):
        self._mute_discord_signals()
        roles = patch("tribes.helpers.structure.DiscordClient")
        self.discord = roles.start()
        self.addCleanup(roles.stop)
        self.discord.return_value.get_roles.return_value = []
        channels = patch("tribes.helpers.move_groups.DiscordClient")
        self.channels = channels.start()
        self.addCleanup(channels.stop)
        self.channels.return_value.guild_id = 1
        self.channels.return_value.get_guild_channels_raw.return_value = []

        self.chief = User.objects.create(username="rat.sputin")
        self.capitals_auth = Group.objects.create(name="Tribe - Capitals")
        self.pulse_auth = Group.objects.create(name="Tribe - Pulse")
        self.capitals = Tribe.objects.create(
            name="Capitals",
            slug="capitals",
            group=self.capitals_auth,
            chief=self.chief,
            discord_channel_id=777,
        )
        self.pulse = Tribe.objects.create(
            name="Pulse", slug="pulse", group=self.pulse_auth
        )
        self.dreads_auth = Group.objects.create(name="Tribe Group - Dreads")
        self.dreads = TribeGroup.objects.create(
            tribe=self.capitals,
            name="Dreads",
            code="capitals.dreads",
            group=self.dreads_auth,
        )
        self.fcs = TribeGroup.objects.create(
            tribe=self.pulse, name="Fleet Commanders", code=CODES[1]
        )
        self.tech = TribeGroup.objects.create(
            tribe=self.pulse, name="Technology", code="pulse.technology"
        )

    def _mute_discord_signals(self):
        pairs = (
            (
                django_signals.m2m_changed,
                user_group_changed,
                {
                    "sender": User.groups.through,
                    "dispatch_uid": "user_group_changed",
                },
            ),
            (
                django_signals.post_save,
                group_post_save,
                {"sender": Group, "dispatch_uid": "group_post_save"},
            ),
            (
                django_signals.pre_save,
                resolve_existing_discord_role_from_server,
                {
                    "sender": DiscordRole,
                    "dispatch_uid": "resolve_existing_discord_role_from_server",
                },
            ),
        )
        for signal, receiver, kwargs in pairs:
            if signal.disconnect(receiver, **kwargs):
                self.addCleanup(signal.connect, receiver, **kwargs)

    def _pilot(self, username, *groups, status=ACTIVE):
        user = User.objects.create(username=username)
        for group in groups:
            TribeGroupMembership.objects.create(
                user=user, tribe_group=group, status=status
            )
        return user

    def _plan(self, **overrides):
        values = {
            "to_slug": "combat",
            "codes": CODES,
            "from_slugs": ["capitals", "pulse"],
            "create_name": "Combat",
            "chief_username": "rat.sputin",
            "channel_from": "capitals",
            "archive_empty": True,
            "overwrites_from": "capitals",
        }
        values.update(overrides)
        return MovePlan(**values)

    def _roles(self, user):
        return set(user.groups.values_list("name", flat=True))

    def test_groups_move_as_rows_and_tribe_roles_swap(self):
        dread = self._pilot("dread", self.dreads)
        fc_only = self._pilot("fc", self.fcs)
        fc_and_tech = self._pilot("fc-tech", self.fcs, self.tech)
        tech_only = self._pilot("tech", self.tech)
        left_dreads = self._pilot("left", self.dreads)
        row = TribeGroupMembership.objects.get(user=left_dreads)
        row.status = INACTIVE
        row.save()
        left_dreads.groups.add(self.capitals_auth)  # stale role
        membership = TribeGroupMembership.objects.get(user=dread)
        history = TribeGroupMembershipHistory.objects.count()
        TribeExternalGuild.objects.create(
            tribe_group=self.dreads,
            guild=DiscordGuild.objects.create(guild_id=424242, name="Caps"),
            member_role_id=2,
        )

        report = move_tribe_groups(self._plan(), apply=True)

        combat = Tribe.objects.get(slug="combat")
        self.assertEqual(combat.group.name, "Tribe - Combat")
        self.assertEqual(combat.chief, self.chief)
        self.assertEqual(combat.discord_channel_id, 777)
        for code in CODES:
            self.assertEqual(TribeGroup.objects.get(code=code).tribe, combat)
        membership.refresh_from_db()
        self.assertEqual(membership.tribe_group_id, self.dreads.pk)
        self.assertEqual(TribeGroupMembershipHistory.objects.count(), history)
        self.assertTrue(
            TribeExternalGuild.objects.filter(tribe_group=self.dreads).exists()
        )

        self.assertEqual(
            self._roles(dread), {"Tribe - Combat", "Tribe Group - Dreads"}
        )
        self.assertEqual(self._roles(fc_only), {"Tribe - Combat"})
        self.assertEqual(
            self._roles(fc_and_tech), {"Tribe - Combat", "Tribe - Pulse"}
        )
        self.assertEqual(self._roles(tech_only), {"Tribe - Pulse"})
        self.assertEqual(self._roles(left_dreads), set())
        self.assertEqual(report.failures, [])

        self.capitals.refresh_from_db()
        self.assertFalse(self.capitals.is_active)
        self.assertIsNone(self.capitals.chief)
        self.assertIsNone(self.capitals.discord_channel_id)
        # The empty role stays so channel permissions can move by hand.
        self.assertTrue(Group.objects.filter(name="Tribe - Capitals").exists())
        self.pulse.refresh_from_db()
        self.assertTrue(self.pulse.is_active)

    def test_dry_run_writes_nothing_and_lists_the_changes(self):
        dread = self._pilot("dread", self.dreads)
        self._pilot("fc", self.fcs)

        report = move_tribe_groups(self._plan(), apply=False)

        self.assertFalse(Tribe.objects.filter(slug="combat").exists())
        self.assertFalse(Group.objects.filter(name="Tribe - Combat").exists())
        self.assertEqual(
            TribeGroup.objects.get(code="capitals.dreads").tribe, self.capitals
        )
        self.assertIn("Tribe - Capitals", self._roles(dread))
        self.capitals.refresh_from_db()
        self.assertTrue(self.capitals.is_active)
        self.assertEqual(report.role_adds, 2)
        # dread loses Capitals; fc loses Pulse.
        self.assertEqual(report.role_removes, 2)
        text = "\n".join(report.lines)
        self.assertIn("would create tribe Combat", text)
        self.assertIn("would archive Capitals", text)

    def test_discord_failure_is_reported_and_a_rerun_retries_it(self):
        dread = self._pilot("dread", self.dreads)
        fc = self._pilot("fc", self.fcs)

        def block(sender, instance, action, pk_set, **kwargs):
            del sender, kwargs
            if (
                action == "pre_add"
                and instance.pk == dread.pk
                and Group.objects.filter(
                    pk__in=pk_set or set(), name="Tribe - Combat"
                ).exists()
            ):
                raise DiscordRoleAssignmentError("discord down")

        django_signals.m2m_changed.connect(block, sender=User.groups.through)
        report = move_tribe_groups(self._plan(), apply=True)
        django_signals.m2m_changed.disconnect(
            block, sender=User.groups.through
        )

        self.assertEqual(len(report.failures), 1)
        self.assertIn("dread", report.failures[0])
        self.assertNotIn("Tribe - Combat", self._roles(dread))
        self.assertEqual(self._roles(fc), {"Tribe - Combat"})

        again = move_tribe_groups(self._plan(), apply=True)

        self.assertEqual(again.failures, [])
        self.assertIn("Tribe - Combat", self._roles(dread))
        self.assertNotIn("Tribe - Capitals", self._roles(dread))
        self.assertEqual(Tribe.objects.filter(slug="combat").count(), 1)

    def test_chief_offers_follow_the_group_and_tribe_offers_close(self):
        volunteer = User.objects.create(username="volunteer")
        group_offer = TribeChiefVolunteer.objects.create(
            tribe=self.pulse, tribe_group=self.fcs, user=volunteer, region="EU"
        )
        tribe_offer = TribeChiefVolunteer.objects.create(
            tribe=self.capitals, user=volunteer
        )

        move_tribe_groups(self._plan(), apply=True)

        group_offer.refresh_from_db()
        tribe_offer.refresh_from_db()
        self.assertEqual(group_offer.tribe.slug, "combat")
        self.assertEqual(
            group_offer.status, TribeChiefVolunteer.STATUS_PENDING
        )
        self.assertEqual(tribe_offer.status, TribeChiefVolunteer.STATUS_CLOSED)

    def test_refuses_before_writing(self):
        cases = [
            (self._plan(codes=["capitals.nope"]), "No group"),
            (self._plan(from_slugs=["capitals"]), "not a --from tribe"),
            (self._plan(create_name=""), "--create-name"),
        ]
        for plan, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesMessage(MoveError, message):
                    move_tribe_groups(plan, apply=True)
        self.discord.return_value.get_roles.return_value = [
            {"id": 9, "name": "Tribe - Combat"}
        ]
        with self.assertRaisesMessage(MoveError, "already exists"):
            move_tribe_groups(self._plan(), apply=True)
        self.assertFalse(Tribe.objects.filter(slug="combat").exists())
        self.assertEqual(
            TribeGroup.objects.get(code="capitals.dreads").tribe, self.capitals
        )

    def test_refuses_an_archived_target(self):
        Tribe.objects.create(name="Combat", slug="combat", is_active=False)
        with self.assertRaisesMessage(MoveError, "archived"):
            move_tribe_groups(self._plan(), apply=True)

    def test_channel_permissions_copy_before_any_role_changes(self):
        dread = self._pilot("dread", self.dreads)
        DiscordRole.objects.create(
            group=self.capitals_auth, role_id=555, name="Tribe - Capitals"
        )
        self.channels.return_value.get_guild_channels_raw.return_value = [
            {
                "id": "71",
                "name": "capitals",
                "permission_overwrites": [
                    {"id": "555", "type": 0, "allow": "1024", "deny": "0"},
                    {"id": "1", "type": 0, "allow": "0", "deny": "1024"},
                ],
            },
            {"id": "72", "name": "general", "permission_overwrites": []},
        ]
        real_new_auth_group = move_groups.new_auth_group

        def with_role(name):
            group = real_new_auth_group(name)
            DiscordRole.objects.create(group=group, role_id=777, name=name)
            return group

        with patch.object(move_groups, "new_auth_group", with_role):
            dry = move_tribe_groups(self._plan(), apply=False)
            self.assertIn(
                "would copy channel permission #capitals (71): allow=1024 "
                "deny=0",
                dry.lines,
            )
            self.channels.return_value.set_channel_role_overwrite.assert_not_called()

            move_tribe_groups(self._plan(), apply=True)

        self.channels.return_value.set_channel_role_overwrite.assert_called_once_with(
            71, 777, "1024", "0"
        )
        self.assertIn("Tribe - Combat", self._roles(dread))

    def test_a_failed_channel_copy_stops_before_anyone_moves(self):
        dread = self._pilot("dread", self.dreads)
        DiscordRole.objects.create(
            group=self.capitals_auth, role_id=555, name="Tribe - Capitals"
        )
        self.channels.return_value.get_guild_channels_raw.side_effect = (
            RuntimeError("discord down")
        )
        real_new_auth_group = move_groups.new_auth_group

        def with_role(name):
            group = real_new_auth_group(name)
            DiscordRole.objects.create(group=group, role_id=777, name=name)
            return group

        with patch.object(move_groups, "new_auth_group", with_role):
            report = move_tribe_groups(self._plan(), apply=True)

        self.assertEqual(len(report.failures), 1)
        self.assertEqual(
            TribeGroup.objects.get(code="capitals.dreads").tribe, self.capitals
        )
        self.assertEqual(
            self._roles(dread), {"Tribe - Capitals", "Tribe Group - Dreads"}
        )
        self.capitals.refresh_from_db()
        self.assertTrue(self.capitals.is_active)

    def test_moving_back_restores_tribes_and_roles(self):
        dread = self._pilot("dread", self.dreads)
        fc = self._pilot("fc", self.fcs)
        before = {u.username: self._roles(u) for u in (dread, fc)}
        move_tribe_groups(self._plan(), apply=True)

        back_caps = MovePlan(
            to_slug="capitals",
            codes=["capitals.dreads"],
            from_slugs=["combat"],
            chief_username="rat.sputin",
            channel_from="combat",
            restore_target=True,
            archive_empty=True,
        )
        back_pulse = MovePlan(
            to_slug="pulse",
            codes=[CODES[1]],
            from_slugs=["combat"],
            archive_empty=True,
        )
        move_tribe_groups(back_caps, apply=True)
        move_tribe_groups(back_pulse, apply=True)

        self.capitals.refresh_from_db()
        self.assertTrue(self.capitals.is_active)
        self.assertEqual(self.capitals.chief, self.chief)
        self.assertEqual(self.capitals.discord_channel_id, 777)
        self.assertEqual(
            TribeGroup.objects.get(code="capitals.dreads").tribe, self.capitals
        )
        self.assertEqual(
            TribeGroup.objects.get(code=CODES[1]).tribe, self.pulse
        )
        self.assertFalse(Tribe.objects.get(slug="combat").is_active)
        for user in (dread, fc):
            self.assertEqual(self._roles(user), before[user.username])

    def test_command_is_a_dry_run_without_apply(self):
        self._pilot("dread", self.dreads)
        out = StringIO()
        call_command(
            "move_tribe_groups",
            "--to=combat",
            "--create-name=Combat",
            "--from=capitals",
            "--from=pulse",
            "--codes",
            *CODES,
            stdout=out,
        )
        self.assertIn("DRY RUN", out.getvalue())
        self.assertIn("would move capitals.dreads", out.getvalue())
        self.assertIn("would add dread -> Tribe - Combat", out.getvalue())
        self.assertFalse(Tribe.objects.filter(slug="combat").exists())

        with self.assertRaises(CommandError):
            call_command(
                "move_tribe_groups",
                "--to=combat",
                "--from=capitals",
                "--codes=capitals.dreads",
                stdout=StringIO(),
            )
