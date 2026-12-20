"""Pings the code builds on purpose still work; text a pilot wrote can't ping
a role."""

from django.test import SimpleTestCase

from fleets.notifications import get_fleet_discord_notification


class FleetPingTestCase(SimpleTestCase):
    def test_a_fleet_ping_keeps_its_everyone_here_and_role_pings(self):
        payload = get_fleet_discord_notification(
            fleet_id=1,
            fleet_type="Strategic",
            fleet_location="Amamake",
            fleet_audience="Alliance",
            fleet_commander_name="FC",
            fleet_commander_id=1,
            fleet_description="@everyone <@&99> typed by the FC",
            fleet_voice_channel=None,
            fleet_voice_channel_link=None,
            content="@everyone",
        )
        self.assertEqual("@everyone", payload["content"])
        self.assertIn("everyone", payload["allowed_mentions"]["parse"])
        self.assertIn("roles", payload["allowed_mentions"]["parse"])
        # The FC's own text is only in the embed, which never pings.
        self.assertNotIn("<@&99>", payload["content"])
