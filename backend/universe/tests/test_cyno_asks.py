"""Asking for cynos, the pilots' answers, and the undock alert."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import EveGroup, EveType

from app.testing import auth_headers
from discord.models import DiscordUser
from eveonline.constants import AMARR_FACTION_ID
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterSkill,
)
from feed.models import FeedSystemContestedSnapshot
from notifications.feedback import save_feedback
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationPreference,
)
from universe.jump.cynos import CYNOSURAL_FIELD_THEORY
from universe.models import CynoAsk, CynoAskPilot, CynoPilot, UndockWatch
from universe.tasks import tell_undock_watchers
from universe.tests.jump_sde import GOAL, HOME, MIDDLE, NAGLFAR, RHEA, SIDE
from universe.tests.test_jump_planner import ALLOW, JumpPlannerTestCase

RAPIER, BADGER = 11969, 648
MIDDLE_STATION, GOAL_STATION = 60000002, 60000003


class CynoTestCase(JumpPlannerTestCase):
    def setUp(self):
        super().setUp()
        self.allowed = {}
        for name in (
            "planned",
            "post_cyno_ask",
            "get_cyno_pilots",
            "put_cyno_pilot",
            "post_undock_watch",
        ):
            allow = patch(
                ALLOW.format(name),
                side_effect=lambda user, code: self.allowed.get(code, True),
            )
            allow.start()
            self.addCleanup(allow.stop)
        members = patch(
            "universe.jump.cynos.users_with_affiliation",
            side_effect=lambda code, ids: set(ids) - self.left,
        )
        self.left = set()
        members.start()
        self.addCleanup(members.stop)
        deliver = patch("notifications.service.deliver_notification")
        deliver.start()
        self.addCleanup(deliver.stop)
        self._ship_types()
        EveType.objects.create(
            id=BADGER,
            name="Badger",
            published=True,
            eve_group=EveGroup.objects.create(
                id=28,
                name="Hauler",
                published=True,
                eve_category_id=6,
            ),
        )
        DiscordUser.objects.create(id=1, user=self.user, discord_tag="kael")
        self.mara = self._pilot("Mara", 9100, MIDDLE_STATION)

    def _pilot(self, name, character_id, *stations, ship=RAPIER, willing=True):
        user = User.objects.create_user(name.lower())
        DiscordUser.objects.create(
            id=character_id, user=user, discord_tag=name
        )
        character = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        EveCharacterSkill.objects.create(
            character=character,
            skill_id=CYNOSURAL_FIELD_THEORY,
            skill_name="Cynosural Field Theory",
            skill_points=1,
            skill_level=1,
        )
        for station in stations:
            EveCharacterAsset.objects.create(
                type_id=ship,
                type_name="Rapier" if ship == RAPIER else "Badger",
                location_id=station,
                location_name="Somewhere",
                character=character,
            )
        if willing:
            CynoPilot.objects.create(character=character, user=user)
        return user

    def _send(self, method, path, body=None, user=None):
        with self.captureOnCommitCallbacks(execute=True):
            return getattr(self.client, method)(
                f"/api/universe/jump-planner/{path}",
                body,
                content_type="application/json",
                **auth_headers(user or self.user),
            )

    def _leaving(self, hours=2):
        return f"{timezone.now() + timedelta(hours=hours):%H:%M}"

    def _ask(self, systems=(MIDDLE, SIDE, GOAL), **details):
        details.setdefault("leaving", self.at)
        return self._send(
            "post",
            "asks",
            {
                "ship_type_id": NAGLFAR,
                "character_id": 9001,
                "to_system_id": GOAL,
                "system_ids": list(systems),
                "query": "ship=19722&to=Goal",
                **details,
            },
        )

    @property
    def at(self):
        if not hasattr(self, "_at"):
            self._at = self._leaving()
        return self._at

    def _day(self):
        """What the messages add when the move is after midnight."""
        later = timezone.now() + timedelta(hours=2)
        return " tomorrow" if later.date() > timezone.now().date() else ""

    def _planned(self, **details):
        return self._route(leaving=self.at, **details)

    def _messages(self, user, kind="cyno_ask"):
        return list(
            NotificationDelivery.objects.filter(
                user=user,
                notification_type=f"jumps.{kind}",
                channel=NotificationChannel.DISCORD,
            ).order_by("id")
        )

    def _answer(self, user, yes, message=None):
        message = message or self._messages(user)[-1]
        with self.captureOnCommitCallbacks(execute=True):
            return save_feedback(
                message.id,
                requester=User.objects.get_or_create(
                    username="bot", defaults={"is_staff": True}
                )[0],
                discord_user_id=user.discord_user.id,
                helpful=yes,
            )[1]


class CynoCountTests(CynoTestCase):
    def _count(self, **details):
        stops = self._planned(**details)["stops"]
        return {s["system_id"]: s["cyno_pilots"] for s in stops}

    def test_people_who_said_they_can_be_asked(self):
        self._pilot("Two", 9101, MIDDLE_STATION, MIDDLE_STATION, GOAL_STATION)
        self._pilot("Quiet", 9102, MIDDLE_STATION, willing=False)
        self.assertEqual(self._count(), {MIDDLE: 2, GOAL: 1})

    def test_who_is_left_out(self):
        CynoPilot.objects.create(character=self.character, user=self.user)
        self._asset(RAPIER, "Rapier", MIDDLE_STATION)
        gone = self._pilot("Gone", 9103, MIDDLE_STATION)
        self.left = {gone.id}
        muted = self._pilot("Muted", 9104, MIDDLE_STATION)
        NotificationPreference.objects.create(
            user=muted,
            notification_type="jumps.cyno_ask",
            channel=NotificationChannel.DISCORD,
            enabled=False,
        )
        unlinked = self._pilot("Unlinked", 9105, MIDDLE_STATION)
        with patch("discord.signals.remove_all_roles_from_guild_member"):
            DiscordUser.objects.filter(user=unlinked).delete()
        untrained = self._pilot("Untrained", 9106, MIDDLE_STATION)
        EveCharacterSkill.objects.filter(character__user=untrained).delete()
        sold = self._pilot("Sold", 9108, MIDDLE_STATION)
        EveCharacter.objects.filter(user=sold).update(user=untrained)
        self.assertEqual(self._count()[MIDDLE], 1)

    def test_haulers_light_for_jump_freighters_only(self):
        self._pilot("Hauler", 9107, MIDDLE_STATION, ship=BADGER)
        self.assertEqual(self._count()[MIDDLE], 1)
        self._asset(RHEA, "Rhea", 60000001)
        self.assertEqual(self._count(ship_type_id=RHEA).get(MIDDLE), 2)

    def test_queries_do_not_grow_with_pilots(self):
        def count():
            with CaptureQueriesContext(
                connection,
            ) as queries:
                self._planned()
            return len(queries)

        count()
        before = count()
        for number in range(5):
            self._pilot(f"More{number}", 9200 + number, MIDDLE_STATION)
        self.assertEqual(count(), before)


class CynoAskTests(CynoTestCase):
    def test_each_pilot_gets_one_message(self):
        response = self._ask()
        self.assertEqual(response.status_code, 200, response.content)
        (message,) = self._messages(self.mara)
        at = self._planned()["plans"][0]["timings"][0]["arrive"][11:16]
        self.assertEqual(
            message.payload["title"],
            f"Can you light a cyno in Middle at {at}{self._day()}?",
        )
        self.assertEqual(
            message.payload["body"],
            "For Kael's Naglfar, with your Rapier in Middle. "
            "Times are EVE time.",
        )
        self.assertNotIn("Goal", str(message.payload))
        self.assertEqual(
            list(message.payload["yes_no_labels"]),
            ["I'll light it", "Not this time"],
        )
        asked = self._planned()["stops"][0]["asked"]
        self.assertEqual((asked["asked"], asked["unanswered"]), (1, 1))

    def test_asking_twice_messages_nobody_again(self):
        first, second = self._ask().json(), self._ask().json()
        self.assertEqual(first, second)
        self.assertEqual(len(self._messages(self.mara)), 1)

    def test_only_the_systems_picked(self):
        goal = self._pilot("Goalie", 9110, GOAL_STATION)
        self._ask([GOAL])
        self.assertEqual(self._messages(self.mara), [])
        self.assertEqual(len(self._messages(goal)), 1)

    def test_nobody_to_ask(self):
        CynoPilot.objects.all().delete()
        self.assertEqual(self._ask().status_code, 400)
        self.assertFalse(CynoAsk.objects.exists())

    def test_who_may_ask(self):
        self.allowed = {"jumps.ask_cynos": False}
        self.assertEqual(self._ask().status_code, 403)
        self.assertFalse(self._planned()["can_ask"])
        self.assertEqual(self._planned()["stops"][0]["cyno_pilots"], 1)

    def test_a_time_that_just_passed_is_refused(self):
        with patch(
            "universe.endpoints.jump_planner.planned.departure",
            return_value=timezone.now() - timedelta(minutes=6),
        ):
            self.assertEqual(self._ask().status_code, 400)

    def test_six_asks_an_hour(self):
        for hours in range(6):
            made = self._ask(leaving=self._leaving(hours + 1))
            self.assertEqual(made.status_code, 200)
        self.assertEqual(self._ask(leaving=self._leaving(9)).status_code, 400)
        self.assertEqual(len(self._messages(self.mara)), 6)

    def test_at_most_fifteen_a_stop(self):
        for number in range(16):
            self._pilot(f"More{number}", 9200 + number, MIDDLE_STATION)
        self._ask()
        self.assertEqual(CynoAskPilot.objects.count(), 15)

    def test_a_long_route_asks_fewer_a_stop(self):
        for number in range(5):
            self._pilot(f"More{number}", 9200 + number, MIDDLE_STATION)
        with patch("universe.jump.asks.MESSAGES_AN_ASK", 2):
            self._ask()
        self.assertEqual(CynoAskPilot.objects.count(), 2)

    def test_the_ask_is_saved_with_its_messages(self):
        with (
            patch("universe.jump.asks.notify_users", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            self._ask()
        self.assertFalse(CynoAsk.objects.exists())

    def test_another_move_replaces_the_ask(self):
        self._ask()
        self._answer(self.mara, True)
        later = self._leaving(5)
        planned = self._route(leaving=later)
        self.assertIsNone(planned["ask"])
        other = planned["other_ask"]
        self.assertEqual(other["query"], "ship=19722&to=Goal")
        self.assertEqual(
            [
                (stop["system_name"], stop["asked"]["character_name"])
                for stop in other["stops"]
            ],
            [("Middle", "Mara")],
        )
        self._ask(leaving=later)
        self.assertEqual(CynoAsk.objects.filter(taken_back_at=None).count(), 1)
        (off,) = self._messages(self.mara, "cyno_off")
        self.assertIn("No cyno needed in Middle", off.payload["title"])


class CynoAnswerTests(CynoTestCase):
    def setUp(self):
        super().setUp()
        self.brennir = self._pilot("Brennir", 9120, MIDDLE_STATION)
        self.goalie = self._pilot("Goalie", 9121, GOAL_STATION)
        self.ask_id = self._ask().json()["id"]

    def test_the_first_yes_takes_the_stop(self):
        self.assertIn("Kael knows", self._answer(self.mara, True))
        self.assertIn("Someone else", self._answer(self.brennir, True))
        (told,) = self._messages(self.user, "cyno_answer")
        self.assertIn(
            "Mara will light your cyno in Middle", told.payload["title"]
        )
        self.assertEqual(
            told.payload["body"], "Goal is still waiting for a yes."
        )
        self.assertIn("ship=19722&to=Goal", told.payload["url"])
        asked = self._planned()["stops"][0]["asked"]
        self.assertEqual(asked["character_name"], "Mara")

    def test_every_stop_has_one(self):
        self._answer(self.mara, True)
        self._answer(self.goalie, True)
        told = self._messages(self.user, "cyno_answer")[-1]
        self.assertEqual(
            told.payload["body"], "Every stop you asked for has a cyno."
        )

    def test_the_same_answer_twice_tells_once(self):
        self._answer(self.mara, True)
        self._answer(self.mara, True)
        self.assertEqual(len(self._messages(self.user, "cyno_answer")), 1)

    def test_a_no_is_not_reported(self):
        self._answer(self.mara, False)
        self.assertEqual(self._messages(self.user, "cyno_answer"), [])
        asked = self._planned()["stops"][0]["asked"]
        self.assertEqual((asked["asked"], asked["unanswered"]), (2, 1))

    def test_a_no_after_a_yes_opens_the_stop_again(self):
        self._answer(self.mara, True)
        self._answer(self.mara, False)
        told = self._messages(self.user, "cyno_answer")[-1]
        self.assertIn("Mara can't light your cyno", told.payload["title"])
        self.assertIn("Kael knows", self._answer(self.brennir, True))

    def test_who_said_yes_too_late_is_asked_again(self):
        first = self._messages(self.brennir)
        self._answer(self.mara, True)
        self._answer(self.brennir, True)
        self.assertEqual(len(self._messages(self.brennir)), len(first))
        self._answer(self.mara, False)
        self.assertEqual(len(self._messages(self.brennir)), len(first) + 1)
        self.assertIn("Kael knows", self._answer(self.brennir, True))
        asked = self._planned()["stops"][0]["asked"]
        self.assertEqual(asked["character_name"], "Brennir")

    def test_taking_back_a_late_cyno_still_tells_the_pilot(self):
        self._answer(self.mara, True)
        CynoAsk.objects.get().stops.update(
            at=timezone.now() - timedelta(minutes=5)
        )
        self._send("delete", f"asks/{self.ask_id}")
        self.assertEqual(len(self._messages(self.mara, "cyno_off")), 1)

    def test_taking_back_tells_only_who_said_yes(self):
        self._answer(self.mara, True)
        response = self._send("delete", f"asks/{self.ask_id}")
        self.assertEqual(response.status_code, 204)
        self._send("delete", f"asks/{self.ask_id}")
        self.assertEqual(len(self._messages(self.mara, "cyno_off")), 1)
        self.assertEqual(self._messages(self.brennir, "cyno_off"), [])
        self.assertIsNone(self._planned()["ask"])
        self.assertIn("any more", self._answer(self.brennir, True))
        self.assertEqual(len(self._messages(self.user, "cyno_answer")), 1)

    def test_someone_elses_ask(self):
        response = self._send("delete", f"asks/{self.ask_id}", user=self.mara)
        self.assertEqual(response.status_code, 404)

    def test_an_answer_after_the_time(self):
        CynoAsk.objects.get().stops.update(
            at=timezone.now() - timedelta(minutes=31)
        )
        self.assertIn("passed", self._answer(self.mara, True))
        self.assertEqual(self._messages(self.user, "cyno_answer"), [])


class CynoPilotTests(CynoTestCase):
    def _pilots(self):
        return self._send("get", "cyno-pilots", user=self.mara).json()

    def test_switching_a_pilot_off_and_on(self):
        (pilot,) = self._pilots()
        self.assertTrue(pilot["can_be_asked"])
        self.assertEqual(
            pilot["ships"], [{"ship_name": "Rapier", "system_name": "Middle"}]
        )
        for wanted in (False, True, True):
            response = self._send(
                "put",
                "cyno-pilots/9100",
                {"can_be_asked": wanted},
                user=self.mara,
            )
            self.assertEqual(response.status_code, 204)
            self.assertEqual(self._pilots()[0]["can_be_asked"], wanted)

    def test_someone_elses_pilot(self):
        response = self._send(
            "put", "cyno-pilots/9100", {"can_be_asked": False}
        )
        self.assertEqual(response.status_code, 404)
        self.assertTrue(CynoPilot.objects.exists())

    def test_without_the_planner_only_switching_off(self):
        self.allowed = {"structures.view": False}
        for wanted, status in ((True, 403), (False, 204)):
            response = self._send(
                "put",
                "cyno-pilots/9100",
                {"can_be_asked": wanted},
                user=self.mara,
            )
            self.assertEqual(response.status_code, status)


class UndockWatchTests(CynoTestCase):
    def setUp(self):
        super().setUp()
        self._hold(home=(HOME, AMARR_FACTION_ID))
        self.body = {
            "ship_type_id": NAGLFAR,
            "character_id": 9001,
            "system_id": HOME,
        }

    def _watch(self):
        return self._send("post", "undock-watches", self.body).status_code

    def _undocks(self):
        with self.captureOnCommitCallbacks(execute=True):
            tell_undock_watchers()
        return self._messages(self.user, "undock")

    def _open(self):
        FeedSystemContestedSnapshot.objects.all().delete()
        self._hold(goal=(GOAL, AMARR_FACTION_ID))

    def test_told_once_when_the_system_opens(self):
        self.assertFalse(self._planned()["watching_undock"])
        self.assertEqual(self._watch(), 204)
        self.assertEqual(self._watch(), 204)
        self.assertTrue(self._planned()["watching_undock"])
        self.assertEqual(self._undocks(), [])
        self._open()
        (message,) = self._undocks()
        self.assertEqual(
            message.payload["title"], "Your Naglfar can undock in Home"
        )
        self.assertEqual(len(self._undocks()), 1)

    def test_nothing_is_said_without_a_reading(self):
        self._watch()
        FeedSystemContestedSnapshot.objects.all().delete()
        self.assertEqual(self._undocks(), [])
        self.assertTrue(UndockWatch.objects.exists())

    def test_a_ship_that_is_gone(self):
        self._watch()
        self.dread.delete()
        self._open()
        self.assertEqual(self._undocks(), [])
        self.assertFalse(UndockWatch.objects.exists())

    def test_a_ship_that_is_not_stuck(self):
        self._open()
        self.assertEqual(self._watch(), 404)

    def test_old_asks_are_forgotten(self):
        self._open()
        self._ask()
        CynoAsk.objects.update(ends_at=timezone.now() - timedelta(days=31))
        self._undocks()
        self.assertFalse(CynoAsk.objects.exists())
