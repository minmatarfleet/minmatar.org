"""RequestDiscordClient: one attempt, no backoff, for web requests (#3001)."""

from unittest.mock import MagicMock, patch

import requests
from django.test import SimpleTestCase, override_settings

from discord.client import BASE_URL, RequestDiscordClient


def _response(status=200, payload=None, headers=None):
    response = MagicMock()
    response.status_code = status
    response.headers = headers or {}
    response.json.return_value = payload
    if status >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(str(status))
    return response


@override_settings(ALLOW_LIVE_DISCORD_IN_TESTS=True)
class RequestDiscordClientTests(SimpleTestCase):
    def test_a_rate_limit_is_one_attempt_and_an_error(self):
        with patch(
            "discord.client.requests.get",
            return_value=_response(429, headers={"Retry-After": "7"}),
        ) as get:
            with self.assertRaisesRegex(
                requests.RequestException, "retry after 7s"
            ):
                RequestDiscordClient.for_guild(5).get_roles()
        self.assertEqual(get.call_count, 1)
        self.assertEqual(
            get.call_args.kwargs["timeout"],
            RequestDiscordClient.TIMEOUT_SECONDS,
        )

    def test_a_server_error_is_one_attempt_and_an_error(self):
        with patch(
            "discord.client.requests.get", return_value=_response(503)
        ) as get:
            with self.assertRaises(requests.RequestException):
                RequestDiscordClient.for_guild(5).get_roles()
        self.assertEqual(get.call_count, 1)

    def test_it_reads_the_same_urls_as_the_backing_client(self):
        with patch(
            "discord.client.requests.get",
            return_value=_response(payload={"id": "9"}),
        ) as get:
            client = RequestDiscordClient.for_guild(5)
            client.get_current_user()
            client.get_user("9")
            client.get_roles()
        self.assertEqual(
            [call.args[0] for call in get.call_args_list],
            [
                f"{BASE_URL}/users/@me",
                f"{BASE_URL}/guilds/5/members/9",
                f"{BASE_URL}/guilds/5/roles",
            ],
        )

    def test_channels_are_the_text_ones(self):
        rows = [
            {"id": "1", "name": "general", "type": 0},
            {"id": "2", "name": "voice", "type": 2},
            {"id": "3", "name": "Category", "type": 4},
        ]
        with patch(
            "discord.client.requests.get", return_value=_response(payload=rows)
        ):
            channels = RequestDiscordClient.for_guild(5).get_guild_channels()
        self.assertEqual(
            channels, [{"id": 1, "name": "general", "type": "text"}]
        )
