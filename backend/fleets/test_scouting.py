"""Scouting on the fleet page (docs/fleets/scouting.md)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.testing import make_token
from eveonline.models import EveCharacter, EveLocation, EvePlayer
from fleets.helpers import scouting
from fleets.models import (
    EveFleet,
    EveFleetInvite,
    EveFleetScoutReport,
    EveFleetScoutRequest,
)
from groups.helpers.feature_access import clear_feature_cache
from intel.affiliations import resolve
from intel.constants import INTEL_SCOUTS_CODE
from intel.models import IntelBloc, IntelEntity
from intel.services.systems import resolve_system
from notifications.models import NotificationDelivery
from structures.models import EveStructure, EveStructureTimer
from tribes.models import TribeGroup

FRAT, OURS, SEDITION, STRANGERS = 99003581, 99011978, 99009845, 99000001
AMARR, MINMATAR = 500003, 500002
FEATURES = {
    "fc": {"structures.timers.view", "structures.view"},
    "strategic": {
        "fleets.manage_any",
        "structures.timers.view",
        "structures.view",
    },
    "scout": {"intel.tasks"},
    "other_scout": {"intel.tasks"},
    "member": set(),
}


def local(*pilots):
    """A summary as ``summarize_local`` answers it: (name, alliance,
    faction standing) for each pilot."""
    names = {FRAT: "Fraternity.", OURS: "Minmatar Fleet Alliance"}
    names |= {SEDITION: "Sedition.", STRANGERS: "Strangers"}
    ids = {alliance for _, alliance, _ in pilots if alliance}
    return {
        "resolved": True,
        "alliances": [{"id": pk, "name": names[pk]} for pk in ids],
        "all_corporations": [{"id": 98000001, "name": "Lone Corp"}],
        "characters": [
            {
                "id": 90000000 + index,
                "name": name,
                "corporation_id": 98000001,
                "alliance_id": alliance,
                "standing": side,
            }
            for index, (name, alliance, side) in enumerate(pilots)
        ],
    }


class ScoutingTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        # Kept in the process for 30 seconds, so also after an earlier test
        # that wired the community feature: this fleet's FC then has no rights.
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self.users = {
            name: User.objects.create_user(name) for name in FEATURES
        }
        for index, (name, user) in enumerate(self.users.items()):
            character = EveCharacter.objects.create(
                character_id=1000 + index,
                character_name=f"Pilot {name}",
                user=user,
            )
            EvePlayer.objects.create(
                user=user, nickname=name, primary_character=character
            )

        def allowed(user, code, **kwargs):
            if code == "fleets.view":
                # A private fleet's visibility is its own rule.
                fleet = kwargs.get("fleet")
                return not (fleet and fleet.invite_only) or (
                    EveFleetInvite.objects.filter(
                        eve_fleet=fleet, user=user
                    ).exists()
                )
            return code in FEATURES.get(user.username, ())

        for module in (
            "fleets.helpers.scouting",
            "fleets.helpers.scouting_options",
            "fleets.endpoints.helpers",
        ):
            self.patch(f"{module}.can_use_feature", allowed)
        self.patch(
            "fleets.helpers.scouting_options.can_see_structure",
            lambda user, structure: structure.visibility == "alliance",
        )
        self.patch(
            "fleets.helpers.scouting_options.visible_structures",
            lambda user: EveStructure.objects.filter(visibility="alliance"),
        )
        self.patch(
            "fleets.helpers.scouting_options.esi_available", lambda: True
        )
        self.post_message = self.patch(
            "fleets.helpers.scouting.queue_channel_message"
        )
        self.group = TribeGroup.objects.get(code=INTEL_SCOUTS_CODE)
        TribeGroup.objects.filter(pk=self.group.pk).update(
            discord_channel_id=555, is_active=True
        )
        amamake = resolve_system("Amamake")
        self.fleet = EveFleet.objects.create(
            created_by=self.users["fc"],
            type="strategic",
            status="pending",
            objective="Hold the line",
            start_time=timezone.now() + timedelta(hours=2),
            location=EveLocation.objects.create(
                location_id=1,
                location_name="Amamake - Staging",
                solar_system_id=amamake[0],
                solar_system_name="Amamake",
                short_name="Amamake",
            ),
        )

    def patch(self, target, *args):
        patcher = patch(target, *args)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def call(self, who, method="get", path="", body=None):
        with self.captureOnCommitCallbacks(execute=False):
            return getattr(self.client, method)(
                f"/api/fleets/{self.fleet.pk}/scouting{path}",
                data=body if body is not None else {},
                content_type="application/json",
                headers={
                    "Authorization": f"Bearer {make_token(self.users[who])}"
                },
            )

    def ask(self, *keys, who="fc", other="", ping=False):
        return self.call(
            who, "post", "", {"keys": keys, "other": other, "ping": ping}
        )

    def asked(self, name="Siseide"):
        self.assertEqual(200, self.ask(other=name).status_code)
        return EveFleetScoutRequest.objects.get(name__iexact=name).pk

    def take(self, pk, who="scout"):
        return self.call(who, "post", f"/{pk}/claim")

    def send(self, pk, *pilots, who="scout", **body):
        """Report on a request with these pilots in Local."""
        if pilots:
            body["local"] = "\n".join(name for name, _, _ in pilots)
        with patch(
            "fleets.helpers.scouting.summarize_local",
            lambda names: local(*pilots),
        ):
            return self.call(who, "post", f"/{pk}/reports", body)

    def timer(self, system="Siseide", hours=2.75, **fields):
        return EveStructureTimer.objects.create(
            name="Hidden name",
            state="armor",
            type="fortizar",
            timer=timezone.now() + timedelta(hours=hours),
            system_name=system,
            **fields,
        )

    def structure(self, system="Kourmonen", pk=77, visibility="alliance"):
        system_id, name = resolve_system(system)
        return EveStructure.objects.create(
            id=pk,
            system_id=system_id,
            system_name=name,
            type_id=35832,
            type_name="Astrahus",
            name="Secret",
            visibility=visibility,
            is_target=True,
        )

    def entity(self, eve_id, name, sightings, bloc=True, **fields):
        row = IntelEntity.objects.create(
            kind="alliance",
            eve_id=eve_id,
            name=name,
            sightings=sightings,
            last_seen_at=timezone.now(),
            **fields,
        )
        if bloc:
            IntelBloc.objects.create(name=name, anchor=row, manual=True)
        resolve.invalidate()
        return row


class AccessTests(ScoutingTestCase):
    def test_only_the_fc_strategic_fcs_and_recon_see_the_tab(self):
        for who, status in (
            ("fc", 200),
            ("strategic", 200),
            ("scout", 200),
            ("member", 403),
        ):
            self.assertEqual(status, self.call(who).status_code, who)

    def test_each_viewer_gets_their_side(self):
        fc, scout = self.call("fc").json(), self.call("scout").json()
        self.assertEqual((True, False), (fc["can_ask"], fc["can_scout"]))
        self.assertEqual((False, True), (scout["can_ask"], scout["can_scout"]))
        self.assertEqual([], scout["locations"])

    def test_a_private_fleet_is_for_invited_scouts(self):
        EveFleet.objects.filter(pk=self.fleet.pk).update(invite_only=True)
        self.assertEqual(404, self.call("scout").status_code)
        wave = self.fleet.invite_waves.create(number=1)
        EveFleetInvite.objects.create(
            eve_fleet=self.fleet, user=self.users["scout"], wave=wave
        )
        self.assertEqual(200, self.call("scout").status_code)

    def test_scouts_cant_ask_and_fcs_cant_take(self):
        self.assertEqual(403, self.ask(other="Auga", who="scout").status_code)
        pk = self.asked()
        self.assertEqual(403, self.take(pk, "fc").status_code)
        self.assertEqual(
            403, self.call("scout", "delete", f"/{pk}").status_code
        )


class OptionTests(ScoutingTestCase):
    def test_timers_then_targets_then_the_form_up(self):
        self.timer()
        self.timer("Auga", hours=20)
        self.structure()
        self.structure("Kazna", pk=78)
        rows = self.call("fc").json()["locations"]
        self.assertEqual(
            ["Siseide", "Kourmonen", "Amamake"], [r["name"] for r in rows]
        )
        self.assertEqual("armor", rows[0]["timer_state"])
        self.assertEqual(35833, rows[0]["type_id"])
        self.assertEqual("Astrahus", rows[1]["type_name"])
        self.assertTrue(rows[2]["form_up"])

    def test_a_hidden_structure_is_never_offered_or_accepted(self):
        hidden = self.structure(visibility="private")
        timer = self.timer(structure=hidden)
        names = [r["name"] for r in self.call("fc").json()["locations"]]
        self.assertEqual(["Amamake"], names)
        for key in (f"target:{hidden.pk}", f"timer:{timer.pk}"):
            self.assertEqual(400, self.ask(key).status_code)

    def test_a_scout_who_cant_see_timers_gets_the_system_only(self):
        self.ask(f"timer:{self.timer().pk}")
        fc = self.call("fc").json()["requests"][0]
        scout = self.call("scout").json()["requests"][0]
        self.assertEqual("Fortizar", fc["type_name"])
        self.assertEqual(
            ("Siseide", "", None),
            (scout["name"], scout["type_name"], scout["timer_at"]),
        )

    def test_a_skyhook_timer_is_in_its_planets_system(self):
        self.timer("Siseide VII")
        rows = self.call("fc").json()["locations"]
        self.assertEqual("Siseide", rows[0]["name"])

    def test_groups_are_owners_first_and_never_friends(self):
        self.entity(FRAT, "Fraternity.", 500)
        self.entity(OURS, "Minmatar Fleet Alliance", 9000)
        self.entity(99000002, "Militia Friends", 800, faction_id=MINMATAR)
        self.entity(SEDITION, "Sedition.", 1, bloc=False)
        self.timer(alliance_name="Sedition.")
        rows = self.call("fc").json()["groups"]
        self.assertEqual(
            ["Sedition.", "Fraternity."], [r["name"] for r in rows]
        )

    def test_what_was_asked_is_no_longer_offered(self):
        self.ask("form_up")
        self.assertEqual([], self.call("fc").json()["locations"])


class AskTests(ScoutingTestCase):
    def names(self):
        return list(self.fleet.scout_requests.values_list("name", flat=True))

    def test_picked_and_typed_together(self):
        self.entity(FRAT, "Fraternity.", 5)
        answer = self.ask("form_up", f"alliance:{FRAT}", other="auga, siseide")
        self.assertEqual(200, answer.status_code)
        self.assertEqual(
            ["Amamake", "Fraternity.", "Auga", "Siseide"], self.names()
        )

    def test_a_name_nobody_knows_saves_nothing(self):
        with patch("fleets.helpers.scouting_options.EsiClient") as client:
            client.return_value.resolve_universe_ids.return_value.success = (
                lambda: False
            )
            answer = self.ask("form_up", other="Nowhereville")
        self.assertEqual(400, answer.status_code)
        self.assertIn("Nowhereville", answer.json()["detail"])
        self.assertEqual([], self.names())

    def test_an_alliance_only_esi_knows(self):
        with patch("fleets.helpers.scouting_options.EsiClient") as client:
            response = client.return_value.resolve_universe_ids.return_value
            response.success = lambda: True
            response.results = lambda: {
                "alliances": [{"id": 7, "name": "Slide On Contact"}]
            }
            self.ask(other="slide on contact")
        self.assertEqual(["Slide On Contact"], self.names())

    def test_esi_down_is_not_called_a_typo(self):
        with patch(
            "fleets.helpers.scouting_options.esi_available", lambda: False
        ):
            answer = self.ask(other="Slide On Contact")
            self.assertEqual(400, answer.status_code)
            self.assertIn("didn't answer", answer.json()["detail"])
            self.assertEqual(200, self.ask(other="Auga, Dal").status_code)

    def test_nothing_picked_and_the_same_twice(self):
        self.assertEqual(400, self.ask().status_code)
        self.asked()
        self.assertEqual(409, self.ask(other="Siseide").status_code)
        self.assertEqual(1, len(self.names()))

    def test_a_fleet_that_is_over_takes_no_requests(self):
        for fields in (
            {"status": "cancelled"},
            {"status": "complete"},
            {
                "status": "pending",
                "start_time": timezone.now() - timedelta(days=2),
            },
        ):
            EveFleet.objects.filter(pk=self.fleet.pk).update(**fields)
            self.assertEqual(409, self.ask(other="Auga").status_code)
            self.assertTrue(self.call("fc").json()["over"])

    def test_the_cross_takes_one_back_until_it_is_reported(self):
        pk = self.asked()
        self.take(pk)
        self.assertEqual(200, self.call("fc", "delete", f"/{pk}").status_code)
        self.assertEqual(404, self.send(pk, nobody=True).status_code)
        pk = self.asked()
        self.take(pk)
        self.send(pk, nobody=True)
        self.assertEqual(409, self.call("fc", "delete", f"/{pk}").status_code)

    def test_one_fleet_never_reaches_anothers_request(self):
        pk = self.asked()
        self.fleet = EveFleet.objects.create(
            created_by=self.users["fc"],
            type="strategic",
            status="pending",
            start_time=timezone.now(),
        )
        self.assertEqual(404, self.take(pk).status_code)
        self.assertEqual(404, self.call("fc", "delete", f"/{pk}").status_code)
        self.assertEqual(
            404, self.call("fc", "get", f"/{pk}/pilots").status_code
        )


class ReconPostTests(ScoutingTestCase):
    def test_the_post_names_systems_and_never_the_structure(self):
        self.ask(f"timer:{self.timer().pk}", other="Auga")
        (channel,), kwargs = self.post_message.call_args
        payload = kwargs["payload"]
        self.assertEqual(555, channel)
        embed = payload["embeds"][0]
        self.assertEqual("Scouting for Hold the line", embed["title"])
        self.assertIn("**Siseide**\n**Auga**", embed["description"])
        self.assertIn("Pilot fc, ", embed["description"])
        for secret in ("Fortizar", "Hidden name", "armor"):
            self.assertNotIn(secret, str(payload))
        self.assertTrue(embed["url"].endswith("/#scouting"))

    def test_only_ping_them_now_mentions_the_role(self):
        self.patch(
            "fleets.helpers.scouting.group_role_mention",
            lambda group: "<@&42>",
        )
        self.ask(other="Auga")
        self.assertEqual(
            "", self.post_message.call_args[1]["payload"]["content"]
        )
        self.ask(other="Siseide", ping=True)
        payload = self.post_message.call_args[1]["payload"]
        self.assertEqual("<@&42>", payload["content"])
        self.assertEqual(["42"], payload["allowed_mentions"]["roles"])

    def test_without_a_channel_the_fc_is_told(self):
        self.assertEqual("", self.call("fc").json()["silence"])
        TribeGroup.objects.filter(pk=self.group.pk).update(
            discord_channel_id=None
        )
        type(self.group.tribe).objects.filter(pk=self.group.tribe_id).update(
            discord_channel_id=None
        )
        self.assertEqual(
            "no_channel", self.ask(other="Auga").json()["silence"]
        )
        self.post_message.assert_not_called()

    def test_a_private_fleet_is_never_posted(self):
        EveFleet.objects.filter(pk=self.fleet.pk).update(invite_only=True)
        self.assertEqual("hidden", self.ask(other="Auga").json()["silence"])
        self.post_message.assert_not_called()


class ScoutTests(ScoutingTestCase):
    def test_one_scout_at_a_time(self):
        pk = self.asked()
        self.assertTrue(self.take(pk).json()["requests"][0]["mine"])
        self.assertEqual(409, self.take(pk, "other_scout").status_code)
        self.assertEqual(
            409,
            self.call("other_scout", "delete", f"/{pk}/claim").status_code,
        )
        row = self.call("fc").json()["requests"][0]
        self.assertEqual("Pilot scout", row["scout"]["character_name"])
        self.call("scout", "delete", f"/{pk}/claim")
        self.assertEqual(200, self.take(pk, "other_scout").status_code)

    def test_a_claim_lapses_a_day_after_the_last_report(self):
        pk = self.asked()
        self.take(pk)
        rows = EveFleetScoutRequest.objects.filter(pk=pk)
        rows.update(active_at=timezone.now() - timedelta(hours=23))
        self.send(pk, nobody=True)
        self.assertGreater(
            rows.get().active_at, timezone.now() - timedelta(minutes=5)
        )
        rows.update(active_at=timezone.now() - timedelta(hours=25))
        self.assertFalse(self.call("fc").json()["requests"][0]["taken"])
        self.assertEqual(409, self.send(pk, nobody=True).status_code)
        self.assertEqual(200, self.take(pk, "other_scout").status_code)

    def test_a_report_needs_the_claim_and_a_local(self):
        pk = self.asked()
        self.assertEqual(409, self.send(pk, nobody=True).status_code)
        self.take(pk)
        for body in ({"local": "  "}, {"local": "1\tx\ty\t2 km"}):
            answer = self.call("scout", "post", f"/{pk}/reports", body)
            self.assertEqual(400, answer.status_code)
        self.assertFalse(EveFleetScoutReport.objects.exists())

    def test_who_counts_as_hostile(self):
        self.entity(FRAT, "Fraternity.", 5)
        self.entity(OURS, "Minmatar Fleet Alliance", 5)
        self.asked("Fraternity.")
        pk = self.asked()
        self.take(pk)
        report = self.send(
            pk,
            ("Tracked One", FRAT, "neutral"),
            ("Tracked Two", FRAT, "neutral"),
            ("Militia Foe", None, "hostile"),
            ("Our Pilot", OURS, "friendly"),
            ("Passing By", STRANGERS, "neutral"),
            ("Nobody Knows", None, None),
        ).json()["requests"][1]["report"]
        self.assertEqual(
            (6, 3, 2, 1),
            tuple(
                report[key]
                for key in ("pilots", "hostile", "neutral", "friendly")
            ),
        )
        self.assertEqual(
            [("alliance", "Fraternity.", 2), ("corporation", "Lone Corp", 1)],
            [(g["kind"], g["name"], g["count"]) for g in report["groups"]],
        )

    def test_a_watched_alliance_without_a_bloc_is_hostile(self):
        self.entity(STRANGERS, "Strangers", 1, bloc=False)
        self.ask(f"alliance:{STRANGERS}")
        pk = self.asked()
        self.take(pk)
        answer = self.send(pk, ("Passing By", STRANGERS, "neutral"))
        self.assertEqual(1, answer.json()["requests"][1]["report"]["hostile"])

    def test_a_bloc_led_from_our_militia_is_not_hostile(self):
        self.entity(SEDITION, "Sedition.", 3, faction_id=MINMATAR)
        pk = self.asked()
        self.take(pk)
        row = self.send(pk, ("Not Enlisted", SEDITION, "neutral")).json()
        report = row["requests"][0]["report"]
        self.assertEqual((0, 1), (report["hostile"], report["neutral"]))

    def test_mostly_unknown_pilots_give_no_sides(self):
        pk = self.asked()
        self.take(pk)
        row = self.send(
            pk,
            ("A Foe", FRAT, "hostile"),
            ("Ann Lee", None, None),
            ("Rurik", None, None),
        ).json()["requests"][0]
        self.assertFalse(row["report"]["resolved"])
        self.assertEqual(3, row["report"]["pilots"])

    def test_a_group_the_summary_left_out_still_has_its_name(self):
        self.entity(SEDITION, "Sedition.", 3)
        summary = local(("A Foe", SEDITION, "hostile"))
        summary["alliances"] = []
        pk = self.asked()
        self.take(pk)
        with patch(
            "fleets.helpers.scouting.summarize_local", lambda names: summary
        ):
            row = self.call(
                "scout", "post", f"/{pk}/reports", {"local": "A Foe"}
            ).json()["requests"][0]
        self.assertEqual("Sedition.", row["report"]["groups"][0]["name"])

    def test_esi_down_keeps_the_head_count(self):
        pk = self.asked()
        self.take(pk)
        with patch(
            "fleets.helpers.scouting.summarize_local",
            lambda names: {"resolved": False},
        ):
            row = self.call(
                "scout", "post", f"/{pk}/reports", {"local": "Ann Lee\nRurik"}
            ).json()["requests"][0]
        self.assertEqual(2, row["report"]["pilots"])
        self.assertFalse(row["report"]["resolved"])
        self.assertEqual([], row["history"])

    def test_the_card_shows_the_last_three_counts(self):
        pk = self.asked()
        self.take(pk)
        foes = [(f"Foe {n}", None, "hostile") for n in range(4)]
        for size in (1, 2, 3, 4):
            row = self.send(pk, *foes[:size]).json()["requests"][0]
        self.assertEqual([2, 3, 4], [bar["count"] for bar in row["history"]])

    def test_everyone_in_local_can_be_listed(self):
        pk = self.asked()
        path = f"/{pk}/pilots"
        self.assertEqual(404, self.call("fc", "get", path).status_code)
        self.take(pk)
        self.send(
            pk,
            ("Ann Lee", OURS, "friendly"),
            ("Bo", STRANGERS, "neutral"),
            ("Cy", None, "hostile"),
        )
        answer = self.call("fc", "get", path).json()
        self.assertEqual("Siseide", answer["name"])
        self.assertEqual(
            ["Cy", "Bo", "Ann Lee"], [row["name"] for row in answer["pilots"]]
        )
        self.assertEqual(403, self.call("member", "get", path).status_code)


class GroupTests(ScoutingTestCase):
    def setUp(self):
        super().setUp()
        self.entity(FRAT, "Fraternity.", 5)
        self.group_pk = self.asked("Fraternity.")
        self.take(self.group_pk)
        self.frat = [(f"Frat {n}", FRAT, "neutral") for n in range(5)]

    def test_the_scout_says_where_they_are(self):
        self.assertEqual(400, self.send(self.group_pk, *self.frat).status_code)
        self.assertEqual(
            400,
            self.send(self.group_pk, *self.frat, system="Nowhere").status_code,
        )
        answer = self.send(self.group_pk, *self.frat, system="auga")
        self.assertEqual(
            [("Auga", 5)],
            [
                (row["system_name"], row["count"])
                for row in answer.json()["requests"][0]["systems"]
            ],
        )

    def test_every_report_on_the_fleet_counts_the_group(self):
        pk = self.asked()
        self.take(pk, "other_scout")
        self.send(pk, *self.frat[:2], who="other_scout")
        self.send(self.group_pk, *self.frat[:3], system="Auga")
        self.send(pk, *self.frat[:4], who="other_scout")
        row = self.call("fc").json()["requests"][0]
        self.assertEqual(
            [("Siseide", 4), ("Auga", 3)],
            [(s["system_name"], s["count"]) for s in row["systems"]],
        )
        self.assertEqual([2, 4], [bar["count"] for bar in row["history"]])

    def test_no_sign_of_them_needs_no_system(self):
        row = self.send(self.group_pk, nobody=True).json()["requests"][0]
        self.assertEqual([], row["systems"])
        self.assertEqual("", row["report"]["system_name"])

    def test_no_sign_takes_back_what_that_scout_saw(self):
        self.send(self.group_pk, *self.frat, system="Auga")
        row = self.send(self.group_pk, nobody=True).json()["requests"][0]
        self.assertEqual([], row["systems"])
        # Someone else still sees them.
        pk = self.asked()
        self.take(pk, "other_scout")
        self.send(pk, *self.frat[:2], who="other_scout")
        row = self.send(self.group_pk, nobody=True).json()["requests"][0]
        self.assertEqual(
            ["Siseide"], [s["system_name"] for s in row["systems"]]
        )


class FcMessageTests(ScoutingTestCase):
    def payload(self):
        return NotificationDelivery.objects.latest("pk").payload

    def test_each_report_sends_the_fc_a_message(self):
        self.entity(FRAT, "Fraternity.", 5)
        pk = self.asked()
        self.take(pk)
        self.send(pk, ("A Foe", FRAT, "neutral"), note="Docked up.")
        delivery = NotificationDelivery.objects.get()
        self.assertEqual(self.users["fc"], delivery.user)
        self.assertEqual("Siseide: 1 hostile", self.payload()["title"])
        self.assertEqual(
            "1 Fraternity.\n\n“Docked up.”", self.payload()["body"]
        )
        self.send(pk, nobody=True)
        self.assertEqual("Siseide: nobody there", self.payload()["title"])
        self.assertEqual(2, NotificationDelivery.objects.count())

    def test_a_watched_group_says_where(self):
        self.entity(FRAT, "Fraternity.", 5)
        pk = self.asked("Fraternity.")
        self.take(pk)
        self.send(pk, ("A Foe", FRAT, "neutral"), system="Auga")
        self.assertEqual("Fraternity.: 1 in Auga", self.payload()["title"])
        self.send(pk, nobody=True)
        self.assertEqual(
            "Fraternity.: no sign of them", self.payload()["title"]
        )

    def test_esi_down_says_the_sides_are_unknown(self):
        self.entity(FRAT, "Fraternity.", 5)
        pk = self.asked("Fraternity.")
        self.take(pk)
        with patch(
            "fleets.helpers.scouting.summarize_local",
            lambda names: {"resolved": False},
        ):
            self.call(
                "scout",
                "post",
                f"/{pk}/reports",
                {"local": "Ann Lee\nRurik", "system": "Auga"},
            )
        self.assertEqual(
            "Fraternity.: 2 in Auga's Local, sides unknown",
            self.payload()["title"],
        )

    def test_an_fc_scouting_for_themselves_gets_none(self):
        EveFleet.objects.filter(pk=self.fleet.pk).update(
            created_by=self.users["scout"]
        )
        self.fleet.refresh_from_db()
        self.assertEqual(200, self.ask(other="Auga", who="scout").status_code)
        pk = EveFleetScoutRequest.objects.get().pk
        self.take(pk)
        self.send(pk, nobody=True)
        self.assertFalse(NotificationDelivery.objects.exists())


class QueryTests(ScoutingTestCase):
    def test_the_tab_costs_the_same_for_many_requests(self):
        def queries():
            with CaptureQueriesContext(
                connection,
            ) as context:
                self.call("scout")
            return len(context)

        self.asked("Auga")
        few = queries()
        self.ask(other="Siseide, Kourmonen, Huola, Lantorn, Dal")
        for request in EveFleetScoutRequest.objects.all():
            scouting.take(self.users["scout"], self.fleet, request.pk)
            self.send(request.pk, nobody=True)
        # One more: the names of the scouts.
        self.assertLessEqual(queries(), few + 3)
