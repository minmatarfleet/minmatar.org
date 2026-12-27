"""Market tracking for assistants (#3850): what a hub keeps in stock, read
and changed as the site does."""

from unittest import mock

from django.core.cache import cache

from agent_access import market_tools
from agent_access.models import AgentChange, AgentPilotCall
from agent_access.tests.test_affiliation_tools import AffiliationCase
from agent_access.tests.test_change_tools import ChangeCase
from audit.models import AuditEntry
from buyback.tests.helpers import ensure_type
from eveonline.models import EveLocation
from fittings.models import EveDoctrine, EveFitting
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from market.models import (
    EveMarketContractExpectation,
    EveMarketFittingExpectation,
    EveMarketItemExpectation,
)

TOOL = "change_market_tracking"
HUB = 1022167642188


class TrackingCase(ChangeCase):
    """`self.pilot` is in the Market group."""

    def setUp(self):
        super().setUp()
        AffiliationCase.join(self.pilot, "supply.market")
        SyncCommand().handle()
        clear_feature_cache()
        self.hub = EveLocation.objects.create(
            location_id=HUB,
            location_name="Amamake Hub",
            short_name="AMA",
            solar_system_id=1,
            solar_system_name="Amamake",
            market_active=True,
        )
        self.doctrine = EveDoctrine.objects.create(
            name="Test Doctrine", type="strategic", description="d"
        )
        # In a doctrine, so the site offers them for contracts.
        self.rifter = self.fit("Rifter")
        self.slasher = self.fit("Slasher")
        # In none, so the site offers them for the market.
        self.burst = self.loose_fit("Burst")
        self.probe = self.loose_fit("Probe")

    def loose_fit(self, name):
        return EveFitting.objects.create(
            name=name,
            ship_id=587,
            description="",
            eft_format=f"[Rifter, {name}]\n",
        )

    def keep(self, model, *fits):
        for fit in fits:
            model.objects.create(location=self.hub, fitting=fit)

    def tracked(self, model):
        return set(
            model.objects.filter(location=self.hub).values_list(
                "fitting_id", flat=True
            )
        )

    def args(self, kind="contracts", track=(), untrack=()):
        return {
            "location_id": HUB,
            "list": kind,
            "track": ", ".join(str(f.pk) for f in track),
            "untrack": ", ".join(str(f.pk) for f in untrack),
        }

    def section(self, name, **args):
        return self.data(
            self.key, "get_market", section=name, location_id=HUB, **args
        )

    @staticmethod
    def names(rows):
        return [row["fitting_name"] for row in rows]


class ReadTrackingTest(TrackingCase):
    def test_tracked_and_not_tracked_fits_by_list(self):
        self.keep(EveMarketContractExpectation, self.rifter)
        self.keep(EveMarketFittingExpectation, self.burst)

        tracked = self.section("tracked")
        self.assertEqual(
            tracked["contracts"],
            [
                {
                    "fitting_id": self.rifter.pk,
                    "fitting_name": "Rifter",
                    "current": 0,
                    "quantity": 1,
                }
            ],
        )
        self.assertEqual(
            tracked["market"],
            [{"fitting_id": self.burst.pk, "fitting_name": "Burst"}],
        )
        self.assertEqual(tracked["items"], [])

        rest = self.section("not_tracked")
        self.assertIn("Slasher", self.names(rest["contracts"]))
        self.assertNotIn("Rifter", self.names(rest["contracts"]))
        self.assertIn("Probe", self.names(rest["market"]))
        self.assertNotIn("Burst", self.names(rest["market"]))

    def test_what_to_bring_to_our_staging_and_to_the_deployment(self):
        """The tool takes the same two markets as the site."""
        EveLocation.objects.filter(pk=HUB).update(staging_active=True)
        EveLocation.objects.create(
            location_id=50,
            location_name="Assah VI",
            short_name="Assah",
            solar_system_id=3,
            solar_system_name="Assah",
            deployment_active=True,
            market_active=True,
        )
        cache.clear()
        for args, system in (
            ({}, "Amamake"),
            ({"market": "staging"}, "Amamake"),
            ({"market": "deployment"}, "Assah"),
        ):
            for section in ("to_bring", "fits_to_bring"):
                with self.subTest(section=section, **args):
                    found = self.data(
                        self.key, "get_market", section=section, **args
                    )
                    self.assertEqual(found["location_name"], system)

    def test_a_pilot_outside_the_market_group_reads_neither(self):
        key = self.token(self.member("line"))
        for section in ("tracked", "not_tracked"):
            with self.subTest(section=section):
                self.assertIn(
                    "Market management permission required",
                    self.error(
                        key, "get_market", section=section, location_id=HUB
                    ),
                )


class ChangeTrackingTest(TrackingCase):
    def test_many_fits_change_in_one_call(self):
        self.keep(EveMarketContractExpectation, self.rifter, self.burst)
        args = self.args(
            track=[self.slasher], untrack=[self.rifter, self.burst]
        )

        preview = self.preview(TOOL, **args)
        self.assertEqual(self.names(preview["adds"]), ["Slasher"])
        self.assertEqual(
            sorted(self.names(preview["removes"])), ["Burst", "Rifter"]
        )
        self.assertNotIn("check_first", preview)
        self.assertEqual(
            self.tracked(EveMarketContractExpectation),
            {self.rifter.pk, self.burst.pk},
        )

        self.change(TOOL, **args)
        self.assertEqual(
            self.tracked(EveMarketContractExpectation), {self.slasher.pk}
        )
        self.assertEqual(self.tracked(EveMarketFittingExpectation), set())
        # Three rows under Admin, Changes, each with the site's own Undo.
        self.assertEqual(AuditEntry.objects.filter(user=self.pilot).count(), 3)
        self.assertEqual(
            AgentChange.objects.get(status="saved").old,
            {"tracked": sorted([self.rifter.pk, self.burst.pk])},
        )

    def test_how_many_to_keep_is_set_changed_and_kept(self):
        def amounts():
            return dict(
                EveMarketContractExpectation.objects.values_list(
                    "fitting_id", "quantity"
                )
            )

        self.keep(EveMarketContractExpectation, self.rifter)
        args = {
            **self.args(),
            "track": f"{self.rifter.pk}:45, {self.slasher.pk}:5",
        }
        preview = self.preview(TOOL, **args)
        self.assertEqual(preview["changes"][0]["keep"], 45)
        self.assertEqual(preview["adds"][0]["keep"], 5)
        self.change(TOOL, **args)
        self.assertEqual(amounts(), {self.rifter.pk: 45, self.slasher.pk: 5})
        rows = self.section("tracked")["contracts"]
        self.assertEqual({row["quantity"] for row in rows}, {45, 5})

        # An id alone keeps the amount that is set.
        self.refused(
            "nothing to change", TOOL, **self.args(track=[self.rifter])
        )
        self.assertEqual(amounts()[self.rifter.pk], 45)

    def test_an_amount_that_moved_since_the_preview_is_refused(self):
        self.keep(EveMarketContractExpectation, self.rifter)
        args = {**self.args(), "track": f"{self.rifter.pk}:45"}
        confirmed = self.confirmed(self.preview(TOOL, **args))
        EveMarketContractExpectation.objects.update(quantity=10)
        self.refused("know the current value", TOOL, **args, **confirmed)
        self.assertEqual(
            EveMarketContractExpectation.objects.get().quantity, 10
        )

    def test_items_are_tracked_by_type_id_with_amounts(self):
        group = {
            "group_id": 916,
            "group_name": "Supplies",
            "category_id": 8,
            "category_name": "Charge",
        }
        paste = ensure_type(type_id=28668, name="Nanite Repair Paste", **group)
        ozone = ensure_type(type_id=16273, name="Liquid Ozone", **group)

        def amounts():
            return dict(
                EveMarketItemExpectation.objects.filter(
                    location=self.hub
                ).values_list("item_id", "quantity")
            )

        args = {**self.args("items"), "track": f"{paste.id}:60000, {ozone.id}"}
        preview = self.preview(TOOL, **args)
        self.assertIn(
            {
                "type_id": paste.id,
                "item_name": "Nanite Repair Paste",
                "keep": 60000,
            },
            preview["adds"],
        )
        self.assertEqual(amounts(), {})
        self.change(TOOL, **args)
        self.assertEqual(amounts(), {paste.id: 60000, ozone.id: 1})

        self.change(
            TOOL,
            **{
                **self.args("items"),
                "track": f"{ozone.id}:500000",
                "untrack": str(paste.id),
            },
        )
        self.assertEqual(amounts(), {ozone.id: 500000})
        # Two added, one amount changed, one removed: each can be undone.
        self.assertEqual(AuditEntry.objects.filter(user=self.pilot).count(), 4)

        # Going back to one says so in the preview.
        preview = self.preview(
            TOOL, **{**self.args("items"), "track": f"{ozone.id}:1"}
        )
        self.assertEqual(preview["changes"][0]["keep"], 1)

    def test_market_tracking_is_its_own_list(self):
        self.change(TOOL, **self.args("market", [self.burst, self.probe]))
        self.assertEqual(
            self.tracked(EveMarketFittingExpectation),
            {self.burst.pk, self.probe.pk},
        )
        self.assertEqual(self.tracked(EveMarketContractExpectation), set())

    def test_one_refusal_saves_none(self):
        args = self.args("market", [self.burst, self.probe])
        confirmed = self.confirmed(self.preview(TOOL, **args))
        real = market_tools.site_calls.call
        calls = []

        def second_fails(user, function, **values):
            calls.append(values)
            if len(calls) == 2:
                raise market_tools.site_calls.SiteRefused("No longer there")
            return real(user, function, **values)

        with mock.patch.object(market_tools.site_calls, "call", second_fails):
            self.refused("the site said no", TOOL, **args, **confirmed)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.tracked(EveMarketFittingExpectation), set())
        self.assertEqual(AuditEntry.objects.count(), 0)

    def test_what_is_already_so_is_left_alone(self):
        self.keep(EveMarketContractExpectation, self.rifter)
        preview = self.preview(
            TOOL, **self.args(track=[self.rifter, self.slasher])
        )
        self.assertEqual(self.names(preview["already_so"]), ["Rifter"])
        self.assertEqual(self.names(preview["adds"]), ["Slasher"])
        self.refused(
            "nothing to change",
            TOOL,
            **self.args(track=[self.rifter], untrack=[self.slasher]),
        )

    def test_tracking_that_moved_since_the_preview_is_refused(self):
        args = self.args(track=[self.rifter, self.slasher])
        confirmed = self.confirmed(self.preview(TOOL, **args))
        self.keep(EveMarketContractExpectation, self.rifter)
        self.refused("know the current value", TOOL, **args, **confirmed)
        self.assertEqual(
            self.tracked(EveMarketContractExpectation), {self.rifter.pk}
        )

    def test_a_fit_the_site_does_not_offer_is_pointed_out(self):
        for kind, fit in (("contracts", self.burst), ("market", self.rifter)):
            with self.subTest(kind=kind):
                preview = self.preview(TOOL, **self.args(kind, [fit]))
                self.assertEqual(
                    self.names(preview["check_first"]["fits"]), [fit.name]
                )

    def test_a_retired_fit_can_only_stop(self):
        self.keep(EveMarketFittingExpectation, self.burst)
        self.burst.delete()
        self.assertEqual(
            self.names(self.section("tracked")["market"]), ["Burst"]
        )
        self.change(TOOL, **self.args("market", untrack=[self.burst]))
        self.assertIn(
            "Retired",
            self.refused(
                "a value that fits", TOOL, **self.args("market", [self.burst])
            ),
        )

    def test_arguments_that_do_not_fit(self):
        many = ",".join(str(i) for i in range(1, 52))
        for change, words in (
            ({}, "no ids"),
            ({"track": "Rifter"}, "Rifter"),
            ({"track": "987654"}, "987654"),
            ({"track": "9" * 30}, "9" * 30),
            ({"track": many}, "51 ids"),
            (
                {
                    "track": str(self.rifter.pk),
                    "untrack": str(self.rifter.pk),
                },
                "both",
            ),
            ({"track": f"{self.rifter.pk}:0"}, "An amount is 1 to"),
            ({"track": f"{self.rifter.pk}:x"}, "or 12:45"),
            (
                {"track": f"{self.rifter.pk}:2, {self.rifter.pk}:3"},
                "two amounts",
            ),
            ({"untrack": f"{self.rifter.pk}:2"}, "without an amount"),
            (
                {"list": "market", "track": f"{self.burst.pk}:2"},
                "no amounts",
            ),
            ({"list": "items", "track": "987654"}, "No item has"),
            ({"location_id": 5, "track": str(self.rifter.pk)}, "no hub"),
        ):
            with self.subTest(change=change):
                # Three alike would pause the tool.
                AgentPilotCall.objects.all().delete()
                text = self.refused(
                    "a value that fits",
                    TOOL,
                    **{"location_id": HUB, "list": "contracts", **change},
                )
                self.assertIn(words, text)

    def test_only_the_market_group_is_offered_it(self):
        self.assertIn(TOOL, self.tool_names(self.key))
        self.assertNotIn(
            TOOL, self.tool_names(self.token(self.member("line")))
        )
