"""Admin › Changes: every settings save is listed, and can be put back."""

from datetime import timedelta
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from app.testing import auth_headers
from applications.models import CorporationRequirement
from applications.requirements.rules import MAX_RULES_PER_CORPORATION
from audit.helpers import record_change
from audit.models import AuditEntry
from buyback.models import BuybackAcceptedItem, EveBuybackSettings
from campaigns.tests.helpers import make_campaign
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCorporation,
    EveLocation,
    EvePlayer,
    FwPayoutEventCode,
)
from eveuniverse.models import EveCategory, EveGroup, EveType
from freight.models import FreightChangeLog, FreightSettings
from groups.helpers.feature_access import FEATURE_DEFINITIONS
from help_tickets.models import HelpRequestCategory
from industry.models import IndustryLoyaltyPoint, IndustryManageAudit
from manage_hub.changes import (
    MOVED,
    NOT_YOURS,
    SETTINGS,
    UNDONE,
    removed,
    saving,
)
from manage_hub.screens import SCREENS, save_feature
from manage_hub.settings_list import CORPORATION, TRIBE_GROUP
from manage_hub.tests import ManageApiTestCase
from market.models import EveMarketItemExpectation
from posts.models import EveTag
from srp.models import ShipReimbursementProgram
from surveys.models import SurveyCampaign
from tribes.models import Tribe, TribeGroup, TribeGroupChief


class ChangesTestCase(ManageApiTestCase):
    def changes(self, user=None, query=""):
        return self.get(f"/changes{query}", user or self.root).json()[
            "changes"
        ]

    def undo(self, change_id, user=None):
        return self.client.post(
            f"/api/manage/changes/{change_id}/undo",
            **auth_headers(user or self.root),
        )

    def patch(self, path, body, user=None):
        return self.client.patch(
            f"/api{path}",
            body,
            content_type="application/json",
            **auth_headers(user or self.root),
        )

    def test_mentor_changes_are_filed_under_mentors(self):
        for model in ("MentorClass", "MentorProfile"):
            with self.subTest(model=model):
                self.assertEqual(
                    "mentors", SETTINGS[f"learning.{model}"].screen
                )

    def ship(self):
        category = EveCategory.objects.create(
            id=6, name="Ship", published=True
        )
        group = EveGroup.objects.create(
            id=832, name="Logistics", eve_category=category, published=True
        )
        return EveType.objects.create(
            id=11987, name="Guardian", eve_group=group, published=True
        )

    # --- What is logged ---

    def test_a_save_is_listed_with_its_old_and_new_value(self):
        EveBuybackSettings.load()
        response = self.patch(
            "/buyback/manage/settings", {"surplus_jita_buy": 0.6}
        )
        self.assertEqual(200, response.status_code)
        [row] = self.changes()
        self.assertEqual("buyback", row["screen"])
        self.assertEqual("Buyback", row["title"])
        self.assertEqual("surplus jita buy", row["changes"][0]["label"])
        self.assertEqual(0.6, row["changes"][0]["new"])
        self.assertNotEqual(0.6, row["changes"][0]["old"])
        self.assertTrue(row["can_undo"])

    def test_a_save_that_changes_nothing_is_not_listed(self):
        settings = EveBuybackSettings.load()
        with saving(self.root, settings):
            settings.save()
        self.assertEqual([], self.changes())

    def test_a_refused_save_leaves_no_line(self):
        settings = EveBuybackSettings.load()
        with self.assertRaises(ValueError):
            with saving(self.root, settings):
                settings.active = not settings.active
                settings.save()
                raise ValueError
        self.assertEqual([], self.changes())
        active = settings.active
        settings.refresh_from_db()
        self.assertNotEqual(active, settings.active)

    def test_a_line_without_old_values_has_no_undo(self):
        record_change(self.root, "Reddit: approved a post", screen="reddit")
        [row] = self.changes()
        self.assertEqual("Reddit: approved a post", row["summary"])
        self.assertFalse(row["can_undo"])

    def test_other_audit_entries_stay_out(self):
        record_change(self.root, "Something else")
        self.assertEqual([], self.changes())

    def test_pages_are_30_long(self):
        for number in range(31):
            record_change(self.root, f"Change {number}", screen="media")
        first = self.get("/changes", self.root).json()
        self.assertEqual(30, len(first["changes"]))
        rest = self.get(
            f"/changes?before={first['next_before']}", self.root
        ).json()
        self.assertEqual(
            ["Change 0"], [row["summary"] for row in rest["changes"]]
        )
        self.assertIsNone(rest["next_before"])

    # --- Undo ---

    def test_more_changes_take_no_more_queries(self):
        settings = EveBuybackSettings.load()

        few = 0

        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.changes()
            return len(captured)

        for number in range(12):
            settings.surplus_jita_buy = 0.1 + number / 100
            with saving(self.root, settings):
                settings.save()
            if number == 1:
                self.undo(self.changes()[0]["id"])
                few = queries()
        self.assertGreater(len(self.changes()), 12)
        self.assertEqual(few, queries())

    def test_undo_puts_the_old_value_back_and_adds_its_own_line(self):
        old = EveBuybackSettings.load().surplus_jita_buy
        self.patch("/buyback/manage/settings", {"surplus_jita_buy": 0.6})
        [row] = self.changes()
        self.assertEqual(200, self.undo(row["id"]).status_code)
        self.assertEqual(old, EveBuybackSettings.load().surplus_jita_buy)
        undo, first = self.changes()
        self.assertEqual(old, undo["changes"][0]["new"])
        self.assertTrue(first["undone"])
        self.assertFalse(first["can_undo"])
        # The undo is a change like any other.
        self.assertEqual(200, self.undo(undo["id"]).status_code)
        self.assertEqual(0.6, EveBuybackSettings.load().surplus_jita_buy)

    def test_a_second_undo_is_refused(self):
        self.patch("/buyback/manage/settings", {"surplus_jita_buy": 0.6})
        [row] = self.changes()
        self.undo(row["id"])
        response = self.undo(row["id"])
        self.assertEqual(409, response.status_code)
        self.assertEqual(UNDONE, response.json()["detail"])

    def test_a_value_that_moved_since_is_left_alone(self):
        self.patch("/buyback/manage/settings", {"surplus_jita_buy": 0.6})
        [row] = self.changes()
        self.patch("/buyback/manage/settings", {"surplus_jita_buy": 0.65})
        response = self.undo(row["id"])
        self.assertEqual(409, response.status_code)
        self.assertEqual(MOVED, response.json()["detail"])
        self.assertEqual(0.65, EveBuybackSettings.load().surplus_jita_buy)
        self.assertEqual(2, len(self.changes()))

    def test_undo_of_another_field_since_keeps_that_one(self):
        self.patch("/buyback/manage/settings", {"surplus_jita_buy": 0.6})
        [row] = self.changes()
        self.patch("/buyback/manage/settings", {"demand_jita_buy": 0.77})
        self.assertEqual(200, self.undo(row["id"]).status_code)
        self.assertEqual(0.77, EveBuybackSettings.load().demand_jita_buy)

    def test_undo_of_buyback_stations_and_coordinators(self):
        settings = EveBuybackSettings.load()
        settings.extra_locations.clear()
        settings.coordinators.clear()
        places = [
            EveLocation.objects.create(
                location_id=number,
                location_name=f"Station {number}",
                solar_system_id=number,
                solar_system_name="Somewhere",
            )
            for number in (71, 72)
        ]
        settings.location = places[0]
        settings.save()
        settings.extra_locations.add(places[1])
        settings.coordinators.add(self.user)
        self.patch("/buyback/manage/settings", {"location_id": 72})
        self.patch(
            "/buyback/manage/settings",
            {"remove_coordinator_user_id": self.user.pk},
        )
        removed_row, swapped = self.changes()
        self.assertEqual(200, self.undo(removed_row["id"]).status_code)
        self.assertEqual(200, self.undo(swapped["id"]).status_code)
        settings = EveBuybackSettings.load()
        self.assertEqual([self.user], list(settings.coordinators.all()))
        self.assertEqual(places, settings.accepted_locations())

    def test_undo_keeps_one_main_buyback_station(self):
        settings = EveBuybackSettings.load()
        settings.location = None
        settings.save()
        settings.extra_locations.clear()
        for number in (71, 72):
            EveLocation.objects.create(
                location_id=number,
                location_name=f"Station {number}",
                solar_system_id=number,
                solar_system_name="Somewhere",
            )
        path = "/buyback/manage/settings"
        self.patch(path, {"add_location_id": 71})
        self.patch(path, {"add_location_id": 72})
        first = self.changes()[-1]
        self.assertEqual(409, self.undo(first["id"]).status_code)
        self.patch(path, {"remove_location_id": 72})
        removed_row = self.changes()[0]
        self.patch(path, {"add_location_id": 72})
        self.patch(path, {"location_id": 72})
        self.patch(path, {"remove_location_id": 71})
        self.assertEqual(409, self.undo(removed_row["id"]).status_code)
        settings = EveBuybackSettings.load()
        self.assertEqual(72, settings.location_id)
        self.assertFalse(settings.extra_locations.exists())

    def test_undo_of_a_removed_row_brings_it_back(self):
        ship = self.ship()
        item = BuybackAcceptedItem.objects.create(
            eve_type=ship, category="ore"
        )
        removed(self.root, item)
        item.delete()
        [row] = self.changes()
        self.assertEqual(200, self.undo(row["id"]).status_code)
        self.assertEqual(
            "ore", BuybackAcceptedItem.objects.get(eve_type=ship).category
        )
        # Undoing that removes it again.
        self.assertEqual(200, self.undo(self.changes()[0]["id"]).status_code)
        self.assertFalse(BuybackAcceptedItem.objects.exists())

    def test_undo_of_a_removed_row_that_was_added_again_is_refused(self):
        ship = self.ship()
        item = BuybackAcceptedItem.objects.create(
            eve_type=ship, category="ore"
        )
        removed(self.root, item)
        item.delete()
        BuybackAcceptedItem.objects.create(eve_type=ship, category="ore")
        response = self.undo(self.changes()[0]["id"])
        self.assertEqual(409, response.status_code)
        self.assertEqual(1, BuybackAcceptedItem.objects.count())

    def place(self, location_id=60000001, **fields):
        return EveLocation.objects.create(
            location_id=location_id,
            location_name=f"Amamake {location_id}",
            short_name=f"Amamake {location_id}",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            **fields,
        )

    def test_undo_never_stocks_the_same_thing_twice(self):
        ship, hub = self.ship(), self.place()
        row = EveMarketItemExpectation.objects.create(item=ship, location=hub)
        removed(self.root, row)
        row.delete()
        again = EveMarketItemExpectation.objects.create(
            item=ship, location=hub
        )
        change = self.changes()[0]["id"]
        self.assertEqual(409, self.undo(change).status_code)
        self.assertEqual([again], [*EveMarketItemExpectation.objects.all()])
        again.delete()
        self.assertEqual(200, self.undo(change).status_code)
        self.assertEqual(1, EveMarketItemExpectation.objects.count())

    def test_a_hub_at_a_new_location_is_listed_as_added(self):
        response = self.client.post(
            "/api/market/hubs",
            {
                "location_id": 60000002,
                "location_name": "Amamake II",
                "solar_system_id": 30002537,
                "solar_system_name": "Amamake",
            },
            content_type="application/json",
            **auth_headers(self.root),
        )
        self.assertEqual(200, response.status_code, response.content)
        [row] = self.changes()
        self.assertEqual("added", row["action"])
        self.assertFalse(row["can_undo"])

    def test_undo_of_something_gone_is_refused(self):
        tag = EveTag.objects.create(tag="Newsletter")
        with saving(self.root, tag):
            tag.tag = "News"
            tag.save()
        [row] = self.changes()
        tag.delete()
        self.assertEqual(409, self.undo(row["id"]).status_code)

    def test_srp_amounts_go_back_and_keep_their_history(self):
        program = ShipReimbursementProgram.objects.create(eve_type=self.ship())
        program.amounts.create(srp_value=200_000_000)
        response = self.client.post(
            f"/api/srp/programs/{program.pk}/amount",
            {"srp_value": 220_000_000},
            content_type="application/json",
            **auth_headers(self.root),
        )
        self.assertEqual(200, response.status_code, response.content)
        [row] = self.changes()
        self.assertEqual("SRP, Guardian", row["title"])
        self.assertEqual(200, self.undo(row["id"]).status_code)
        self.assertEqual(
            [200_000_000, 220_000_000, 200_000_000],
            list(
                program.amounts.order_by("id").values_list(
                    "srp_value", flat=True
                )
            ),
        )

    def test_lp_volume_discounts_go_back(self):
        currency = IndustryLoyaltyPoint.objects.first()
        currency.default_isk_per_lp, currency.sell_isk_per_lp = 800, 1000
        currency.save()
        currency.volume_discounts.all().delete()
        currency.volume_discounts.create(from_lp=1_000_000, isk_per_lp=900)
        with saving(self.root, currency):
            currency.volume_discounts.all().delete()
        [row] = self.changes()
        self.assertEqual(200, self.undo(row["id"]).status_code)
        self.assertEqual(
            [(1_000_000, 900)],
            list(
                currency.volume_discounts.values_list("from_lp", "isk_per_lp")
            ),
        )

    def _lp_change(self):
        currency = IndustryLoyaltyPoint.objects.first()
        currency.volume_discounts.all().delete()
        currency.default_isk_per_lp, currency.sell_isk_per_lp = 800, 900
        currency.save()
        with saving(self.root, currency):
            currency.default_isk_per_lp = 850
            currency.save()
        return currency

    def test_lp_staff_who_cannot_save_prices_cannot_undo_them(self):
        currency = self._lp_change()
        self.user.is_staff = True
        self.user.save()
        [row] = self.changes(self.user)
        self.assertEqual("lp_desk", row["screen"])
        self.assertFalse(row["can_undo"])
        response = self.undo(row["id"], self.user)
        self.assertEqual(409, response.status_code)
        self.assertEqual(NOT_YOURS, response.json()["detail"])
        currency.refresh_from_db()
        self.assertEqual(850, currency.default_isk_per_lp)

    def test_undo_asks_the_rule_of_the_save_not_of_the_screen(self):
        """The site's gates can still read the older permissions."""
        EveBuybackSettings.load()
        self.grant(self.user, "buyback.change_evebuybacksettings")
        body = {"surplus_jita_buy": 0.6}
        self.patch("/buyback/manage/settings", body)
        [row] = self.changes(self.user)
        for allowed in (False, True):
            with patch(
                "groups.helpers.feature_access.can_use_feature",
                side_effect=lambda user, code, ok=allowed, **kwargs: ok
                and code == "buyback.manage",
            ):
                [row] = self.changes(self.user)
                self.assertEqual(allowed, row["can_undo"])
                response = self.undo(row["id"], self.user)
                self.assertEqual(200 if allowed else 409, response.status_code)

    def test_every_setting_has_a_rule_for_saving_it(self):
        for key, setting in SETTINGS.items():
            if setting.screen not in (CORPORATION, "assistants"):
                self.assertIn(
                    save_feature(setting.screen), FEATURE_DEFINITIONS, key
                )

    def test_undo_never_sells_lp_for_less_than_we_pay(self):
        currency = IndustryLoyaltyPoint.objects.first()
        currency.volume_discounts.all().delete()
        currency.default_isk_per_lp, currency.sell_isk_per_lp = 800, 900
        currency.save()
        for field, price in (
            ("sell_isk_per_lp", 1200),
            ("default_isk_per_lp", 1000),
        ):
            with saving(self.root, currency):
                setattr(currency, field, price)
                currency.save()
        buy, sell = self.changes()
        response = self.undo(sell["id"])
        self.assertEqual(409, response.status_code)
        self.assertIn("less than we pay", response.json()["detail"])
        currency.refresh_from_db()
        self.assertEqual(1200, currency.sell_isk_per_lp)
        self.assertEqual(200, self.undo(buy["id"]).status_code)
        self.assertEqual(200, self.undo(sell["id"]).status_code)

    def test_freight_keeps_its_own_log_of_an_undo(self):
        FreightSettings.load()
        self.patch("/freight/manage/settings", {"default_expiration_days": 7})
        [row] = self.changes()
        self.assertEqual(200, self.undo(row["id"]).status_code)
        self.assertEqual(2, FreightChangeLog.objects.count())
        latest = FreightChangeLog.objects.first()
        self.assertEqual("default_expiration_days", latest.field)
        self.assertEqual("7", latest.old_value)

    def test_ship_hauling_limits_go_back(self):
        FreightSettings.load()
        self.patch("/freight/manage/ships", {"fee_per_m3": 75})
        [row] = self.changes()
        self.assertEqual("freight_routes", row["screen"])
        self.assertEqual(200, self.undo(row["id"]).status_code)
        self.assertEqual(50, FreightSettings.load().ships_fee_per_m3)

    def test_dates_and_codes_survive_the_round_trip(self):
        code = FwPayoutEventCode.objects.create(event_code=999)
        with saving(self.root, code):
            code.label = "Test site"
            code.confirmed = True
            code.save()
        [row] = self.changes()
        self.assertEqual(200, self.undo(row["id"]).status_code)
        code.refresh_from_db()
        self.assertEqual(("", False), (code.label, code.confirmed))

    def test_opening_a_survey_cannot_be_undone(self):
        survey = SurveyCampaign.objects.create(
            year=2026, quarter=4, title="Q4", status="draft"
        )
        with saving(self.root, survey):
            survey.status = "open"
            survey.save()
        [row] = self.changes()
        self.assertFalse(row["can_undo"])
        self.assertEqual(409, self.undo(row["id"]).status_code)
        survey.refresh_from_db()
        self.assertEqual("open", survey.status)

    # --- Who sees it ---

    def test_signed_out_and_plain_pilots_see_nothing(self):
        record_change(self.root, "Reddit: approved a post", screen="reddit")
        self.assertEqual(
            401, self.client.get("/api/manage/changes").status_code
        )
        self.assertEqual([], self.changes(self.user))

    def test_a_manager_sees_and_undoes_their_own_screens_only(self):
        manager = self.grant(self.user, "campaigns.change_campaign")
        self.patch("/buyback/manage/settings", {"surplus_jita_buy": 0.6})
        record_change(self.root, "A code", screen="payout_codes")
        self.assertEqual(
            ["A code"], [row["summary"] for row in self.changes(manager)]
        )
        hidden = AuditEntry.objects.get(screen="buyback")
        self.assertEqual(404, self.undo(hidden.pk, manager).status_code)
        self.assertEqual(0.6, EveBuybackSettings.load().surplus_jita_buy)

    def test_a_ceo_sees_their_own_corporation(self):
        alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID, name="FL33T"
        )
        ours = EveCorporation.objects.create(
            corporation_id=98000001,
            name="Banshee Squadron",
            ticker="BNSHE",
            alliance=alliance,
        )
        other = EveCorporation.objects.create(
            corporation_id=98000002, name="Other", ticker="OTHER"
        )
        main = EveCharacter.objects.create(
            character_id=90000001,
            character_name="Runa Vell",
            corporation_id=98000001,
            user=self.user,
        )
        EvePlayer.objects.update_or_create(
            user=self.user, defaults={"primary_character": main}
        )
        ours.ceo = main
        ours.save()
        for corporation in (ours, other):
            with saving(self.user, corporation):
                corporation.introduction = "We fly together."
                corporation.save()
        [row] = self.changes(self.user)
        self.assertEqual("Banshee Squadron", row["title"])
        self.assertEqual(CORPORATION, row["screen"])
        self.assertEqual("Runa Vell", row["user_name"])
        self.assertEqual(200, self.undo(row["id"], self.user).status_code)
        ours.refresh_from_db()
        self.assertFalse(ours.introduction)

    def test_a_chief_sees_their_own_group(self):
        tribe = Tribe.objects.create(name="Capitals", slug="capitals")
        groups = [
            TribeGroup.objects.create(tribe=tribe, name=name)
            for name in ("Dreads", "Carriers")
        ]
        TribeGroupChief.objects.create(tribe_group=groups[0], user=self.user)
        for group in groups:
            record_change(
                self.root,
                f"{group.name} rules",
                screen=TRIBE_GROUP,
                tribe_group_id=group.pk,
            )
        self.assertEqual(
            ["Dreads rules"],
            [row["summary"] for row in self.changes(self.user)],
        )

    def test_a_location_the_manager_cannot_see_stays_out(self):
        manager = self.grant(self.user, "industry.change_industryorder")
        places = [
            self.place(60000003, audience=EveLocation.AUDIENCE_PUBLIC),
            self.place(60000004, audience=EveLocation.AUDIENCE_GROUPS),
        ]
        for place in places:
            with saving(self.root, place, kind="delivery"):
                place.short_name = "Moved"
                place.save()
        [row] = self.changes(manager)
        self.assertEqual("Delivery locations, Amamake 60000003", row["title"])
        hidden = AuditEntry.objects.get(target_id=places[1].pk)
        self.assertEqual(404, self.undo(hidden.pk, manager).status_code)
        self.assertEqual(200, self.undo(row["id"], manager).status_code)
        self.assertEqual(3, len(self.changes()))

    def test_undo_never_brings_back_a_name_that_is_taken(self):
        tag = EveTag.objects.create(tag="Recon")
        category = HelpRequestCategory.objects.create(
            code="skills", title="Skills"
        )
        with saving(self.root, tag):
            tag.tag = "Scouting"
            tag.save()
        with saving(self.root, category):
            category.title = "Training"
            category.save()
        EveTag.objects.create(tag="recon")
        HelpRequestCategory.objects.create(code="skills2", title="skills")
        rows = self.changes()
        self.assertEqual(2, len(rows))
        for row in rows:
            response = self.undo(row["id"])
            self.assertEqual(409, response.status_code)
            self.assertIn("already", response.json()["detail"])
        tag.refresh_from_db()
        category.refresh_from_db()
        self.assertEqual("Scouting", tag.tag)
        self.assertEqual("Training", category.title)

    def test_undo_never_ends_a_campaign_before_it_starts(self):
        campaign = make_campaign()
        start, end = campaign.start_at, campaign.end_at
        with saving(self.root, campaign):
            campaign.end_at = end + timedelta(days=20)
            campaign.save()
        with saving(self.root, campaign):
            campaign.start_at = end + timedelta(days=5)
            campaign.save()
        later_start, longer = self.changes()
        self.assertEqual(409, self.undo(longer["id"]).status_code)
        self.assertEqual(200, self.undo(later_start["id"]).status_code)
        self.assertEqual(200, self.undo(longer["id"]).status_code)
        campaign.refresh_from_db()
        self.assertEqual((start, end), (campaign.start_at, campaign.end_at))

    def test_an_undisclosed_campaign_stays_out_for_who_cannot_see_it(self):
        manager = self.grant(self.user, "campaigns.change_campaign")
        campaign = make_campaign(undisclosed=True)
        with saving(self.root, campaign):
            campaign.tagline = "Secret plans"
            campaign.save()
        with patch(
            "groups.helpers.feature_access.can_use_feature", return_value=False
        ):
            self.assertEqual([], self.changes(manager))
        self.assertEqual(1, len(self.changes()))

    def test_undo_never_goes_over_the_number_of_requirements(self):
        corporation = EveCorporation.objects.create(
            corporation_id=98000011, name="Full", ticker="FULL"
        )

        def rule(position):
            return CorporationRequirement.objects.create(
                corporation=corporation,
                kind=CorporationRequirement.KIND_CHARACTER_AGE,
                params={"months": 3},
                position=position,
            )

        first, *_ = [rule(n) for n in range(MAX_RULES_PER_CORPORATION)]
        removed(self.root, first)
        first.delete()
        extra = rule(99)
        [row] = self.changes()
        self.assertEqual(409, self.undo(row["id"]).status_code)
        self.assertEqual(
            MAX_RULES_PER_CORPORATION,
            corporation.recruitment_requirements.count(),
        )
        extra.delete()
        self.assertEqual(200, self.undo(row["id"]).status_code)

    def test_a_delivery_location_added_is_listed_and_keeps_its_own_log(self):
        place = self.place(60000009, audience=EveLocation.AUDIENCE_PUBLIC)
        response = self.client.post(
            "/api/industry/manage/delivery-locations",
            {"location_id": place.pk, "short_name": "Home"},
            content_type="application/json",
            **auth_headers(self.root),
        )
        self.assertEqual(200, response.status_code, response.content)
        [row] = self.changes()
        self.assertEqual("industry_settings", row["screen"])
        self.assertEqual(200, self.undo(row["id"]).status_code)
        place.refresh_from_db()
        self.assertFalse(place.industry_delivery)
        self.assertEqual(
            ["location_deactivated", "location_added"],
            list(
                IndustryManageAudit.objects.order_by("-id").values_list(
                    "action", flat=True
                )
            ),
        )

    def test_only_superusers_undo_what_only_they_may_change(self):
        settings = FreightSettings.load()
        with saving(self.root, settings):
            settings.corporation_id = 98000009
            settings.save()
        entry = AuditEntry.objects.get(screen="freight_routes")
        # The freight chiefs' gate, as the site decides it.
        manager = User.objects.create_user("freighter")
        manager = self.grant(manager, "freight.change_evefreightroute")
        [row] = self.changes(manager)
        self.assertFalse(row["can_undo"])
        self.assertEqual(409, self.undo(entry.pk, manager).status_code)
        self.assertEqual(200, self.undo(entry.pk).status_code)


class SettingsListTestCase(ManageApiTestCase):
    def test_every_setting_names_a_screen_and_real_fields(self):
        screens = {screen.key for screen in SCREENS}
        screens |= {CORPORATION, TRIBE_GROUP}
        for key, setting in SETTINGS.items():
            model = apps.get_model(key.split("#")[0])
            names = {field.name for field in model._meta.concrete_fields}
            with self.subTest(setting=key):
                self.assertIn(setting.screen, screens)
                self.assertLessEqual(
                    set(setting.fields) - set(setting.extras), names
                )
                self.assertLessEqual(setting.kept_fields, set(setting.fields))
                self.assertLessEqual(
                    setting.superuser_fields, set(setting.fields)
                )

    def test_a_removed_row_keeps_every_column_it_needs(self):
        """Undo builds the row from what was kept, so nothing required may
        be missing."""
        for key, setting in SETTINGS.items():
            if not setting.undo_removed:
                continue
            for field in apps.get_model(key)._meta.concrete_fields:
                required = not (
                    field.primary_key
                    or field.has_default()
                    or field.null
                    or field.blank
                )
                with self.subTest(setting=key, field=field.name):
                    self.assertTrue(
                        not required or field.name in setting.fields
                    )
