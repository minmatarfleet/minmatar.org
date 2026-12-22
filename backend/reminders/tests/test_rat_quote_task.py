"""The daily Rat Bible quote posts to our own server only."""

from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from reminders.tasks import get_rat_quote

FLEET = "https://discord.example/fleet-webhook"


class RatQuoteTaskTests(SimpleTestCase):
    @override_settings(DISCORD_HOLY_RAT_WEBHOOK_MINMATAR_FLEET=FLEET)
    def test_posts_to_the_minmatar_fleet_webhook_only(self):
        with patch("reminders.tasks.requests.post") as post:
            get_rat_quote()
        self.assertEqual([c.args[0] for c in post.call_args_list], [FLEET])

    @override_settings(DISCORD_HOLY_RAT_WEBHOOK_MINMATAR_FLEET="")
    def test_posts_nothing_without_a_webhook(self):
        with patch("reminders.tasks.requests.post") as post:
            get_rat_quote()
        post.assert_not_called()
