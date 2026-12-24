"""A tribe group's Discord channel, set by an assistant as on the site
(#3850)."""

from unittest import mock

from django.core.cache import cache

from agent_access.models import AgentAreaSwitch, AgentChange
from agent_access.tests.test_change_tools import ChangeCase
from tribes.helpers.discord_channels import forget_channels, guild_channels
from tribes.models import Tribe, TribeGroup

TOOL = "set_group_channel"
RECON, RECRUIT, PRODUCTION, VOICE = 501, 502, 503, 504


class GroupChannelTest(ChangeCase):
    """`self.pilot` is chief of Pulse, and so of its Readiness group."""

    def setUp(self):
        super().setUp()
        self.group = self.readiness_tribe(self.pilot)
        self.tribe = self.group.tribe
        cache.clear()
        self.addCleanup(cache.clear)
        self.discord = mock.patch(
            "tribes.helpers.discord_channels.DiscordClient"
        ).start()
        self.addCleanup(mock.patch.stopall)
        self.channels = self.discord.return_value.get_guild_channels
        self.channels.return_value = [
            {"id": RECON, "name": "recon", "type": "text"},
            {"id": RECRUIT, "name": "recon-recruits", "type": "text"},
            {"id": PRODUCTION, "name": "production", "type": "text"},
            {"id": VOICE, "name": "Fleet 1", "type": "voice"},
        ]

    def args(self, channel="#recon", **more):
        return {
            "group_id": self.group.pk,
            "action": "link",
            "channel": channel,
            **more,
        }

    def linked(self):
        self.group.refresh_from_db()
        return self.group.discord_channel_id

    def test_a_chief_links_a_channel_by_name(self):
        preview = self.preview(TOOL, **self.args())
        self.assertIsNone(self.linked())
        self.assertEqual(preview["current"], "none")
        self.assertEqual(preview["after"], f"#recon ({RECON})")

        self.change(TOOL, **self.args())

        self.assertEqual(self.linked(), RECON)
        self.assertEqual(
            AgentChange.objects.latest("pk").old, {"discord_channel_id": None}
        )

    def test_a_chief_links_a_channel_by_id(self):
        self.change(TOOL, **self.args(str(PRODUCTION)))
        self.assertEqual(self.linked(), PRODUCTION)

    def test_only_the_channel_changes(self):
        self.group.welcome_note = "Fly safe"
        self.group.fleets_enabled = True
        self.group.save()
        self.change(TOOL, **self.args())
        self.group.refresh_from_db()
        self.assertEqual(self.group.welcome_note, "Fly safe")
        self.assertTrue(self.group.fleets_enabled)

    def test_unlink_goes_back_to_the_tribes_channel(self):
        self.tribe.discord_channel_id = PRODUCTION
        self.tribe.save()
        self.group.discord_channel_id = RECON
        self.group.save()
        data = self.change(TOOL, group_id=self.group.pk, action="unlink")
        self.assertIsNone(self.linked())
        self.assertEqual(
            data["now"], f"the tribe's, #production ({PRODUCTION})"
        )

    def test_names_that_dont_pick_one_text_channel(self):
        for channel in ("Fleet 1", str(VOICE), "o"):
            with self.subTest(channel=channel):
                self.refused("one clear target", TOOL, **self.args(channel))
        self.assertIsNone(self.linked())

    def test_link_needs_a_channel(self):
        self.refused("a value that fits", TOOL, **self.args(""))

    def test_another_groups_channel_is_pointed_out(self):
        TribeGroup.objects.create(
            tribe=self.tribe, name="Scouts", discord_channel_id=RECON
        )
        preview = self.preview(TOOL, **self.args())
        self.assertIn("Pulse / Scouts", str(preview))

    def test_a_group_the_pilot_doesnt_lead_stays_as_it_is(self):
        theirs = TribeGroup.objects.create(
            tribe=Tribe.objects.create(name="Supply", slug="supply"),
            name="Market",
            discord_channel_id=PRODUCTION,
        )
        text = self.refused(
            "a value that fits", TOOL, **self.args(group_id=theirs.pk)
        )
        self.assertNotIn(str(PRODUCTION), text)
        # The same words as for a group that isn't there.
        self.assertEqual(
            text,
            self.refused(
                "a value that fits", TOOL, **self.args(group_id=987654)
            ),
        )

    def test_a_chief_who_stepped_down_after_the_preview_saves_nothing(self):
        preview = self.preview(TOOL, **self.args())
        self.tribe.chief = self.member("next_chief")
        self.tribe.save()
        # Still leads another tribe, so the tool itself is still offered.
        other = Tribe.objects.create(
            name="Supply", slug="supply", chief=self.pilot
        )
        TribeGroup.objects.create(tribe=other, name="Market")
        self.refused(
            "a value that fits",
            TOOL,
            **self.args(),
            **self.confirmed(preview),
        )
        self.assertIsNone(self.linked())

    def test_a_member_is_not_offered_it(self):
        member = self.member("other")
        self.assertNotIn(TOOL, self.tool_names(self.token(member)))

    def test_with_changes_off_it_is_not_offered(self):
        AgentAreaSwitch.objects.filter(area="tribes").update(changes=False)
        self.assertNotIn(TOOL, self.tool_names(self.key))

    def test_when_discord_doesnt_answer_nothing_is_guessed(self):
        self.channels.side_effect = RuntimeError("down")
        self.refused("a value that fits", TOOL, **self.args())
        self.assertIsNone(self.linked())

    def test_a_new_channel_is_found_once_the_list_is_forgotten(self):
        guild_channels()
        self.channels.return_value = [
            {"id": 777, "name": "new-one", "type": "text"}
        ]
        self.refused("one clear target", TOOL, **self.args("new-one"))
        forget_channels()
        self.change(TOOL, **self.args("new-one"))
        self.assertEqual(self.linked(), 777)
