"""A member's permissions in a channel, in Discord's order (#3556)."""

from django.test import SimpleTestCase

from discord.permissions import (
    ADMINISTRATOR,
    VIEW_CHANNEL,
    channel_permissions,
)

GUILD = 10
ROLE_A = 11
ROLE_B = 12
USER = 99


def perms(*, base=VIEW_CHANNEL, roles=None, member_roles=(), overwrites=()):
    role_list = [{"id": str(GUILD), "permissions": str(base)}]
    for role_id, value in (roles or {}).items():
        role_list.append({"id": str(role_id), "permissions": str(value)})
    return channel_permissions(
        guild_id=GUILD,
        user_id=USER,
        roles=role_list,
        member_role_ids=list(member_roles),
        overwrites=list(overwrites),
    )


def overwrite(target, kind, allow=0, deny=0):
    return {
        "id": str(target),
        "type": kind,
        "allow": str(allow),
        "deny": str(deny),
    }


class ChannelPermissionsTest(SimpleTestCase):
    def test_everyone_sees_what_the_server_grants(self):
        self.assertTrue(perms() & VIEW_CHANNEL)
        self.assertFalse(perms(base=0) & VIEW_CHANNEL)

    def test_a_role_grants_what_everyone_lacks(self):
        got = perms(
            base=0, roles={ROLE_A: VIEW_CHANNEL}, member_roles=[ROLE_A]
        )
        self.assertTrue(got & VIEW_CHANNEL)

    def test_an_administrator_role_beats_every_deny(self):
        got = perms(
            roles={ROLE_A: ADMINISTRATOR},
            member_roles=[ROLE_A],
            overwrites=[overwrite(GUILD, 0, deny=VIEW_CHANNEL)],
        )
        self.assertTrue(got & VIEW_CHANNEL)

    def test_the_channels_everyone_deny_hides_it(self):
        got = perms(overwrites=[overwrite(GUILD, 0, deny=VIEW_CHANNEL)])
        self.assertFalse(got & VIEW_CHANNEL)

    def test_a_role_allow_beats_a_role_deny_at_the_same_level(self):
        got = perms(
            roles={ROLE_A: 0, ROLE_B: 0},
            member_roles=[ROLE_A, ROLE_B],
            overwrites=[
                overwrite(GUILD, 0, deny=VIEW_CHANNEL),
                overwrite(ROLE_A, 0, allow=VIEW_CHANNEL),
                overwrite(ROLE_B, 0, deny=VIEW_CHANNEL),
            ],
        )
        self.assertTrue(got & VIEW_CHANNEL)

    def test_a_role_overwrite_the_member_does_not_hold_is_ignored(self):
        got = perms(
            roles={ROLE_A: 0},
            overwrites=[
                overwrite(GUILD, 0, deny=VIEW_CHANNEL),
                overwrite(ROLE_A, 0, allow=VIEW_CHANNEL),
            ],
        )
        self.assertFalse(got & VIEW_CHANNEL)

    def test_a_member_overwrite_beats_a_role_deny_either_way(self):
        deny_role = [overwrite(ROLE_A, 0, deny=VIEW_CHANNEL)]
        allowed = perms(
            roles={ROLE_A: 0},
            member_roles=[ROLE_A],
            overwrites=deny_role + [overwrite(USER, 1, allow=VIEW_CHANNEL)],
        )
        self.assertTrue(allowed & VIEW_CHANNEL)
        denied = perms(
            roles={ROLE_A: VIEW_CHANNEL},
            member_roles=[ROLE_A],
            overwrites=[overwrite(USER, 1, deny=VIEW_CHANNEL)],
        )
        self.assertFalse(denied & VIEW_CHANNEL)

    def test_an_overwrite_is_read_by_its_type(self):
        """A member overwrite whose id equals a role id is not that role's."""
        got = perms(
            roles={USER: 0},
            member_roles=[USER],
            overwrites=[overwrite(USER, 1, deny=VIEW_CHANNEL)],
        )
        # Applied once, as the member's own overwrite.
        self.assertFalse(got & VIEW_CHANNEL)
