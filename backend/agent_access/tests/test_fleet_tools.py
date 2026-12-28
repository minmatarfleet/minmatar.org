"""The tools for whoever runs a fleet (#3850, step 4): what they save, whom
they refuse, and that they never ping."""

from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import Permission
from django.utils import timezone

from agent_access import fleet_tools
from agent_access.models import AgentChange
from agent_access.tests.test_change_tools import ChangeCase
from campaigns.models import CampaignStatus
from eveonline.models import EveCharacter, EveLocation
from fittings.models import EveDoctrine, EveFitting, EveFittingRefit
from fleets.helpers.audience_rules import set_ping_channel
from fleets.models import (
    EveFleet,
    EveFleetAudience,
    EveFleetFitting,
    EveFleetFittingRefit,
    EveFleetShipTarget,
    FleetVoiceOption,
)
from fleets.test_ship_volunteers_refits import (
    ensure_rifter_type,
    grant_fittings_scope,
    mock_esi_fittings,
)
from fleets.tests import disconnect_fleet_signals
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import PilotFeature, UserAffiliation
from tribes.models import TribeGroup, TribeGroupMembership
from voice.models import VoiceGrant

SCHEDULE = "schedule_fleet"
SHIPS = "set_fleet_ships"
COMMAND = "change_fleet_commanders"
FLEET_TOOL_NAMES = {SCHEDULE, SHIPS, COMMAND, "sort_fleet_fights"}
RIFTER_EFT = "[Rifter, Secret Name]\nDamage Control II\n"


def eve(moment):
    return f"{moment:%Y-%m-%d %H:%M}"


class FleetCase(ChangeCase):
    """`self.pilot` may create alliance fleets. The others may not."""

    def setUp(self):
        super().setUp()
        disconnect_fleet_signals()
        # The alliance exists now: give it its features, except creating
        # fleets, which each test gives to whoever it means.
        SyncCommand().handle()
        self.nobody_creates()
        clear_feature_cache()
        self.place = EveLocation.objects.create(
            location_id=60001,
            location_name="Amamake - Home",
            short_name="Home",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            fleets_active=True,
            staging_active=True,
        )
        self.ping = mock.patch(
            "fleets.endpoints.helpers.queue_channel_message"
        ).start()
        self.addCleanup(mock.patch.stopall)
        self.make_fc(self.pilot)
        self.start = (timezone.now() + timedelta(days=2)).replace(
            second=0, microsecond=0
        )

    def fleet(self, creator, **fields):
        return super().fleet(creator, **{"location": self.place, **fields})

    def nobody_creates(self):
        PilotFeature.objects.get(code="fleets.create").affiliations.clear()
        clear_feature_cache()

    def make_fc(self, user):
        user.user_permissions.add(
            Permission.objects.get(codename="add_evefleet")
        )
        clear_feature_cache()

    def group(self, **fields):
        group = self.readiness_tribe(self.member("group_chief"))
        TribeGroup.objects.filter(pk=group.pk).update(
            fleets_enabled=True, **fields
        )
        group.refresh_from_db()
        # The tribe's helper gave every feature its defaults back.
        self.nobody_creates()
        return group

    def join(self, group, user):
        TribeGroupMembership.objects.create(
            user=user,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        clear_feature_cache()


class WhoTest(FleetCase):
    def names(self, user):
        return self.tool_names(self.token(user)) & FLEET_TOOL_NAMES

    def test_a_pilot_who_runs_no_fleets_is_offered_none(self):
        self.assertEqual(self.names(self.member("line")), set())
        self.assertEqual(self.names(self.pilot), FLEET_TOOL_NAMES)

    def test_the_fc_of_one_fleet_gets_its_tools_but_cant_schedule(self):
        fc = self.member("once")
        self.fleet(fc)
        self.assertEqual(self.names(fc), FLEET_TOOL_NAMES - {SCHEDULE})


class CreateTest(FleetCase):
    def args(self, **more):
        return {
            "action": "create",
            "start": eve(self.start),
            "briefing": "Bring ships",
            "audience": "Alliance",
            **more,
        }

    def test_an_fc_schedules_a_fleet_and_nobody_is_pinged(self):
        data = self.change(
            SCHEDULE, **self.args(objective="Take it", type="strategic")
        )
        fleet = EveFleet.objects.get()
        self.assertEqual(
            (fleet.start_time, fleet.type, fleet.objective, fleet.location),
            (self.start, "strategic", "Take it", self.place),
        )
        self.assertEqual(
            (fleet.created_by, fleet.audience, fleet.description),
            (self.pilot, self.audience, "Bring ships"),
        )
        self.assertEqual(fleet.status, "pending")
        self.assertEqual(data["fleet_id"], fleet.pk)
        self.assertIn(str(fleet.pk), data["url"])
        self.ping.assert_not_called()

    def test_a_preview_schedules_nothing(self):
        self.preview(SCHEDULE, **self.args())
        self.assertFalse(EveFleet.objects.exists())

    def test_a_doctrine_a_campaign_and_the_switches(self):
        EveDoctrine.objects.create(name="Shield Ferox", type="strategic")
        campaign = self.campaign(name="Providence", slug="providence")
        self.change(
            SCHEDULE,
            **self.args(
                doctrine="Shield Ferox",
                campaign="Providence",
                hide_names="off",
                track_mining="on",
            ),
        )
        fleet = EveFleet.objects.get()
        self.assertEqual(fleet.doctrine.name, "Shield Ferox")
        self.assertEqual(fleet.campaign, campaign)
        self.assertFalse(fleet.hide_volunteers)
        self.assertTrue(fleet.track_mining)

    def test_an_undisclosed_campaign_isnt_known(self):
        self.campaign(undisclosed=True)
        _, result = self.result(
            SCHEDULE, **self.args(campaign="Operation Hidden")
        )
        self.assertTrue(result["isError"])
        self.assertFalse(EveFleet.objects.exists())
        # Not even as one of the names to pick from.
        _, other = self.result(SCHEDULE, **self.args(campaign="Nothing"))
        self.assertNotIn("Hidden", other["content"][0]["text"])

    def test_a_finished_campaign_isnt_offered(self):
        self.campaign(name="Old", status=CampaignStatus.COMPLETED)
        _, result = self.result(SCHEDULE, **self.args(campaign="Old"))
        self.assertTrue(result["isError"])

    def test_an_audience_the_site_pings_at_once_is_refused(self):
        audience = EveFleetAudience.objects.create(
            name="Loud", add_to_schedule=False
        )
        set_ping_channel(audience, 2)
        text = self.refused(
            "the site said no", SCHEDULE, **self.args(audience="Loud")
        )
        self.assertIn("pings Loud as soon as", text)
        self.assertFalse(EveFleet.objects.exists())

    def test_a_hidden_audience_isnt_offered(self):
        EveFleetAudience.objects.create(name="Secret", hidden=True)
        _, result = self.result(SCHEDULE, **self.args(audience="Secret"))
        self.assertTrue(result["isError"])
        self.assertFalse(EveFleet.objects.exists())

    def test_a_start_in_the_past_or_no_time_is_refused(self):
        past = eve(timezone.now() - timedelta(days=1))
        for start in (past, "tomorrow evening"):
            with self.subTest(start=start):
                _, result = self.result(SCHEDULE, **self.args(start=start))
                self.assertTrue(result["isError"])
        self.assertFalse(EveFleet.objects.exists())

    def test_a_group_member_hosts_for_their_group_only(self):
        group = self.group(fleet_policy=TribeGroup.POLICY_MEMBERS)
        self.pilot.user_permissions.clear()
        self.join(group, self.pilot)
        text = self.refused("the site said no", SCHEDULE, **self.args())
        self.assertIn("host_group", text)

        args = self.args(host_group="Pulse / Readiness")
        del args["audience"]
        self.change(SCHEDULE, **args)
        fleet = EveFleet.objects.get()
        self.assertEqual(fleet.host_group, group)
        self.assertFalse(fleet.open_to_alliance)
        self.assertFalse(fleet.on_schedule)

    def test_a_group_fleet_opens_to_the_alliance_and_closes_again(self):
        host = self.group(
            fleet_policy=TribeGroup.POLICY_MEMBERS, allow_open_fleets=True
        )
        self.join(host, self.pilot)
        args = self.args(host_group="Pulse / Readiness")
        del args["audience"]
        _, result = self.result(SCHEDULE, **args, on_schedule="on")
        self.assertIn("open_to_alliance", result["content"][0]["text"])
        data = self.change(
            SCHEDULE, **args, open_to_alliance="on", on_schedule="on"
        )
        fleet = EveFleet.objects.get(pk=data["fleet_id"])
        self.assertTrue(fleet.open_to_alliance and fleet.on_schedule)

        self.change(
            SCHEDULE, action="edit", fleet_id=fleet.pk, open_to_alliance="off"
        )
        fleet.refresh_from_db()
        self.assertFalse(fleet.open_to_alliance or fleet.on_schedule)
        self.ping.assert_not_called()

    def test_an_alliance_fleet_has_no_group_switches(self):
        _, result = self.result(SCHEDULE, **self.args(open_to_alliance="on"))
        self.assertIn("tribe group", result["content"][0]["text"])

    def test_a_group_the_pilot_cant_schedule_for_isnt_offered(self):
        self.group(fleet_policy=TribeGroup.POLICY_CHIEFS)
        args = self.args(host_group="Pulse / Readiness")
        del args["audience"]
        _, result = self.result(SCHEDULE, **args)
        self.assertTrue(result["isError"])
        self.assertFalse(EveFleet.objects.exists())

    def test_rights_lost_after_the_preview_stop_the_save(self):
        preview = self.preview(SCHEDULE, **self.args())
        self.pilot.user_permissions.clear()
        clear_feature_cache()
        reply = self.call_tool(
            self.key, SCHEDULE, {**self.args(), **self.confirmed(preview)}
        ).json()
        self.assertIn("error", reply)
        self.assertFalse(EveFleet.objects.exists())


class CopyTest(FleetCase):
    def args(self, fleet, **more):
        return {
            "action": "copy",
            "fleet_id": fleet.pk,
            "start": eve(self.start),
            **more,
        }

    def test_a_copy_has_the_same_plan_and_a_new_date(self):
        fleet = self.fleet(self.pilot)
        data = self.change(SCHEDULE, **self.args(fleet))
        copy = EveFleet.objects.get(pk=data["fleet_id"])
        self.assertNotEqual(copy.pk, fleet.pk)
        self.assertEqual(copy.start_time, self.start)
        self.assertEqual(copy.objective, fleet.objective)
        self.ping.assert_not_called()

    def test_copy_takes_nothing_else(self):
        fleet = self.fleet(self.pilot)
        _, result = self.result(
            SCHEDULE, **self.args(fleet, objective="Other")
        )
        self.assertIn("then edit the copy", result["content"][0]["text"])

    def test_a_pilot_who_may_not_schedule_copies_nothing(self):
        host = self.group(fleet_policy=TribeGroup.POLICY_MEMBERS)
        self.join(host, self.pilot)
        fleet = self.fleet(self.pilot)
        self.pilot.user_permissions.clear()
        clear_feature_cache()
        self.refused("the site said no", SCHEDULE, **self.args(fleet))
        self.assertEqual(EveFleet.objects.count(), 1)

    def test_a_private_fleet_isnt_there_to_copy(self):
        fleet = self.fleet(self.pilot, invite_only=True)
        _, result = self.result(SCHEDULE, **self.args(fleet))
        self.assertTrue(result["isError"])
        self.assertEqual(EveFleet.objects.count(), 1)


class EditTest(FleetCase):
    def args(self, fleet, **more):
        return {"action": "edit", "fleet_id": fleet.pk, **more}

    def test_only_what_is_asked_changes_and_undo_has_the_old(self):
        fleet = self.fleet(self.pilot)
        data = self.change(SCHEDULE, **self.args(fleet, start=eve(self.start)))
        self.assertEqual(data["now"], f"starts: {eve(self.start)} EVE")
        fresh = EveFleet.objects.get(pk=fleet.pk)
        self.assertEqual(fresh.start_time, self.start)
        self.assertEqual(
            (fresh.objective, fresh.audience, fresh.location, fresh.status),
            (fleet.objective, fleet.audience, fleet.location, "pending"),
        )
        old = AgentChange.objects.latest("pk").old
        self.assertEqual(old["start_time"], fleet.start_time.isoformat())

    def test_a_doctrine_and_a_campaign_come_off_with_none(self):
        doctrine = EveDoctrine.objects.create(name="F", type="strategic")
        campaign = self.campaign(name="Providence", slug="providence")
        fleet = self.fleet(self.pilot, doctrine=doctrine, campaign=campaign)
        self.change(
            SCHEDULE, **self.args(fleet, doctrine="none", campaign="none")
        )
        fleet.refresh_from_db()
        self.assertIsNone(fleet.doctrine)
        self.assertIsNone(fleet.campaign)

    def test_an_undisclosed_campaign_has_no_name_in_the_preview(self):
        campaign = self.campaign(undisclosed=True)
        fleet = self.fleet(self.pilot, campaign=campaign)
        _, result = self.result(SCHEDULE, **self.args(fleet, campaign="none"))
        self.assertNotIn("Operation Hidden", str(result))

    def test_another_fcs_fleet_is_refused(self):
        fleet = self.fleet(self.member("other"))
        text = self.refused(
            "the site said no", SCHEDULE, **self.args(fleet, objective="Mine")
        )
        self.assertNotIn("Bring ships", text)
        fleet.refresh_from_db()
        self.assertEqual(fleet.objective, "Take the timer")

    def test_a_strategic_fc_edits_it_and_reads_no_ones_words(self):
        boss = self.superuser("boss")
        fleet = self.fleet(self.member("other"))
        self.key = self.token(boss)
        preview = self.preview(
            SCHEDULE, **self.args(fleet, objective="Hold the gate")
        )
        self.assertNotIn("Take the timer", str(preview))

    def test_a_fleet_that_is_over_is_refused(self):
        for status in ("complete", "cancelled"):
            with self.subTest(status=status):
                fleet = self.fleet(self.pilot, status=status)
                text = self.refused(
                    "the site said no",
                    SCHEDULE,
                    **self.args(fleet, objective="x"),
                )
                self.assertIn("over", text)

    def test_a_private_fleet_isnt_there(self):
        fleet = self.fleet(self.pilot, invite_only=True)
        _, result = self.result(SCHEDULE, **self.args(fleet, objective="x"))
        self.assertTrue(result["isError"])
        self.assertNotIn("private", str(result).lower())

    def test_an_fc_who_left_the_community_is_refused(self):
        fleet = self.fleet(self.pilot)
        UserAffiliation.objects.filter(user=self.pilot).delete()
        clear_feature_cache()
        with self.assertRaises(fleet_tools.SiteRefused):
            fleet_tools.led_fleet(self.pilot, fleet.pk)

    def test_a_fleet_without_a_place_needs_one(self):
        fleet = self.fleet(self.pilot, location=None)
        _, result = self.result(SCHEDULE, **self.args(fleet, objective="x"))
        self.assertIn("location", result["content"][0]["text"])
        self.change(SCHEDULE, **self.args(fleet, location="Amamake - Home"))
        fleet.refresh_from_db()
        self.assertEqual(fleet.location, self.place)

    def test_an_edit_never_pings_either(self):
        loud = EveFleetAudience.objects.create(
            name="Loud", add_to_schedule=False
        )
        set_ping_channel(loud, 2)
        fleet = self.fleet(self.pilot)
        self.refused(
            "the site said no",
            SCHEDULE,
            **self.args(fleet, audience=loud.name),
        )


class ShipsTest(FleetCase):
    def setUp(self):
        super().setUp()
        ensure_rifter_type()
        # The fitting engine isn't installed here (test_fitting_tools).
        mock.patch("agent_access.fleet_tools._checked_fit").start()
        self.fit_ = EveFitting.objects.create(
            name="Fast Rifter",
            ship_id=587,
            description="",
            eft_format="[Rifter, Fast Rifter]\nDamage Control II\n",
        )
        self.op = self.fleet(self.pilot)

    def ships(self, action, **more):
        return {"fleet_id": self.op.pk, "action": action, **more}

    def test_a_catalog_fit_goes_on_and_off(self):
        self.change(
            SHIPS, **self.ships("add_ship", ship="Fast Rifter", role="primary")
        )
        row = EveFleetFitting.objects.get()
        self.assertEqual((row.fitting, row.role), (self.fit_, "primary"))
        text = self.refused(
            "the site said no",
            SHIPS,
            **self.ships("add_ship", ship="Fast Rifter", role="primary"),
        )
        self.assertIn("already", text)
        self.change(SHIPS, **self.ships("remove_ship", ship="Fast Rifter"))
        self.assertFalse(EveFleetFitting.objects.exists())

    def test_a_pasted_fit_goes_by_its_hull(self):
        mock_esi_fittings(self)
        grant_fittings_scope(self.pilot, 9100, "Fit Saver")
        data = self.change(
            SHIPS, **self.ships("add_ship", eft=RIFTER_EFT, role="primary")
        )
        self.assertEqual(
            data["now"], "ships added: Rifter (pasted fit) as primary"
        )

    def test_a_pasted_fit_needs_the_in_game_permission(self):
        self.refused(
            "the site said no",
            SHIPS,
            **self.ships("add_ship", eft=RIFTER_EFT, role="primary"),
        )
        self.assertFalse(EveFleetFitting.objects.exists())

    def test_how_many_are_wanted(self):
        self.change(
            SHIPS, **self.ships("add_ship", ship="Fast Rifter", role="primary")
        )
        data = self.change(
            SHIPS, **self.ships("set_wanted", ship="Rifter", count=12)
        )
        self.assertEqual(data["now"], "wanted: Rifter: 12")
        self.assertEqual(EveFleetShipTarget.objects.get().target, 12)
        data = self.change(
            SHIPS, **self.ships("set_wanted", ship="Rifter", count=0)
        )
        self.assertEqual(data["now"], "wanted: no numbers set")
        self.assertFalse(EveFleetShipTarget.objects.exists())

    def test_a_cargo_refit_goes_on_and_off(self):
        self.change(
            SHIPS, **self.ships("add_ship", ship="Fast Rifter", role="primary")
        )
        self.change(
            SHIPS,
            **self.ships(
                "add_refit",
                ship="Fast Rifter",
                name="Travel",
                cargo="Nanofiber Internal Structure II",
            ),
        )
        refit = EveFleetFittingRefit.objects.get()
        self.assertEqual(refit.name, "Travel")
        self.change(SHIPS, **self.ships("remove_refit", refit=str(refit.pk)))
        self.assertFalse(EveFleetFittingRefit.objects.exists())

    def test_a_catalog_refit_and_one_by_swaps(self):
        mock_esi_fittings(self)
        grant_fittings_scope(self.pilot, 9100, "Fit Saver")
        EveFittingRefit.objects.create(
            base_fitting=self.fit_,
            name="Armor",
            eft_format="[Rifter, Armor]\nSmall Armor Repairer II\n",
        )
        self.change(
            SHIPS, **self.ships("add_ship", ship="Fast Rifter", role="primary")
        )
        data = self.change(
            SHIPS, **self.ships("add_refit", ship="Fast Rifter", refit="Armor")
        )
        self.assertEqual(data["now"], "refits: Fast Rifter: Armor")

        swap = self.ships("add_refit", ship="Fast Rifter", name="Tank")
        _, result = self.result(SHIPS, **swap, swaps="Damage Control II")
        self.assertIn("swaps takes", result["content"][0]["text"])
        with mock.patch(
            "agent_access.fleet_tools.refit_eft_from_swaps",
            return_value=(None, "Not in that slot"),
        ):
            _, result = self.result(SHIPS, **swap, swaps="A > B")
        self.assertIn("Not in that slot", result["content"][0]["text"])
        _, result = self.result(SHIPS, **swap)
        self.assertIn("one of refit, swaps", result["content"][0]["text"])
        self.assertEqual(EveFleetFittingRefit.objects.count(), 1)

    def test_another_fcs_fleet_and_a_past_one_are_refused(self):
        args = {"ship": "Fast Rifter", "role": "primary"}
        self.op = self.fleet(self.member("other"))
        text = self.refused(
            "the site said no", SHIPS, **self.ships("add_ship", **args)
        )
        self.assertIn(fleet_tools.NOT_THE_FC, text)
        self.op = self.fleet(self.pilot, status="complete")
        self.refused(
            "the site said no", SHIPS, **self.ships("add_ship", **args)
        )
        self.op = self.fleet(self.pilot, invite_only=True)
        _, result = self.result(SHIPS, **self.ships("add_ship", **args))
        self.assertTrue(result["isError"])
        self.assertFalse(EveFleetFitting.objects.exists())


class CommandersTest(FleetCase):
    def setUp(self):
        super().setUp()
        mumble, _ = FleetVoiceOption.objects.get_or_create(
            kind=FleetVoiceOption.KIND_MUMBLE, defaults={"name": "Mumble"}
        )
        self.op = self.fleet(self.pilot, voice_option=mumble)
        self.second = self.member("second")
        EveCharacter.objects.create(
            character_id=9200, character_name="Second Pilot", user=self.second
        )
        publish = mock.patch(
            "voice.endpoints.post_fleet_co_fc.publish_character"
        )
        unpublish = mock.patch(
            "voice.endpoints.delete_fleet_co_fc.publish_character"
        )
        publish.start()
        unpublish.start()

    def command(self, action, character="Second Pilot"):
        return {
            "fleet_id": self.op.pk,
            "action": action,
            "character": character,
        }

    def test_a_co_fc_is_added_and_removed(self):
        data = self.change(COMMAND, **self.command("add"))
        self.assertEqual(data["now"], "co-FCs: Second Pilot")
        self.assertEqual(VoiceGrant.objects.get().character_id, 9200)
        data = self.change(COMMAND, **self.command("remove"))
        self.assertEqual(data["now"], "co-FCs: none")
        self.assertFalse(
            VoiceGrant.objects.filter(expires_at__isnull=True).exists()
        )

    def test_someone_who_cant_see_the_fleet_isnt_offered(self):
        EveCharacter.objects.create(
            character_id=9300, character_name="Stranger", user=self.guest()
        )
        _, result = self.result(COMMAND, **self.command("add", "Stranger"))
        self.assertTrue(result["isError"])
        self.assertFalse(VoiceGrant.objects.exists())

    def test_only_the_fc_and_only_on_mumble(self):
        self.op = self.fleet(self.pilot)
        with mock.patch.object(EveFleet, "uses_mumble", new=False):
            text = self.refused(
                "the site said no", COMMAND, **self.command("add")
            )
        self.assertIn("Mumble", text)
        self.op = self.fleet(self.member("other"))
        text = self.refused("the site said no", COMMAND, **self.command("add"))
        self.assertIn(fleet_tools.NOT_THE_FC, text)
