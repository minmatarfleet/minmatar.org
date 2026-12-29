"""Discord ids are larger than a JavaScript number holds exactly, so the
pilot MCP sends them as text (#4097)."""

import json

from agent_access.tests.test_site_parity import ReadCase
from tribes.models import Tribe

CHANNEL = 1234567890123456789


class LargeIdTest(ReadCase):
    def setUp(self):
        super().setUp()
        self.pilot = self.member("pilot")
        self.tribe = Tribe.objects.create(
            name="Supply", slug="supply", discord_channel_id=CHANNEL
        )

    def test_a_discord_id_arrives_as_text_with_every_digit(self):
        reply = self.call_tool(
            self.token(self.pilot), "get_tribe", {"tribe_id": self.tribe.pk}
        ).json()["result"]
        for answer in (
            reply["structuredContent"],
            json.loads(reply["content"][0]["text"]),
        ):
            self.assertEqual(
                answer["data"][0]["discord_channel_id"], str(CHANNEL)
            )

    def test_smaller_numbers_stay_numbers(self):
        reply = self.call_tool(
            self.token(self.pilot), "get_tribe", {"tribe_id": self.tribe.pk}
        ).json()["result"]
        self.assertEqual(
            reply["structuredContent"]["data"][0]["id"], self.tribe.pk
        )
