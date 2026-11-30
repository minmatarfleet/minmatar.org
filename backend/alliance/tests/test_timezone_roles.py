"""The bracket Discord roles panel on Alliance Health (#3003)."""

from django.contrib.auth.models import Group, User
from django.db.models import signals as django_signals
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import make_token
from discord.models import DiscordRole
from timezones.models import PilotTimezone, TimezoneRole

URL = "/api/alliance/health/timezone-roles"


def _discord_signals():
    # pylint: disable-next=import-outside-toplevel
    from discord.signals import group_post_save, user_group_changed

    return (
        (
            django_signals.m2m_changed,
            user_group_changed,
            User.groups.through,
            "user_group_changed",
        ),
        (django_signals.post_save, group_post_save, Group, "group_post_save"),
    )


def setUpModule():
    # Creating a bracket group would create its Discord role.
    for signal, receiver, sender, uid in _discord_signals():
        signal.disconnect(receiver, sender=sender, dispatch_uid=uid)


def tearDownModule():
    for signal, receiver, sender, uid in _discord_signals():
        signal.connect(receiver, sender=sender, dispatch_uid=uid)


class TimezoneRolesTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create(username="admin", is_superuser=True)
        self.client = Client()

    def _get(self, user):
        return self.client.get(
            URL, HTTP_AUTHORIZATION=f"Bearer {make_token(user)}"
        )

    def _pilot(self, name, brackets, eligible=True):
        user = User.objects.create(username=name)
        PilotTimezone.objects.create(
            user=user,
            brackets=brackets,
            eligible=eligible,
            assessed_at=timezone.now(),
            changed_at=timezone.now(),
        )
        return user

    def test_lists_every_bracket_with_holders_and_expected(self):
        group = Group.objects.create(name="EUTZ")
        TimezoneRole.objects.create(code="EUTZ", group=group)
        DiscordRole.objects.create(role_id=555, name="EUTZ", group=group)
        holder = self._pilot("holder", ["EUTZ", "EUTZ+"])
        holder.groups.add(group)
        self._pilot("waiting", ["EUTZ"])
        self._pilot("on_leave", ["EUTZ"], eligible=False)

        response = self._get(self.admin)
        self.assertEqual(response.status_code, 200)
        roles = {row["code"]: row for row in response.json()["roles"]}
        self.assertEqual(
            list(roles),
            ["USTZ", "USTZ+", "EUTZ", "EUTZ+", "AUTZ", "AUTZ+"],
        )
        self.assertEqual(roles["EUTZ"]["discord_role"], "EUTZ")
        self.assertEqual(roles["EUTZ"]["holders"], 1)
        # The pilot on leave isn't eligible, so isn't expected.
        self.assertEqual(roles["EUTZ"]["expected"], 2)
        self.assertEqual(roles["EUTZ"]["missing"], 1)
        self.assertEqual(roles["EUTZ"]["extra"], 0)
        # No group yet: no role, nobody holds it.
        self.assertIsNone(roles["EUTZ+"]["discord_role"])
        self.assertEqual(roles["EUTZ+"]["holders"], 0)
        self.assertEqual(roles["EUTZ+"]["expected"], 1)

    def test_equal_counts_with_different_pilots_are_out_of_step(self):
        group = Group.objects.create(name="USTZ")
        TimezoneRole.objects.create(code="USTZ", group=group)
        # Left the bracket but still holds the role, while another pilot
        # joined it and doesn't have it yet: 1 holder, 1 expected.
        self._pilot("left", ["EUTZ"]).groups.add(group)
        self._pilot("joined", ["USTZ"])

        row = {
            row["code"]: row for row in self._get(self.admin).json()["roles"]
        }["USTZ"]
        self.assertEqual((row["holders"], row["expected"]), (1, 1))
        self.assertEqual((row["missing"], row["extra"]), (1, 1))

    def test_no_roles_and_no_pilots_yet(self):
        response = self._get(self.admin)
        self.assertEqual(response.status_code, 200)
        roles = response.json()["roles"]
        self.assertEqual(len(roles), 6)
        for row in roles:
            self.assertIsNone(row["discord_role"])
            self.assertEqual(
                (
                    row["holders"],
                    row["expected"],
                    row["missing"],
                    row["extra"],
                ),
                (0, 0, 0, 0),
            )

    def test_refused_without_health_access(self):
        nobody = User.objects.create(username="nobody")
        self.assertEqual(self._get(nobody).status_code, 403)
