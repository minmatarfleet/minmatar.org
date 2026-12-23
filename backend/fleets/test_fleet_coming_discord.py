"""I'm coming on a fleet's Discord ping (#3801): which pings have the button,
and what the pilot who presses it is told."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import SimpleTestCase
from django.utils import timezone

from campaigns.models import Campaign
from campaigns.services.discord_posts import campaign_ping_payload
from discord.models import DiscordUser
from eveonline.models import EveCharacter
from fleets.endpoints.fleet import fleet_coming_discord as replies
from fleets.helpers.private_fleet_discord import thread_start_ping_payload
from fleets.models import EveFleet, EveFleetComing, EveFleetShipVolunteer
from fleets.notifications import get_fleet_discord_notification
from fleets.test_fleet_coming import HURRICANE, SCYTHE, FleetComingFixtures
from fleets.tests import BASE_URL
from users.helpers import add_user_permission

PILOT_DISCORD = 555


def _ping(**kwargs):
    return get_fleet_discord_notification(
        fleet_id=7,
        fleet_type="training",
        fleet_location="Jita",
        fleet_audience="Alliance",
        fleet_commander_name="FC",
        fleet_commander_id=1,
        fleet_description="",
        fleet_voice_channel=None,
        fleet_voice_channel_link=None,
        **kwargs,
    )


def _buttons(payload):
    return payload["components"][0]["components"]


def _labels(payload):
    return [button["label"] for button in _buttons(payload)]


class PingButtonTests(SimpleTestCase):
    def test_start_ping_opens_with_the_button(self):
        button = _buttons(_ping())[0]
        self.assertEqual("I'm coming", button["label"])
        self.assertEqual("fleet_coming:7", button["custom_id"])
        self.assertNotIn("url", button)

    def test_pre_ping_has_the_button_enabled(self):
        payload = _ping(is_pre_ping=True, fleet_start_time=timezone.now())
        self.assertEqual("I'm coming", _labels(payload)[0])
        self.assertFalse(_buttons(payload)[0]["disabled"])

    def test_private_thread_has_no_button(self):
        ping = _ping()
        thread = thread_start_ping_payload(ping)
        self.assertNotIn("I'm coming", _labels(thread))
        self.assertIn("View Fleet Information", _labels(thread))
        # The ping it was made from keeps its button.
        self.assertIn("I'm coming", _labels(ping))

    def test_only_our_own_campaign_ping_has_the_button(self):
        def ping(relay):
            return campaign_ping_payload(
                Campaign(name="Providence", slug="providence"),
                fleet_id=7,
                fleet_type="training",
                location_name=None,
                fc=None,
                alt=None,
                description="",
                voice=(None, None),
                relay=relay,
            )

        self.assertIn("I'm coming", _labels(ping(False)))
        self.assertNotIn("I'm coming", _labels(ping(True)))


class PressTests(FleetComingFixtures):
    def setUp(self):
        super().setUp()
        DiscordUser.objects.create(
            id=PILOT_DISCORD, discord_tag="pilot", user=self.user
        )
        # The caller is the bot; the pilot is only in the payload.
        self.bot = User.objects.create(username="bot")
        bot = patch.object(
            replies,
            "is_service_account",
            side_effect=lambda user: user == self.bot,
        )
        bot.start()
        self.addCleanup(bot.stop)

    def _call(self, caller, discord_id=PILOT_DISCORD, fleet_id=None):
        with patch("authentication.AuthBearer.authenticate") as auth:

            def as_caller(request, token):
                request.user = caller
                return token

            auth.side_effect = as_caller
            return self.client.post(
                f"{BASE_URL}/{fleet_id or self.fleet.id}/discord-coming",
                data={"discord_user_id": discord_id},
                content_type="application/json",
                **self.auth,
            )

    def _reply(self, **kwargs):
        response = self._call(self.bot, **kwargs)
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def _nobody_signed_up(self):
        self.assertFalse(EveFleetShipVolunteer.objects.exists())
        self.assertFalse(EveFleetComing.objects.exists())

    def test_every_character_comes_in_the_ship_it_flew(self):
        self._flew(
            {1001: HURRICANE, 1002: SCYTHE}, days_ago=3, doctrine=self.doctrine
        )
        reply = self._reply()
        self.assertEqual(
            {(1001, self.hurricane.id), (1002, self.scythe.id)},
            set(
                EveFleetShipVolunteer.objects.filter(
                    eve_fleet=self.fleet
                ).values_list("character_id", "fitting_id")
            ),
        )
        self.assertIn("You're coming to **", reply["message"])
        self.assertIn("**Pilot One**: Hurricane [FL33T]", reply["message"])
        self.assertIn("**Pilot Two**: Scythe [FL33T]", reply["message"])
        self.assertEqual("Change your ships", reply["link_label"])
        self.assertTrue(
            reply["link_url"].endswith(f"/fleets/upcoming/{self.fleet.id}")
        )

    def test_second_press_changes_nothing(self):
        first = self._reply()
        self.assertEqual("Change your ship", first["link_label"])
        before = list(EveFleetShipVolunteer.objects.values_list("id"))
        self.assertEqual(first, self._reply())
        self.assertEqual(
            before, list(EveFleetShipVolunteer.objects.values_list("id"))
        )

    def test_only_a_fleet_to_come_has_a_countdown(self):
        fleet = EveFleet.objects.filter(id=self.fleet.id)
        fleet.update(start_time=timezone.now() + timedelta(hours=2))
        self.assertIn(":R>", self._reply()["message"])
        fleet.update(start_time=timezone.now() - timedelta(minutes=5))
        self.assertNotIn(":R>", self._reply()["message"])
        fleet.update(
            start_time=timezone.now() + timedelta(hours=2), status="active"
        )
        reply = self._reply()
        self.assertNotIn(":R>", reply["message"])
        self.assertIn("Pilot One", reply["message"])

    def test_before_the_fc_picked_ships(self):
        self.fleet.doctrine = None
        self.fleet.save()
        reply = self._reply()
        self.assertIn(replies.NO_SHIPS_YET, reply["message"])
        self.assertTrue(
            EveFleetComing.objects.filter(
                eve_fleet=self.fleet, user=self.user
            ).exists()
        )

    def test_discord_not_linked(self):
        reply = self._reply(discord_id=1)
        self.assertEqual(replies.NOT_LINKED, reply["message"])
        self.assertTrue(reply["link_url"].endswith("/account/"))
        self._nobody_signed_up()

    def test_no_character(self):
        EveCharacter.objects.filter(user=self.user).delete()
        self.assertEqual(replies.NO_CHARACTER, self._reply()["message"])
        self._nobody_signed_up()

    def test_a_pilot_who_cannot_see_the_fleet(self):
        with patch.object(replies, "_fleet_authorized", return_value=False):
            reply = self._reply()
        self.assertEqual(replies.NO_ACCESS, reply["message"])
        self._nobody_signed_up()

    def test_access_is_the_pilots_not_the_bots(self):
        outsider = User.objects.create(username="outsider")
        self._character(3003, "Outsider", user=outsider)
        DiscordUser.objects.create(id=3, discord_tag="out", user=outsider)
        add_user_permission(self.bot, "view_evefleet")
        reply = self._reply(discord_id=3)
        self.assertEqual(replies.NO_ACCESS, reply["message"])
        self._nobody_signed_up()

    def test_a_fleet_that_is_over(self):
        for status in ("complete", "cancelled"):
            self.fleet.status = status
            self.fleet.save()
            self.assertEqual(replies.OVER, self._reply()["message"])
        self._nobody_signed_up()

    def test_the_fc(self):
        self.fleet.created_by = self.user
        self.fleet.save()
        self.assertEqual(replies.YOU_ARE_THE_FC, self._reply()["message"])
        self._nobody_signed_up()

    def test_a_refused_sign_up_points_to_the_page(self):
        with patch.object(replies, "sign_up", return_value=(400, None)):
            reply = self._reply()
        self.assertEqual(replies.FAILED, reply["message"])

    def test_nobody_signs_up_someone_else(self):
        other = User.objects.create(username="other")
        self.assertEqual(403, self._call(other).status_code)
        # Nor learns whether a Discord account is linked.
        self.assertEqual(403, self._call(other, discord_id=1).status_code)
        self._nobody_signed_up()

    def test_a_deleted_fleet(self):
        response = self._call(self.bot, fleet_id=999999)
        self.assertEqual(404, response.status_code)
