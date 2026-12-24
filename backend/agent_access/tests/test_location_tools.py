"""The site's list of places to dock, for assistants (#3850): pilots
suggest, chiefs decide, and no tool decides on what an assistant sent."""

from unittest import mock

from agent_access.models import AgentChange
from agent_access.tests.test_change_tools import ChangeCase
from agent_access.tests.test_structure_tools import AMAMAKE, _system
from eveonline.models import EveAlliance, EveLocation
from freight.models import EveFreightRoute
from groups.helpers.feature_access import clear_feature_cache
from structures.locations import Match
from structures.models import LocationSubmission, LocationTaxRequest

TATARA = 35836
PLACE = 1_050_000_000_001
NEW = 1_050_000_000_002
PASTE = "Amamake - New Home\n0 m"


class PlaceCase(ChangeCase):
    """`self.pilot` is a member; `self.chief` leads the Freighters."""

    def setUp(self):
        super().setUp()
        _system(AMAMAKE, "Amamake")
        self.chief = self.member("chief")
        self.freighters(chief=self.chief)
        clear_feature_cache()
        self.place = self.location(PLACE, "Amamake - Refinery")
        found = mock.patch(
            "structures.locations.find_structure",
            return_value=Match(
                status="found",
                location_id=NEW,
                source="search",
                name="Amamake - New Home",
                solar_system_name="Amamake",
                type_id=TATARA,
            ),
        )
        self.find = found.start()
        self.addCleanup(found.stop)

    @staticmethod
    def location(location_id, name, **fields):
        return EveLocation.objects.create(
            **{
                "location_id": location_id,
                "location_name": name,
                "short_name": name[:32],
                "solar_system_id": AMAMAKE,
                "solar_system_name": "Amamake",
                "is_structure": True,
                "type_id": TATARA,
                "audience": EveLocation.AUDIENCE_PUBLIC,
                **fields,
            }
        )

    def as_chief(self):
        self.key = self.token(self.chief)

    def submission(self, **fields):
        return LocationSubmission.objects.create(
            **{
                "name": "Amamake - New Home",
                "location_id": NEW,
                "solar_system_name": "Amamake",
                "type_id": TATARA,
                "submitted_by": self.member("friend"),
                **fields,
            }
        )


class SuggestTest(PlaceCase):
    def structure(self, **fields):
        return {
            "action": "structure",
            "paste": PASTE,
            "seen_by": "alliance",
            **fields,
        }

    def test_a_structure_waits_for_a_chief(self):
        self.change(
            "suggest_location", **self.structure(good_for="clones, Industry")
        )
        sent = LocationSubmission.objects.get()
        self.assertEqual(
            (sent.location_id, sent.audience, sent.good_for, sent.status),
            (NEW, "alliance", ["clones", "industry"], "pending"),
        )
        self.assertEqual(sent.submitted_by, self.pilot)
        self.assertFalse(EveLocation.objects.filter(location_id=NEW).exists())

    def test_who_sees_it_must_be_said(self):
        args = self.structure()
        args.pop("seen_by")
        self.refused("a value that fits", "suggest_location", **args)

    def test_one_on_the_list_or_waiting_is_refused(self):
        for status in ("listed", "pending"):
            with self.subTest(status=status):
                self.find.return_value = Match(status=status, name="x")
                self.refused(
                    "the site said no", "suggest_location", **self.structure()
                )
        self.assertFalse(LocationSubmission.objects.exists())

    def test_one_without_an_id_says_so(self):
        self.find.return_value = Match(status="none", name="x")
        preview = self.preview("suggest_location", **self.structure())
        self.assertIn("didn't find its ID", preview["effect"])

    def test_fees_are_percent_and_change_nothing_yet(self):
        with mock.patch(
            "structures.tax_requests.takes_requests", return_value=True
        ):
            self.change(
                "suggest_location",
                action="fees",
                location_id=PLACE,
                facility_tax=0.75,
                system_cost_bonus=-25,
            )
        sent = LocationTaxRequest.objects.get()
        self.assertEqual(
            (sent.facility_tax, sent.system_cost_bonus, sent.reprocessing_tax),
            (0.0075, -0.25, None),
        )
        self.place.refresh_from_db()
        self.assertIsNone(self.place.industry_facility_tax)

    def test_fees_of_a_place_the_pilot_cant_see(self):
        self.location(
            NEW, "Amamake - Hidden", audience=EveLocation.AUDIENCE_GROUPS
        )
        hidden, none = (
            self.refused(
                "the site said no",
                "suggest_location",
                action="fees",
                location_id=pk,
                facility_tax=1,
            )
            for pk in (NEW, 777)
        )
        self.assertEqual(hidden, none)


class DecideTest(PlaceCase):
    def setUp(self):
        super().setUp()
        self.as_chief()

    def test_a_chief_approves_a_pilots_suggestion(self):
        sent = self.submission()
        self.change(
            "decide_location",
            action="approve_structure",
            suggestion_id=sent.pk,
        )
        self.assertTrue(EveLocation.objects.filter(location_id=NEW).exists())
        sent.refresh_from_db()
        self.assertEqual(sent.decided_by, self.chief)

    def test_a_chief_declines_with_a_reason(self):
        sent = self.submission()
        self.change(
            "decide_location",
            action="decline_structure",
            suggestion_id=sent.pk,
            why_declined="We can't dock there",
        )
        sent.refresh_from_db()
        self.assertEqual(
            (sent.status, sent.decline_reason),
            ("declined", "We can't dock there"),
        )

    def test_a_decision_is_made_once(self):
        sent = self.submission(status="declined")
        self.refused(
            "the site said no",
            "decide_location",
            action="approve_structure",
            suggestion_id=sent.pk,
        )

    def test_what_cant_be_approved_is_refused_in_the_preview(self):
        self.location(NEW, "Amamake - New Home")
        retired = self.location(777, "Amamake - Gone")
        fees = LocationTaxRequest.objects.create(
            location=retired, facility_tax=0.02, submitted_by=self.pilot
        )
        retired.delete()
        for action, sent in (
            ("approve_structure", self.submission()),
            ("approve_structure", self.no_id()),
            ("approve_fees", fees),
        ):
            with self.subTest(sent=sent):
                self.refused(
                    "the site said no",
                    "decide_location",
                    action=action,
                    suggestion_id=sent.pk,
                )
                sent.refresh_from_db()
                self.assertEqual(sent.status, "pending")

    @staticmethod
    def no_id():
        return LocationSubmission.objects.create(
            name="Amamake - No Id", solar_system_name="Amamake"
        )

    def test_fees(self):
        for action, tax in (("decline_fees", None), ("approve_fees", 0.02)):
            sent = LocationTaxRequest.objects.create(
                location=self.place,
                facility_tax=0.02,
                submitted_by=self.pilot,
            )
            self.change(
                "decide_location", action=action, suggestion_id=sent.pk
            )
            self.place.refresh_from_db()
            self.assertEqual(self.place.industry_facility_tax, tax)

    def test_no_tool_decides_on_what_an_assistant_sent(self):
        self.key = self.token(self.pilot)
        self.change(
            "suggest_location",
            action="structure",
            paste=PASTE,
            seen_by="public",
        )
        self.as_chief()
        sent = LocationSubmission.objects.get()
        for action in ("approve_structure", "decline_structure"):
            with self.subTest(action=action):
                text = self.refused(
                    "the site said no",
                    "decide_location",
                    action=action,
                    suggestion_id=sent.pk,
                )
                self.assertIn("a person decides", text)

    def test_the_suggestions_are_for_the_chiefs_only(self):
        sent = self.submission()
        page = self.data(self.key, "list_structures", section="suggestions")
        self.assertEqual([s["id"] for s in page["submissions"]], [sent.pk])
        self.error(
            self.token(self.pilot), "list_structures", section="suggestions"
        )


class ChangePlaceTest(PlaceCase):
    def setUp(self):
        super().setUp()
        self.as_chief()

    def edit(self, action, **args):
        done = self.change(
            "change_location", location_id=PLACE, action=action, **args
        )
        self.place = EveLocation.all_objects.get(pk=self.place.pk)
        return done

    def test_details_keep_what_is_left_out(self):
        self.edit(
            "details",
            short_name="Home",
            good_for="clones",
            reinforce_hour=0,
            about_it="Two lines\nof text",
        )
        self.edit("details", good_for="none")
        self.assertEqual(
            (
                self.place.short_name,
                self.place.good_for,
                self.place.reinforce_hour,
                self.place.description,
            ),
            ("Home", [], 0, "Two lines\nof text"),
        )

    def test_who_docks(self):
        EveAlliance.objects.create(
            alliance_id=99000009, name="Good Friends", ticker="GOOD"
        )
        self.assertEqual(self.edit("docking", who_docks="good")["now"], "GOOD")
        self.edit("docking", who_docks="anyone")
        self.assertEqual(self.place.dock_access, [])
        for wrong in ("Nobody Known", " , "):
            self.refused(
                "a value that fits",
                "change_location",
                location_id=PLACE,
                action="docking",
                who_docks=wrong,
            )

    def test_turning_freight_off_says_which_routes_close(self):
        self.place.freight_active = True
        self.place.save()
        other = self.location(NEW, "Amamake - Other", freight_active=True)
        route = EveFreightRoute.objects.create(
            origin_location=self.place,
            destination_location=other,
            active=True,
        )
        preview = self.preview(
            "change_location",
            location_id=PLACE,
            action="turn_off",
            use="freight",
        )
        self.assertIn("1 freight route", preview["effect"])
        self.edit("turn_off", use="freight")
        route.refresh_from_db()
        self.assertFalse(route.active)
        self.assertEqual(
            AgentChange.objects.get(status="saved").old["routes"], [route.pk]
        )

    def test_only_one_deployment(self):
        self.location(NEW, "Amamake - Other", deployment_active=True)
        self.refused(
            "the site said no",
            "change_location",
            location_id=PLACE,
            action="turn_on",
            use="deployment",
        )

    def test_retire(self):
        self.edit("retire", why_retired="It blew up")
        self.assertFalse(
            EveLocation.objects.filter(location_id=PLACE).exists()
        )

    def test_what_the_site_wont_retire(self):
        for flag in ("market_active", "staging_active", "price_baseline"):
            with self.subTest(flag=flag):
                EveLocation.objects.filter(pk=PLACE).update(
                    **{
                        "market_active": False,
                        "staging_active": False,
                        "price_baseline": False,
                        flag: True,
                    }
                )
                self.refused(
                    "the site said no",
                    "change_location",
                    location_id=PLACE,
                    action="retire",
                    why_retired=f"Try {flag}",
                )
