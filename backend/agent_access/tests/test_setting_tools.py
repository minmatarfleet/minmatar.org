"""Freight prices and SRP amounts through an assistant (#3850, step 3): the
draft, the price rules, the request, and that only a person approves it."""

import json
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from agent_access import pilot, rules
from agent_access.models import (
    AgentAreaSwitch,
    AgentChange,
    AgentGrant,
    AgentPilotSettings,
)
from agent_access.tests.test_change_tools import REASON, ChangeCase
from app.testing import auth_headers
from eveonline.models import EveLocation
from freight.models import (
    FREIGHT_CORPORATION_ID,
    EveFreightRoute,
    FreightChangeLog,
    FreightContract,
    FreightPricingSettings,
)
from groups.helpers.feature_access import clear_feature_cache
from manage_hub.models import (
    AssistantActionMode,
    AssistantRequest,
    AssistantRequestChange,
)
from market.models.location_price import EveMarketItemLocationPrice
from srp.models import (
    EveFleetShipReimbursement,
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)
from tribes.models import TribeGroupChief

HURRICANE = 24702
OXYGEN = 17887


class SettingCase(ChangeCase):
    """`self.pilot` is the Freighters chief; Jita → Rens costs 300."""

    def setUp(self):
        super().setUp()
        self.group = self.freighters(chief=self.pilot)
        self.boss = self.superuser("boss")
        self.jita, self.rens, self.hek = (
            EveLocation.objects.create(
                location_id=number,
                location_name=f"{name} IV",
                short_name=name,
                solar_system_id=number,
                solar_system_name=name,
                freight_active=True,
                price_baseline=name == "Jita",
            )
            for number, name in enumerate(("Jita", "Rens", "Hek"), 1)
        )
        self.route = self.lane(self.jita, self.rens)
        category = EveCategory.objects.create(
            id=6, name="Ship", published=True
        )
        self.ships = EveGroup.objects.create(
            id=419, name="Battlecruiser", published=True, eve_category=category
        )
        for pk, name in (
            (OXYGEN, "Oxygen Isotopes"),
            (HURRICANE, "Hurricane"),
        ):
            self.item(pk, name)
        for number in (501, 502):
            self.contract(number, self.jita, self.rens)

    def item(self, pk, name):
        item = EveType.objects.create(
            id=pk, name=name, published=True, eve_group=self.ships
        )
        EveMarketItemLocationPrice.objects.create(
            location=self.jita,
            item=item,
            sell_price=900,
            buy_price=800,
            split_price=850,
        )
        return item

    @staticmethod
    def lane(start, end, rate=300):
        return EveFreightRoute.objects.create(
            origin_location=start, destination_location=end, isk_per_m3=rate
        )

    def contract(self, number, start, end, **fields):
        return FreightContract.objects.create(
            contract_id=number,
            corporation=self.corporation(98100000 + number),
            type="courier",
            status="finished",
            issuer_id=1,
            assignee_id=FREIGHT_CORPORATION_ID,
            start_location_id=start.location_id,
            end_location_id=end.location_id,
            volume=100_000,
            reward=30_000_000,
            **fields,
        )

    def rate(self, value, route=None, evidence="contract 501", **more):
        return {
            "change": "route",
            "route": str((route or self.route).pk),
            "field": "isk_per_m3",
            "value": str(value),
            "evidence": evidence,
            **more,
        }

    def draft(self, tool="change_freight", /, **args):
        preview = self.preview(tool, **args)
        data, result = self.result(tool, **args, **self.confirmed(preview))
        self.assertFalse(result["isError"], result)
        self.assertFalse(data["saved"])
        self.assertTrue(data["drafted"])
        return data["draft"]

    def send(self, code):
        with self.captureOnCommitCallbacks(execute=True):
            data, result = self.result("send_request", code=code)
        self.assertFalse(result["isError"], result)
        return data

    def route_rate(self):
        self.route.refresh_from_db()
        return self.route.isk_per_m3

    def moved(self, old, new, days=1, route=None):
        row = FreightChangeLog.objects.create(
            target=FreightChangeLog.Target.ROUTE,
            target_id=(route or self.route).pk,
            action=FreightChangeLog.Action.CHANGED,
            field="isk_per_m3",
            old_value=str(old),
            new_value=str(new),
        )
        FreightChangeLog.objects.filter(pk=row.pk).update(
            created_at=timezone.now() - timedelta(days=days)
        )


class DraftAndSendTest(SettingCase):
    def test_nothing_changes_until_a_person_approves(self):
        preview = self.preview("change_freight", **self.rate(330))
        self.assertEqual(preview["current"], "300 ISK per m³")
        self.assertEqual(preview["after"], "330 ISK per m³")
        self.assertEqual(preview["mode"], rules.NEEDS_APPROVAL)
        self.assertEqual(len(preview["effect"]), 5)
        self.assertIn(
            "Contract 501, Jita → Rens", preview["evidence"][0]["text"]
        )
        draft = self.draft(**self.rate(330))
        self.assertFalse(AssistantRequest.objects.exists())
        sent = self.send(draft["code"])
        self.assertEqual(self.route_rate(), 300)

        request = AssistantRequest.objects.get()
        self.assertEqual(request.asked_by, self.pilot)
        self.assertEqual(request.assistant, "Claude")
        self.assertEqual(request.approver_group, "supply.freighters")
        self.assertEqual(sent["sent"][0]["id"], request.pk)
        change = request.changes.get()
        self.assertEqual((change.old, change.new), (300, 330))
        self.assertEqual(change.why["reason"], REASON)
        self.assertEqual(len(change.why["answers"]), 3)
        self.assertEqual(len(change.why["effect"]), 5)
        row = AgentChange.objects.get(status=AgentChange.Status.SENT)
        self.assertEqual(row.request, request)

        shown = self.client.get(
            f"/api/manage/requests/{request.pk}", **auth_headers(self.pilot)
        ).json()
        self.assertEqual(shown["changes"][0]["why"]["reason"], REASON)
        response = self.client.post(
            f"/api/manage/requests/{request.pk}/approve",
            json.dumps({"changes": [{"id": change.pk, "now": 300}]}),
            content_type="application/json",
            **auth_headers(self.pilot),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.route_rate(), 330)

    def test_several_changes_make_one_request(self):
        other = self.lane(self.jita, self.hek)
        self.contract(600, self.hek, self.jita)
        self.draft(**self.rate(330))
        draft = self.draft(
            **self.rate(330, route=other, evidence="contract 600")
        )
        self.assertEqual(
            [row["to"] for row in draft["changes"]], ["330 ISK per m³"] * 2
        )
        self.send(draft["code"])
        self.assertEqual(AssistantRequest.objects.get().changes.count(), 2)

    def test_the_same_item_is_on_the_draft_once(self):
        self.draft(**self.rate(330))
        draft = self.draft(**self.rate(340))
        self.assertEqual(
            [row["to"] for row in draft["changes"]], ["340 ISK per m³"]
        )

    def test_only_the_draft_as_it_was_read_is_sent(self):
        old = self.draft(**self.rate(330))["code"]
        self.draft(**self.rate(340))
        self.refused("preview first", "send_request", code=old)
        self.assertFalse(AssistantRequest.objects.exists())

    def test_an_empty_draft_sends_nothing(self):
        self.refused("nothing to change", "send_request", code="abc")

    def test_a_draft_lasts_a_day(self):
        code = self.draft(**self.rate(330))["code"]
        AgentChange.objects.update(expires_at=timezone.now())
        self.refused("nothing to change", "send_request", code=code)

    def test_a_value_that_moved_sends_nothing(self):
        code = self.draft(**self.rate(330))["code"]
        EveFreightRoute.objects.update(isk_per_m3=310)
        text = self.refused(
            "know the current value", "send_request", code=code
        )
        self.assertIn("310 ISK per m³", text)
        self.assertFalse(AssistantRequest.objects.exists())

    def test_an_item_with_a_request_waiting_cannot_be_asked_for_again(self):
        self.send(self.draft(**self.rate(330))["code"])
        text = self.refused(
            "requests waiting", "change_freight", **self.rate(340)
        )
        self.assertIn("one request at a time", text)

    def test_a_pilot_has_three_requests_waiting_at_most(self):
        for _ in range(3):
            AssistantRequest.objects.create(
                asked_by=self.pilot,
                assistant="Claude",
                screen="freight_routes",
                approver_group="supply.freighters",
            )
        self.refused("requests waiting", "change_freight", **self.rate(330))
        AssistantRequest.objects.filter(pk__gt=0).first().delete()
        self.preview("change_freight", **self.rate(330))

    def test_a_request_has_twenty_changes_at_most(self):
        AgentPilotSettings.objects.update(changes_in_request=1)
        other = self.lane(self.jita, self.hek)
        self.draft(**self.rate(330))
        self.refused(
            "changes in one request",
            "change_freight",
            **self.rate(330, route=other, evidence=f"price {OXYGEN}"),
        )
        # The same item again takes the place of the first.
        self.draft(**self.rate(340))

    def test_taking_back_a_request_and_a_draft_change(self):
        draft = self.draft(**self.rate(330))
        self.result("withdraw_request", draft_change=draft["changes"][0]["id"])
        data, _ = self.result("list_requests")
        self.assertEqual(data["draft"], {"changes": [], "code": None})
        self.send(self.draft(**self.rate(330))["code"])
        request = AssistantRequest.objects.get()
        data, _ = self.result("withdraw_request", request_id=request.pk)
        self.assertEqual(data["request"]["state"], "withdrawn")
        self.refused(
            "the site said no", "withdraw_request", request_id=request.pk
        )
        self.refused("a value that fits", "withdraw_request")

    def test_two_pilots_drafts_of_one_item_make_one_request(self):
        code = self.draft(**self.rate(330))["code"]
        mine, self.key = self.key, self.token(self.boss)
        self.send(self.draft(**self.rate(340))["code"])
        self.key = mine
        text = self.refused("requests waiting", "send_request", code=code)
        self.assertIn("Nothing was sent", text)
        self.assertEqual(AssistantRequest.objects.count(), 1)

    def test_the_approver_gets_the_figures_of_the_day_it_was_sent(self):
        code = self.draft(
            **self.rate(
                270,
                field="alliance_isk_per_m3",
                evidence="contract 501, contract 502",
            )
        )["code"]
        EveFreightRoute.objects.update(isk_per_m3=385)
        self.send(code)
        self.assertIn(
            "30%", AssistantRequestChange.objects.get().why["warning"]
        )

    def test_answers_are_clean_text_too(self):
        args = self.rate(330)
        preview = self.preview("change_freight", **args)
        self.refused(
            "clean text",
            "change_freight",
            **args,
            **self.confirmed(
                preview, answers="Yes\nNo\nsee evil.example.com/login"
            ),
        )

    def test_the_days_limit_counts_every_change_sent(self):
        AgentPilotSettings.objects.update(changes_per_day=1)
        self.draft(**self.rate(330))
        code = self.draft(
            **self.rate(7, field="days_to_complete", evidence="")
        )["code"]
        AssistantActionMode.objects.create(
            action="freight.route", needs_approval=False
        )
        self.refused("changes right away", "send_request", code=code)
        self.assertEqual(self.route_rate(), 300)

    def test_a_mode_set_to_right_away_saves_at_once(self):
        AssistantActionMode.objects.create(
            action="freight.route", needs_approval=False
        )
        data = self.change("change_freight", **self.rate(330))
        self.assertEqual(data["now"], "330 ISK per m³")
        self.assertEqual(self.route_rate(), 330)
        self.assertFalse(AssistantRequest.objects.exists())
        log = FreightChangeLog.objects.get()
        self.assertEqual((log.user, log.new_value), (self.pilot, "330"))

    def test_a_draft_sent_after_the_mode_changed_is_saved(self):
        code = self.draft(**self.rate(330))["code"]
        AssistantActionMode.objects.create(
            action="freight.route", needs_approval=False
        )
        data = self.send(code)
        self.assertEqual(data["sent"], [])
        self.assertEqual(len(data["saved_right_away"]), 1)
        self.assertEqual(self.route_rate(), 330)
        self.assertTrue(
            AgentChange.objects.filter(
                status=AgentChange.Status.SAVED, saved_at__isnull=False
            ).exists()
        )

    def test_what_the_site_refuses_never_reaches_the_draft(self):
        self.hek.freight_active = False
        self.hek.save()
        shut = self.lane(self.jita, self.hek)
        EveFreightRoute.objects.filter(pk=shut.pk).update(active=False)
        text = self.refused(
            "the site said no",
            "change_freight",
            change="route",
            route=str(shut.pk),
            field="active",
            value="on",
        )
        self.assertIn("not a freight location", text)

    def test_no_tool_approves(self):
        self.assertFalse(
            [
                name
                for name in pilot.ALL_TOOLS
                if "approve" in name or name in ("answer_request",)
            ]
        )


class WhoTest(SettingCase):
    def as_pilot(self, user):
        self.key = self.token(user)

    def test_a_freighter_without_a_seat_is_not_offered_the_tool(self):
        line = self.member("line")
        self.as_pilot(line)
        reply = self.call_tool(self.key, "change_freight", self.rate(330))
        self.assertIn("error", reply.json())
        self.assertFalse(AgentChange.objects.filter(user=line).exists())

    def test_a_chief_who_stepped_down_cannot_send_the_draft(self):
        code = self.draft(**self.rate(330))["code"]
        TribeGroupChief.objects.all().delete()
        clear_feature_cache()
        data, _ = self.result("list_requests")
        self.assertEqual(data["draft"]["changes"], [])
        self.refused("nothing to change", "send_request", code=code)
        self.assertFalse(AssistantRequest.objects.exists())

    def test_a_former_chief_doesnt_read_the_old_value(self):
        self.send(self.draft(**self.rate(330))["code"])
        data, _ = self.result("list_requests")
        self.assertEqual(
            data["requests"][0]["changes"][0]["from"], "300 ISK per m³"
        )
        TribeGroupChief.objects.all().delete()
        clear_feature_cache()
        data, _ = self.result("list_requests")
        self.assertNotIn("from", data["requests"][0]["changes"][0])

    def test_a_draft_reads_back_only_what_can_still_be_sent(self):
        self.draft(**self.rate(330))
        AgentChange.objects.filter(status="draft").update(
            tool="change_srp_amount"
        )
        draft = self.draft(
            **self.rate(7, field="days_to_complete", evidence="")
        )
        self.assertEqual(len(draft["changes"]), 1)
        self.send(draft["code"])

    def test_a_switched_off_area_sends_nothing(self):
        code = self.draft(**self.rate(330))["code"]
        AgentAreaSwitch.objects.filter(area="freight").update(changes=False)
        self.refused("nothing to change", "send_request", code=code)

    def test_another_pilots_requests_and_draft_stay_theirs(self):
        draft = self.draft(**self.rate(330))
        waiting = AssistantRequest.objects.create(
            asked_by=self.pilot,
            assistant="Claude",
            screen="freight_routes",
            approver_group="supply.freighters",
        )
        # A superuser may approve it, and still can't here.
        self.as_pilot(self.boss)
        data, _ = self.result("list_requests")
        self.assertEqual(data["requests"], [])
        self.assertEqual(data["draft"]["changes"], [])
        self.refused("nothing to change", "send_request", code=draft["code"])
        self.refused(
            "the site said no", "withdraw_request", request_id=waiting.pk
        )
        self.refused(
            "the site said no",
            "withdraw_request",
            draft_change=draft["changes"][0]["id"],
        )
        waiting.refresh_from_db()
        self.assertEqual(waiting.state, "waiting")

    def test_with_no_chief_a_superuser_approves(self):
        TribeGroupChief.objects.all().delete()
        clear_feature_cache()
        self.as_pilot(self.boss)
        with mock.patch(
            "manage_hub.assistant_requests.notify_user"
        ) as notified:
            self.send(self.draft(**self.rate(330))["code"])
        self.assertEqual(
            [call.args[0] for call in notified.call_args_list], [self.boss]
        )

    def test_refusals_by_a_rule_never_end_the_sign_in(self):
        for value in (900, 901, 902, 903, 904, 905):
            self.result("change_freight", **self.rate(value))
        self.assertIsNone(AgentGrant.objects.get(user=self.pilot).revoked_at)


class PriceRulesTest(SettingCase):
    def test_a_step_over_the_most_is_refused_with_what_would_pass(self):
        text = self.refused("price step", "change_freight", **self.rate(500))
        self.assertIn("between 150 ISK per m³ and 450 ISK per m³", text)
        self.assertIn("67%", text)

    def test_a_big_step_needs_two_pieces_and_warns(self):
        self.refused("bring evidence", "change_freight", **self.rate(400))
        preview = self.preview(
            "change_freight",
            **self.rate(400, evidence="contract 501, contract 502"),
        )
        self.assertIn("33%", preview["warning"])

    def test_the_same_piece_twice_is_one(self):
        self.refused(
            "bring evidence",
            "change_freight",
            **self.rate(400, evidence="contract 501, contract 501"),
        )

    def test_small_steps_in_a_week_count_together(self):
        self.moved(250, 300)  # 20%
        self.moved(312, 250)  # 20%
        text = self.refused("price drift", "change_freight", **self.rate(345))
        self.assertIn("moved 40% in 7 days", text)
        self.preview("change_freight", **self.rate(327))

    def test_an_empty_alliance_price_moved_with_the_standard_one(self):
        self.moved(200, 300)
        self.refused(
            "price drift",
            "change_freight",
            **self.rate(330, field="alliance_isk_per_m3"),
        )

    def test_a_big_step_cannot_rest_on_market_prices_alone(self):
        self.item(16274, "Helium Isotopes")
        prices = f"price 16274, price {OXYGEN}"
        self.refused(
            "bring evidence",
            "change_freight",
            **self.rate(400, evidence=prices),
        )
        self.preview(
            "change_freight",
            **self.rate(400, evidence=f"{prices}, contract 501"),
        )

    def test_steps_older_than_a_week_dont_count(self):
        self.moved(200, 300, days=8)
        self.preview("change_freight", **self.rate(345))

    def test_another_routes_steps_dont_count(self):
        self.moved(200, 300, route=self.lane(self.jita, self.hek))
        self.preview("change_freight", **self.rate(345))

    def test_evidence_about_something_else_is_refused(self):
        self.contract(700, self.jita, self.hek)
        for evidence in (
            "",
            "contract 700",
            "contract 999",
            "killmail 5",
            f"price {HURRICANE}",
            "price 1",
            "trust me",
        ):
            with self.subTest(evidence=evidence):
                AgentChange.objects.all().delete()
                self.pilot.agent_pilot_calls.all().delete()
                self.refused(
                    "bring evidence",
                    "change_freight",
                    **self.rate(330, evidence=evidence),
                )

    def test_the_isotope_price_and_the_way_back_count(self):
        self.contract(701, self.rens, self.jita)
        for evidence in ("contract 701", f"price {OXYGEN}"):
            self.preview("change_freight", **self.rate(330, evidence=evidence))

    def test_a_price_from_or_to_nothing_stays_on_the_site(self):
        self.refused(
            "price step",
            "change_freight",
            **self.rate(20, field="min_fee_millions"),
        )
        self.refused("price step", "change_freight", **self.rate(0))

    def test_an_empty_alliance_price_is_measured_from_the_standard_one(self):
        self.refused(
            "price step",
            "change_freight",
            **self.rate(100, field="alliance_isk_per_m3"),
        )
        preview = self.preview(
            "change_freight", **self.rate(270, field="alliance_isk_per_m3")
        )
        self.assertEqual(preview["current"], "none")
        # 350,000 m³.
        self.assertIn("105.0M ISK → 94.5M ISK", preview["effect"][-1])

    def test_a_percentage_is_sent_and_shown_as_one(self):
        EveFreightRoute.objects.update(collateral_modifier=0.01)
        draft = self.draft(**self.rate("1.1%", field="collateral_modifier"))
        self.assertEqual(draft["changes"][0]["from"], "1%")
        self.assertEqual(draft["changes"][0]["to"], "1.1%")
        self.send(draft["code"])
        self.assertEqual(AssistantRequestChange.objects.get().new, 0.011)

    def test_limits_and_switches_need_no_evidence(self):
        for field, value in (
            ("max_collateral", "5,000,000,000"),
            ("days_to_complete", "7"),
            ("active", "off"),
        ):
            with self.subTest(field=field):
                self.preview(
                    "change_freight",
                    **self.rate(value, field=field, evidence=""),
                )

    def test_values_that_dont_fit(self):
        for field, value in (
            ("isk_per_m3", "nan"),
            ("isk_per_m3", "3e2"),
            ("isk_per_m3", "300 ISK"),
            ("isk_per_m3", "1.1%"),
            ("isk_per_m3", "none"),
            ("active", "1"),
            ("days_to_complete", "none"),
            ("hauler_pay_millions", "50"),
        ):
            with self.subTest(field=field, value=value):
                self.pilot.agent_pilot_calls.all().delete()
                self.refused(
                    "a value that fits",
                    "change_freight",
                    **self.rate(value, field=field),
                )

    def test_a_name_that_matches_two_routes_changes_nothing(self):
        self.lane(self.jita, self.hek)
        text = self.refused(
            "one clear target",
            "change_freight",
            **{**self.rate(330), "route": "Jita"},
        )
        self.assertIn("Jita → Rens", text)
        self.assertIn("Jita → Hek", text)

    def test_freeform_prices(self):
        FreightPricingSettings.objects.update_or_create(
            pk=FreightPricingSettings.load().pk,
            defaults={"hauler_pay_millions": 100},
        )
        args = {
            "change": "freeform_prices",
            "field": "hauler_pay_millions",
            "value": "110",
            "evidence": "contract 501",
        }
        self.send(self.draft(**args)["code"])
        change = AssistantRequestChange.objects.get()
        self.assertEqual(change.action, "freight.pricing")
        self.assertEqual((change.old, change.new), (100, 110))
        self.refused(
            "a value that fits", "change_freight", **{**args, "route": "Jita"}
        )

    def test_turning_the_return_leg_off_needs_two_pieces(self):
        args = {
            "change": "freeform_prices",
            "field": "charge_return_leg",
            "value": (
                "off"
                if FreightPricingSettings.load().charge_return_leg
                else "on"
            ),
        }
        self.refused(
            "bring evidence",
            "change_freight",
            evidence="contract 501",
            **args,
        )
        preview = self.preview(
            "change_freight",
            evidence=f"contract 501, price {OXYGEN}",
            **args,
        )
        self.assertIn("warning", preview)


class SrpAmountTest(SettingCase):
    def setUp(self):
        super().setUp()
        self.manager = self.srp_manager()
        self.key = self.token(self.manager)
        self.program = ShipReimbursementProgram.objects.create(
            eve_type_id=HURRICANE, typical_value=100_000_000
        )
        self.amount(50_000_000, days=30)

    def amount(self, value, days=0):
        row = ShipReimbursementProgramAmount.objects.create(
            program=self.program, srp_value=value
        )
        ShipReimbursementProgramAmount.objects.filter(pk=row.pk).update(
            created_at=timezone.now() - timedelta(days=days)
        )

    def loss(self, number, ship=HURRICANE):
        EveFleetShipReimbursement.objects.create(
            external_killmail_link="x",
            killmail_id=number,
            character_id=1,
            character_name="A",
            primary_character_id=1,
            primary_character_name="A",
            amount=1,
            ship_name="Hurricane",
            ship_type_id=ship,
        )

    def ask(self, value, evidence=f"price {HURRICANE}"):
        return {
            "change": "amount",
            "ship": "hurricane",
            "value": str(value),
            "evidence": evidence,
        }

    def test_an_amount_waits_for_a_superuser(self):
        draft = self.draft("change_srp_amount", **self.ask(55_000_000))
        self.assertIn(
            "Share of a fitted ship: about 50% → 55%",
            draft["changes"][0]["effect"],
        )
        self.send(draft["code"])
        request = AssistantRequest.objects.get()
        self.assertEqual(request.approver_group, "")
        change = request.changes.get()
        self.assertEqual((change.old, change.new), (50_000_000, 55_000_000))
        body = json.dumps({"changes": [{"id": change.pk, "now": change.old}]})
        for user, status in ((self.manager, 404), (self.boss, 200)):
            response = self.client.post(
                f"/api/manage/requests/{request.pk}/approve",
                body,
                content_type="application/json",
                **auth_headers(user),
            )
            self.assertEqual(response.status_code, status)
        self.assertEqual(
            self.program.amounts.order_by("-id").first().srp_value, 55_000_000
        )

    def test_killmails_of_this_ship_count(self):
        self.loss(1)
        self.loss(2, ship=OXYGEN)
        self.refused(
            "bring evidence",
            "change_srp_amount",
            **self.ask(55_000_000, "killmail 2"),
        )
        preview = self.preview(
            "change_srp_amount",
            **self.ask(70_000_000, f"killmail 1, price {HURRICANE}"),
        )
        self.assertIn("40%", preview["warning"])
        self.assertEqual(
            preview["evidence"][0]["url"], "https://zkillboard.com/kill/1/"
        )

    def test_this_weeks_amounts_count_together(self):
        self.amount(70_000_000, days=1)  # 40%
        self.refused(
            "price drift", "change_srp_amount", **self.ask(80_000_000)
        )

    def test_a_ship_without_an_amount_stays_on_the_site(self):
        self.program.amounts.all().delete()
        self.refused("price step", "change_srp_amount", **self.ask(50))

    def test_who_pays_claims_cannot_set_amounts(self):
        line = User.objects.get(username="pilot")
        reply = self.call_tool(
            self.token(line), "change_srp_amount", self.ask(55_000_000)
        ).json()
        self.assertIn("error", reply)


class RulesListTest(SettingCase):
    def test_get_rules_says_the_limits_and_the_mode(self):
        data, _ = self.result("get_rules")
        self.assertEqual(
            data["tools"]["change_freight"]["route"]["mode"],
            rules.NEEDS_APPROVAL,
        )
        self.assertNotIn("change_srp_amount", data["tools"])
        AgentPilotSettings.objects.update(price_step_most=30)
        data, _ = self.result("get_rules")
        self.assertIn("30", data["limits"]["price_step_percent"])
        self.refused("price step", "change_freight", **self.rate(420))
