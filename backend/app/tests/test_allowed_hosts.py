"""ALLOWED_HOSTS: a list from the environment, never every host by accident."""

from django.test import SimpleTestCase, override_settings

from app.allowed_hosts import parse_allowed_hosts


class ParseAllowedHostsTests(SimpleTestCase):
    def test_comma_separated_list(self):
        self.assertEqual(
            parse_allowed_hosts(" api.minmatar.org, edge ,localhost,", False),
            ["api.minmatar.org", "edge", "localhost"],
        )

    def test_unset_without_debug_is_loopback_only(self):
        self.assertEqual(
            parse_allowed_hosts(None, False), ["localhost", "127.0.0.1"]
        )
        self.assertEqual(
            parse_allowed_hosts("", False), ["localhost", "127.0.0.1"]
        )

    def test_unset_with_debug_allows_any_host(self):
        self.assertEqual(parse_allowed_hosts(None, True), ["*"])

    def test_explicit_star_is_kept(self):
        self.assertEqual(parse_allowed_hosts("*", False), ["*"])


@override_settings(ALLOWED_HOSTS=["api.minmatar.org", "edge", "127.0.0.1"])
class ForgedHostTests(SimpleTestCase):
    def test_a_forged_host_gets_400(self):
        response = self.client.get("/", HTTP_HOST="evil.example")
        self.assertEqual(response.status_code, 400)

    def test_the_internal_voice_host_is_accepted(self):
        response = self.client.get("/", HTTP_HOST="edge:8001")
        self.assertNotEqual(response.status_code, 400)
