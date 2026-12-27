from django.test import SimpleTestCase

from app.links import fleet_url
from fleets.notifications import get_fleet_discord_notification


class PingEmbedTestCase(SimpleTestCase):
    def test_the_title_opens_the_fleet_and_the_bar_is_red(self):
        payload = get_fleet_discord_notification(
            fleet_id=1234,
            fleet_type="strategic",
            fleet_location="Amamake",
            fleet_audience="Alliance",
            fleet_commander_name="Commander",
            fleet_commander_id=1,
            fleet_description="",
            fleet_voice_channel="Fleet 1",
            fleet_voice_channel_link=None,
        )
        embed = payload["embeds"][0]
        self.assertEqual(fleet_url(1234, ended=True), embed["url"])
        self.assertEqual(0xB7321E, embed["color"])
