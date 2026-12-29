"""Corporation tools (#3591 phase 2): who sees which corporation, and what
the tools return. Who is offered which tool is in test_pilot_permissions."""

from unittest import mock

from alliance.models import AllianceHealthSnapshot
from agent_access.models import AgentGrant, AgentPilotCall
from agent_access.tests.pilot_helpers import (
    BUILD,
    INDUSTRY_TOOL_NAMES,
    PilotTestCase,
)
from applications.models import EveCorporationApplication
from eveonline.helpers.corporations.update import refresh_alliance_executors
from eveonline.models import EveAlliance
from groups.models import UserCommunityStatus


def result(reply):
    return reply.json()["result"]


class CorporationScopeTest(PilotTestCase):
    def setUp(self):
        super().setUp()
        self.ceo = self.member("ceo")
        self.own = self.corporation(98000001, ceo=self.ceo)
        self.other = self.corporation(98000002, ceo=self.member("other_ceo"))
        self.token = self.sign_in(self.ceo)["access_token"]

    def test_ceo_sees_their_own_corporation_by_default(self):
        reply = result(self.call_tool(self.token, "list_corporation_members"))
        corporation = reply["structuredContent"]["corporation"]
        self.assertEqual(corporation["corporation_id"], 98000001)

    def test_another_corporation_is_refused_like_a_missing_one(self):
        other = self.call_tool(
            self.token, "corp_application_tasks", {"corporation_id": 98000002}
        ).json()
        missing = self.call_tool(
            self.token, "corp_application_tasks", {"corporation_id": 1}
        ).json()
        self.assertEqual(result_text(other), "Not a corporation you can see")
        self.assertEqual(result_text(other), result_text(missing))
        self.assertEqual(
            AgentPilotCall.objects.filter(refused=True).count(), 2
        )

    def test_losing_the_ceo_seat_ends_the_tools_at_the_next_call(self):
        self.own.ceo = None
        self.own.save()
        reply = self.call_tool(self.token, "list_corporation_members").json()
        self.assertIn("Unknown tool", reply["error"]["message"])
        self.assertNotIn("corp_trial_tasks", self.tool_names(self.token))

    def test_ceo_of_a_corporation_outside_our_alliances_gets_nothing(self):
        outsider = self.member("outsider")
        self.corporation(98000003, alliance_id=99000001, ceo=outsider)
        token = self.sign_in(outsider)["access_token"]
        self.assertEqual(
            self.tool_names(token), {"whoami", *INDUSTRY_TOOL_NAMES}
        )

    def test_a_director_of_two_corporations_must_say_which(self):
        director = self.member("director")
        self.add_director(self.own, director, 9001)
        self.add_director(self.other, director, 9002)
        token = self.sign_in(director)["access_token"]
        reply = result(self.call_tool(token, "corp_trial_tasks"))
        self.assertTrue(reply["isError"])
        self.assertFalse(AgentPilotCall.objects.filter(refused=True).exists())
        reply = result(
            self.call_tool(
                token, "corp_trial_tasks", {"corporation_id": 98000002}
            )
        )
        self.assertFalse(reply["isError"])


def result_text(reply):
    if "error" in reply:
        return reply["error"]["message"]
    return reply["result"]["content"][0]["text"]


class ExecutorTest(PilotTestCase):
    def setUp(self):
        super().setUp()
        self.executor = self.member("executor")
        self.executor_corp = self.corporation(98000100, ceo=self.executor)
        self.corporation(98000200, alliance_id=BUILD, ceo=self.member("b"))

    def test_executor_lists_every_corporation(self):
        self.make_executor(self.executor_corp)
        token = self.sign_in(self.executor)["access_token"]
        reply = result(self.call_tool(token, "list_corporations"))
        ids = {
            c["corporation_id"]
            for c in reply["structuredContent"]["corporations"]
        }
        self.assertEqual(ids, {98000100, 98000200})

    def test_executor_members_and_tasks_stay_with_their_own_corporation(self):
        self.make_executor(self.executor_corp)
        token = self.sign_in(self.executor)["access_token"]
        for tool in ("list_corporation_members", "corp_trial_tasks"):
            with self.subTest(tool=tool):
                own = self.call_tool(token, tool, {"corporation_id": 98000100})
                self.assertFalse(result(own)["isError"])
                other = self.call_tool(
                    token, tool, {"corporation_id": 98000200}
                ).json()
                self.assertEqual(
                    result_text(other), "Not a corporation you can see"
                )

    def test_a_director_of_the_executor_corporation_is_not_the_executor(self):
        self.make_executor(self.executor_corp)
        director = self.member("exec_director")
        self.add_director(self.executor_corp, director, 9100)
        token = self.sign_in(director)["access_token"]
        self.assertNotIn("list_corporations", self.tool_names(token))
        reply = self.call_tool(
            token, "list_corporation_members", {"corporation_id": 98000200}
        ).json()
        self.assertEqual(result_text(reply), "Not a corporation you can see")

    def test_no_executor_until_esi_has_said_who(self):
        token = self.sign_in(self.executor)["access_token"]
        self.assertNotIn("list_corporations", self.tool_names(token))

    def test_refresh_reads_the_executor_from_esi(self):
        response = mock.Mock()
        response.success.return_value = True
        response.results.return_value = {"executor_corporation_id": 98000100}
        with mock.patch(
            "eveonline.helpers.corporations.update.EsiClient"
        ) as client:
            client.return_value.get_alliance.return_value = response
            self.assertEqual(refresh_alliance_executors(), 2)
        self.assertEqual(
            EveAlliance.objects.get(
                pk=self.executor_corp.alliance_id
            ).executor_corporation_id,
            98000100,
        )

    def test_an_esi_error_keeps_the_stored_executor(self):
        self.make_executor(self.executor_corp)
        response = mock.Mock(response_code=502)
        response.success.return_value = False
        with mock.patch(
            "eveonline.helpers.corporations.update.EsiClient"
        ) as client:
            client.return_value.get_alliance.return_value = response
            self.assertEqual(refresh_alliance_executors(), 0)
        self.assertEqual(
            EveAlliance.objects.get(
                pk=self.executor_corp.alliance_id
            ).executor_corporation_id,
            98000100,
        )


class TaskContentTest(PilotTestCase):
    def setUp(self):
        super().setUp()
        self.ceo = self.member("ceo")
        self.corp = self.corporation(98000001, ceo=self.ceo)
        self.corporation(98000002, ceo=self.member("other_ceo"))
        self.trialist = self.member("trialist")
        self.main_in(self.trialist, 5001, 98000001)
        self.promoted = self.member("promoted")
        self.main_in(self.promoted, 5002, 98000001)
        self.moved = self.member("moved")
        self.main_in(self.moved, 5003, 98000002)
        self.idle = self.member("idle")
        self.main_in(self.idle, 5004, 98000001)
        self.away = self.member("away")
        self.main_in(self.away, 5005, 98000001)
        for user in (self.trialist, self.moved):
            self.set_status(user, UserCommunityStatus.STATUS_TRIAL)
        self.set_status(self.promoted, UserCommunityStatus.STATUS_ACTIVE)
        self.set_status(self.idle, UserCommunityStatus.STATUS_ACTIVE)
        self.set_status(self.away, UserCommunityStatus.STATUS_ON_LEAVE)

        def row(user, pilot, decision="approve", corporation_id=98000001):
            return {
                "user_id": user.id,
                "pilot": pilot,
                "corporation_id": corporation_id,
                "decision": decision,
                "reason": "r",
            }

        AllianceHealthSnapshot.objects.create(
            payload={
                "hygiene": {
                    "trial": {
                        "buckets": {
                            "current": [
                                row(self.trialist, "T"),
                                # Promoted since the snapshot.
                                row(self.promoted, "P"),
                                # Moved to another corporation since.
                                row(self.moved, "MOVED"),
                                row(self.idle, "X", "fail", 98000002),
                            ]
                        }
                    },
                    "leave": {
                        "recommended": [
                            row(self.idle, "IDLE"),
                            # Already on leave since the snapshot.
                            row(self.away, "AWAY"),
                            row(self.moved, "MOVED"),
                        ],
                        "inactive": [row(self.away, "AWAY")],
                    },
                }
            }
        )
        self.token = self.sign_in(self.ceo)["access_token"]

    def content(self, tool):
        return result(self.call_tool(self.token, tool))["structuredContent"]

    def test_trial_tasks_are_current_trials_still_in_this_corporation(self):
        tasks = self.content("corp_trial_tasks")["tasks"]
        self.assertEqual(list(tasks), ["approve"])
        self.assertEqual(
            [p["pilot"] for p in tasks["approve"]["pilots"]], ["T"]
        )

    def test_leave_tasks_follow_current_status_and_corporation(self):
        content = self.content("corp_leave_tasks")
        tasks = content["tasks"]
        self.assertEqual(
            [p["pilot"] for p in tasks["recommended"]["pilots"]], ["IDLE"]
        )
        self.assertEqual(
            [p["pilot"] for p in tasks["inactive"]["pilots"]], ["AWAY"]
        )
        self.assertEqual(content["on_leave_now"], 1)

    def test_application_tasks_list_pending_applications(self):
        EveCorporationApplication.objects.create(
            corporation_id=98000001, user=self.trialist
        )
        EveCorporationApplication.objects.create(
            corporation_id=98000002, user=self.promoted
        )
        pending = self.content("corp_application_tasks")["pending"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["waiting_days"], 0)

    def test_members_tool_uses_the_sites_rows(self):
        members = self.content("list_corporation_members")["members"]
        self.assertIn(5001, {m.get("character_id") for m in members})
        self.assertFalse(AgentGrant.objects.get().revoked_at)


class MemberListSizeTest(PilotTestCase):
    """A large roster is answered in pages an assistant can read (#4093)."""

    MEMBERS = 200

    def setUp(self):
        super().setUp()
        self.ceo = self.member("ceo")
        self.corporation(98000001, ceo=self.ceo)
        # Made in reverse, so the database's order is not the answer's.
        for number in reversed(range(self.MEMBERS)):
            self.character(None, 7000 + number, 98000001)
        self.token = self.sign_in(self.ceo)["access_token"]

    def answer(self, **arguments):
        return result(
            self.call_tool(self.token, "list_corporation_members", arguments)
        )

    def names(self, answer):
        return [
            m["character_name"] for m in answer["structuredContent"]["members"]
        ]

    def test_a_large_roster_is_cut_and_says_so(self):
        answer = self.answer()
        self.assertLess(len(answer["content"][0]["text"]), 41_000)
        self.assertLess(len(self.names(answer)), self.MEMBERS)
        self.assertIn("skip", " ".join(answer["structuredContent"]["cut"]))

    def test_reading_on_with_skip_returns_every_member_once_by_name(self):
        seen = []
        while len(seen) < self.MEMBERS + 1:
            page = self.names(self.answer(skip=len(seen)))
            if not page:
                break
            seen += page
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(len(seen), self.MEMBERS + 1)
        self.assertEqual(seen, sorted(seen, key=str.lower))

    def test_contains_finds_a_member_past_the_first_page(self):
        answer = self.answer(contains="pilot 7199")
        self.assertEqual(self.names(answer), ["Pilot 7199"])

    def test_rows_are_short_unless_the_full_row_is_asked_for(self):
        short = self.answer(contains="pilot 7005")
        full = self.answer(contains="pilot 7005", full=True)
        short_row = short["structuredContent"]["members"][0]
        full_row = full["structuredContent"]["members"][0]
        self.assertNotIn("status_history", short_row)
        self.assertIn("status_history", full_row)
        self.assertEqual(short_row, {k: full_row[k] for k in short_row})

    def test_contains_searches_what_a_row_says_not_its_field_names(self):
        trialist = self.member("trialist")
        self.main_in(trialist, 8000, 98000001)
        UserCommunityStatus.objects.create(user=trialist, status="trial")
        self.assertEqual(
            self.names(self.answer(contains="trial")), ["Pilot 8000"]
        )

    def test_contains_searches_fields_the_short_row_leaves_out(self):
        pilot = self.member("hidden_field")
        self.main_in(pilot, 8100, 98000001)
        answer = self.answer(contains="hidden_field")
        self.assertEqual(self.names(answer), ["Pilot 8100"])
        self.assertNotIn(
            "user_name", answer["structuredContent"]["members"][0]
        )

    def test_rows_leave_the_promote_offer_to_the_site(self):
        """The Members tab's buttons and promote_trial_member follow
        different rules, so the list doesn't say who can be promoted."""
        for full in (False, True):
            with self.subTest(full=full):
                row = self.answer(contains="pilot 7005", full=full)
                self.assertNotIn(
                    "can_promote", row["structuredContent"]["members"][0]
                )

    def test_full_rows_are_cut_to_the_same_limit(self):
        answer = self.answer(full=True)
        self.assertLess(len(answer["content"][0]["text"]), 41_000)
        self.assertIn("cut", answer["structuredContent"])


class UncoveredCorporationTest(PilotTestCase):
    """The hourly health review only covers FL33T's corporations, so an empty
    list for another isn't "nothing to do" (#4099)."""

    def test_a_reviewed_corporation_says_it_is_covered(self):
        ceo = self.member("ceo")
        self.corporation(98000001, ceo=ceo)
        token = self.sign_in(ceo)["access_token"]
        for tool in ("corp_trial_tasks", "corp_leave_tasks"):
            with self.subTest(tool=tool):
                content = result(self.call_tool(token, tool))[
                    "structuredContent"
                ]
                self.assertTrue(content["covered"])

    def test_an_unreviewed_corporation_says_its_members_are_not_covered(self):
        ceo = self.member("ceo")
        self.corporation(98000002, alliance_id=BUILD, ceo=ceo)
        token = self.sign_in(ceo)["access_token"]
        for tool in ("corp_trial_tasks", "corp_leave_tasks"):
            with self.subTest(tool=tool):
                content = result(self.call_tool(token, tool))[
                    "structuredContent"
                ]
                self.assertFalse(content["covered"])
                self.assertIn("doesn't include", content["note"])
