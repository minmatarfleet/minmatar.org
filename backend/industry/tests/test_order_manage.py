"""Order manager tools: cancel any order, delivery locations, catalog."""

import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveGroup,
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveType,
)

from app.test import TestCase
from app.testing import make_community_member, make_token
from eveonline.models import EveCharacter, EveLocation
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncPilotFeaturesCommand,
)
from groups.models import PilotFeature
from industry.helpers.order_submit import validate_produced_catalog_items
from industry.models import (
    IndustryManageAudit,
    IndustryOrderItem,
    IndustryOrderItemAssignment,
    IndustryProduct,
    Strategy,
)
from industry.test_utils import create_industry_order
from notifications.models import NotificationDelivery
from structures.models import LocationAudienceGroup
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

API = "/api/industry"


class ManageTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.manager = self.user
        tribe = Tribe.objects.create(
            name="Industry", slug="industry", chief=self.manager
        )
        group = TribeGroup.objects.create(
            tribe=tribe, name="Mining", code="industry.mining"
        )
        SyncPilotFeaturesCommand().handle()
        PilotFeature.objects.get(
            code="industry.order.manage"
        ).tribe_groups.set([group])
        # Industry endpoints are for community members (#3679).
        make_community_member(self.manager)
        clear_feature_cache()
        self.owner = User.objects.create_user("owner")
        self.owner_char = EveCharacter.objects.create(
            character_id=777001, character_name="Owner", user=self.owner
        )
        self.claimer = User.objects.create_user("claimer")
        self.claimer_char = EveCharacter.objects.create(
            character_id=777002, character_name="Claimer", user=self.claimer
        )
        self.stranger = User.objects.create_user("stranger")
        category, _ = EveCategory.objects.get_or_create(
            id=1, defaults={"name": "C", "published": True}
        )
        group_row, _ = EveGroup.objects.get_or_create(
            id=1,
            defaults={
                "name": "G",
                "published": True,
                "eve_category": category,
            },
        )
        self.eve_type = EveType.objects.create(
            id=999301, name="Thing", published=True, eve_group=group_row
        )
        self.location = EveLocation.objects.create(
            location_id=1999101,
            location_name="Delivery Keepstar",
            solar_system_id=300101,
            solar_system_name="Sys",
            short_name="DK",
            industry_delivery=True,
        )

    def call(self, method, path, body=None, user=None):
        token = make_token(user) if user else self.token
        kwargs = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
        if body is not None:
            kwargs["data"] = json.dumps(body)
            kwargs["content_type"] = "application/json"
        return getattr(self.client, method)(f"{API}{path}", **kwargs)

    def make_order(self, owner_char=None):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=owner_char or self.owner_char,
            location=self.location,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=2
        )
        IndustryOrderItemAssignment.objects.create(
            order_item=item, character=self.claimer_char, quantity=1
        )
        return order


class CancelOrderTests(ManageTestCase):
    REASON = "Requested hulls are no longer needed."

    def cancel(self, order, reason=None, user=None):
        return self.call(
            "post",
            f"/orders/{order.pk}/cancel",
            {"reason": reason if reason is not None else self.REASON},
            user=user,
        )

    def test_manager_cancels_and_owner_and_claimer_are_told(self):
        order = self.make_order()
        order_id = order.pk
        r = self.cancel(order)
        self.assertEqual(r.status_code, 204, r.content)
        self.assertFalse(type(order).objects.filter(pk=order_id).exists())
        audit = IndustryManageAudit.objects.get()
        self.assertEqual(audit.user, self.manager)
        self.assertEqual(audit.target_id, str(order_id))
        self.assertEqual(audit.reason, self.REASON)
        self.assertEqual(
            sorted(audit.changes["notified_user_ids"]),
            sorted([self.owner.id, self.claimer.id]),
        )

    def test_notifications_go_to_owner_and_claimer_only(self):
        order = self.make_order()
        with patch(
            "notifications.service._web_push_configured", return_value=True
        ), self.captureOnCommitCallbacks(execute=False):
            self.cancel(order)
        rows = NotificationDelivery.objects.filter(
            notification_type="industry.order.cancelled"
        )
        self.assertEqual(
            set(rows.values_list("user_id", flat=True)),
            {self.owner.id, self.claimer.id},
        )
        # Discord and mail are opt-in: only the website channel by default.
        self.assertEqual(set(rows.values_list("channel", flat=True)), {"web"})
        self.assertIn(self.REASON, rows.first().payload["body"])

    def test_non_manager_cannot_cancel(self):
        order = self.make_order()
        r = self.cancel(order, user=self.stranger)
        self.assertEqual(r.status_code, 403)
        self.assertTrue(type(order).objects.filter(pk=order.pk).exists())
        self.assertFalse(IndustryManageAudit.objects.exists())

    def test_owner_without_manage_cannot_use_manager_cancel(self):
        order = self.make_order()
        r = self.cancel(order, user=self.owner)
        self.assertEqual(r.status_code, 403)
        self.assertTrue(type(order).objects.filter(pk=order.pk).exists())

    def test_anonymous_refused(self):
        order = self.make_order()
        r = self.client.post(
            f"{API}/orders/{order.pk}/cancel",
            data=json.dumps({"reason": self.REASON}),
            content_type="application/json",
        )
        self.assertEqual(r.status_code, 401)

    def test_reason_length_enforced(self):
        order = self.make_order()
        self.assertEqual(self.cancel(order, "too short").status_code, 422)
        self.assertEqual(self.cancel(order, "x" * 501).status_code, 422)
        self.assertEqual(self.cancel(order, " " * 12).status_code, 400)
        self.assertTrue(type(order).objects.filter(pk=order.pk).exists())

    def test_missing_order(self):
        r = self.call("post", "/orders/999999/cancel", {"reason": self.REASON})
        self.assertEqual(r.status_code, 404)

    def test_owner_delete_unchanged_and_others_still_refused(self):
        order = self.make_order()
        r = self.call("delete", f"/orders/{order.pk}", user=self.stranger)
        self.assertEqual(r.status_code, 403)
        r = self.call("delete", f"/orders/{order.pk}", user=self.manager)
        self.assertEqual(r.status_code, 403)
        r = self.call("delete", f"/orders/{order.pk}", user=self.owner)
        self.assertEqual(r.status_code, 204)


class DeliveryLocationTests(ManageTestCase):
    def test_list_includes_inactive_location_used_by_an_order(self):
        old = EveLocation.objects.create(
            location_id=1999102,
            location_name="Old Hub",
            solar_system_id=300102,
            solar_system_name="Sys2",
            short_name="OH",
        )
        create_industry_order(
            needed_by=timezone.now().date(),
            character=self.owner_char,
            location=old,
        )
        r = self.call("get", "/manage/delivery-locations")
        self.assertEqual(r.status_code, 200)
        rows = {row["location_id"]: row for row in r.json()}
        self.assertTrue(rows[self.location.pk]["active"])
        self.assertFalse(rows[old.pk]["active"])
        self.assertEqual(rows[old.pk]["order_count"], 1)

    def test_a_manager_never_sees_a_structure_outside_their_audience(self):
        hidden = EveLocation.objects.create(
            location_id=1999109,
            location_name="Secret Keepstar",
            solar_system_id=300109,
            solar_system_name="Sys9",
            short_name="SK",
            industry_delivery=True,
            audience=EveLocation.AUDIENCE_GROUPS,
        )
        r = self.call("get", "/manage/delivery-locations")
        self.assertNotIn(hidden.pk, [row["location_id"] for row in r.json()])
        EveLocation.objects.filter(pk=hidden.pk).update(
            industry_delivery=False
        )
        r = self.call("get", "/manage/delivery-location-candidates?q=secret")
        self.assertEqual(r.json(), [])
        r = self.call(
            "post",
            "/manage/delivery-locations",
            {"location_id": hidden.pk, "short_name": "SK"},
        )
        self.assertEqual(r.status_code, 404, r.content)
        hidden.refresh_from_db()
        self.assertFalse(hidden.industry_delivery)

    def test_a_group_only_location_counts_each_order_once(self):
        # The manager sees the location through two audience rows; the
        # order count must not multiply by them.
        tribe = Tribe.objects.get(slug="industry")
        EveLocation.objects.filter(pk=self.location.pk).update(
            audience=EveLocation.AUDIENCE_GROUPS
        )
        for code in ("industry.a", "industry.b"):
            group = TribeGroup.objects.create(
                tribe=tribe, name=code, code=code
            )
            TribeGroupMembership.objects.create(
                user=self.manager,
                tribe_group=group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
            LocationAudienceGroup.objects.create(
                location=self.location, tribe_group=group
            )
        self.make_order()
        r = self.call("get", "/manage/delivery-locations")
        rows = {row["location_id"]: row for row in r.json()}
        self.assertEqual(rows[self.location.pk]["order_count"], 1)

    def test_add_edit_deactivate_are_audited(self):
        spare = EveLocation.objects.create(
            location_id=1999103,
            location_name="Spare",
            solar_system_id=300103,
            solar_system_name="Sys3",
            short_name="SP",
        )
        r = self.call("get", "/manage/delivery-location-candidates?q=spare")
        self.assertEqual([c["location_id"] for c in r.json()], [spare.pk])
        r = self.call(
            "post",
            "/manage/delivery-locations",
            {"location_id": spare.pk, "short_name": "  Spare   One "},
        )
        self.assertEqual(r.status_code, 200, r.content)
        spare.refresh_from_db()
        self.assertTrue(spare.industry_delivery)
        self.assertEqual(spare.short_name, "Spare One")
        r = self.call(
            "patch",
            f"/manage/delivery-locations/{spare.pk}",
            {"short_name": "S2"},
        )
        self.assertEqual(r.status_code, 200)
        r = self.call(
            "patch",
            f"/manage/delivery-locations/{spare.pk}",
            {"active": False},
        )
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["active"])
        actions = list(
            IndustryManageAudit.objects.order_by("id").values_list(
                "action", flat=True
            )
        )
        self.assertEqual(
            actions,
            ["location_added", "location_edited", "location_deactivated"],
        )
        self.assertTrue(
            IndustryManageAudit.objects.filter(user=self.manager).count() == 3
        )

    def test_deactivating_a_location_in_use_keeps_old_orders(self):
        order = self.make_order()
        r = self.call(
            "patch",
            f"/manage/delivery-locations/{self.location.pk}",
            {"active": False},
        )
        self.assertEqual(r.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.location_id, self.location.pk)
        self.assertTrue(
            EveLocation.objects.filter(pk=self.location.pk).exists()
        )
        self.assertEqual(r.json()["order_count"], 1)
        # New orders can no longer pick it.
        r = self.call("get", "/orders/delivery-locations")
        self.assertNotIn(
            self.location.pk, [row["location_id"] for row in r.json()]
        )

    def test_staging_cannot_be_deactivated_here(self):
        staging = EveLocation.objects.create(
            location_id=1999104,
            location_name="Staging",
            solar_system_id=300104,
            solar_system_name="Sys4",
            short_name="ST",
            staging_active=True,
        )
        r = self.call(
            "patch",
            f"/manage/delivery-locations/{staging.pk}",
            {"active": False},
        )
        self.assertEqual(r.status_code, 400)
        staging.refresh_from_db()
        self.assertTrue(staging.staging_active)

    def test_validation(self):
        r = self.call(
            "patch",
            f"/manage/delivery-locations/{self.location.pk}",
            {"short_name": "x" * 33},
        )
        self.assertEqual(r.status_code, 422)
        r = self.call(
            "patch",
            f"/manage/delivery-locations/{self.location.pk}",
            {"short_name": "   "},
        )
        self.assertEqual(r.status_code, 400)
        r = self.call("post", "/manage/delivery-locations", {"location_id": 5})
        self.assertEqual(r.status_code, 404)
        r = self.call(
            "post",
            "/manage/delivery-locations",
            {"location_id": self.location.pk},
        )
        self.assertEqual(r.status_code, 400)
        r = self.call(
            "patch", "/manage/delivery-locations/5", {"active": True}
        )
        self.assertEqual(r.status_code, 404)

    def test_non_manager_and_anonymous_refused_everywhere(self):
        calls = [
            ("get", "/manage/delivery-locations", None),
            ("get", "/manage/delivery-location-candidates", None),
            (
                "post",
                "/manage/delivery-locations",
                {"location_id": self.location.pk},
            ),
            (
                "patch",
                f"/manage/delivery-locations/{self.location.pk}",
                {"active": False},
            ),
            ("get", "/manage/pricing", None),
            ("patch", "/manage/pricing/1", {"strategy": "imported"}),
        ]
        for method, path, body in calls:
            r = self.call(method, path, body, user=self.stranger)
            self.assertEqual(r.status_code, 403, (method, path))
            r = getattr(self.client, method)(
                f"{API}{path}",
                **(
                    {
                        "data": json.dumps(body),
                        "content_type": "application/json",
                    }
                    if body
                    else {}
                ),
            )
            self.assertEqual(r.status_code, 401, (method, path))
        self.location.refresh_from_db()
        self.assertTrue(self.location.industry_delivery)
        self.assertFalse(IndustryManageAudit.objects.exists())


class AddProductsTests(ManageTestCase):
    """POST /manage/pricing: products the alliance builds (#4213)."""

    def setUp(self):
        super().setUp()
        self.hull = self.buildable(999310, "Scorpion")
        self.other = self.buildable(999320, "Armageddon")

    def buildable(self, pk, name):
        """A ship its stored blueprint makes from 5 Thing."""
        ship, blueprint = (
            EveType.objects.create(
                id=number,
                name=label,
                published=True,
                eve_group=self.eve_type.eve_group,
            )
            for number, label in ((pk, name), (pk + 1, f"{name} Blueprint"))
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=blueprint,
            activity_id=1,
            product_eve_type=ship,
            quantity=1,
        )
        EveIndustryActivityMaterial.objects.create(
            eve_type=blueprint,
            activity_id=1,
            material_eve_type=self.eve_type,
            quantity=5,
        )
        return ship

    def add(self, *types, user=None):
        return self.call(
            "post",
            "/manage/pricing",
            {"type_ids": [getattr(row, "pk", row) for row in types]},
            user=user,
        )

    def test_added_products_can_be_ordered(self):
        both = [self.hull.pk, self.other.pk]
        self.assertEqual(validate_produced_catalog_items(both), both)
        r = self.add(self.hull, self.other, self.hull)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(
            [(row["name"], row["strategy"]) for row in r.json()],
            [("Scorpion", "produced"), ("Armageddon", "produced")],
        )
        self.assertEqual(validate_produced_catalog_items(both), [])
        part = IndustryProduct.objects.get(eve_type=self.eve_type)
        self.assertEqual(part.strategy, "imported")
        self.assertEqual(part.supplied_for.count(), 2)
        self.assertEqual(
            [
                (row.target_id, row.changes["strategy"], row.user)
                for row in IndustryManageAudit.objects.order_by("pk")
            ],
            [
                (str(ship.pk), [None, "produced"], self.manager)
                for ship in (self.hull, self.other)
            ],
        )

    def test_a_ship_and_its_new_part_are_both_produced(self):
        part = self.buildable(999330, "Hull Section")
        EveIndustryActivityMaterial.objects.create(
            eve_type_id=self.hull.pk + 1,
            activity_id=1,
            material_eve_type=part,
            quantity=1,
        )
        r = self.add(self.hull, part)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(
            IndustryProduct.objects.get(eve_type=part).strategy, "produced"
        )

    def test_one_that_cannot_be_added_adds_none(self):
        IndustryProduct.objects.create(
            eve_type=self.other, strategy=Strategy.IMPORTED
        )
        hidden = self.buildable(999340, "Hidden")
        EveType.objects.filter(pk=hidden.pk).update(published=False)
        for bad, status in (
            (self.other, 400),  # a product already
            (self.eve_type, 400),  # nothing makes it
            (hidden, 400),
            (123456789, 404),
        ):
            with self.subTest(bad=str(bad)):
                r = self.add(self.hull, bad)
                self.assertEqual(r.status_code, status, r.content)
        self.assertFalse(
            IndustryProduct.objects.filter(eve_type=self.hull).exists()
        )
        self.assertFalse(IndustryManageAudit.objects.exists())

    def test_only_order_managers_and_not_too_many(self):
        make_community_member(self.stranger)
        self.assertEqual(
            self.add(self.hull, user=self.stranger).status_code, 403
        )
        self.assertEqual(self.add().status_code, 422)
        self.assertEqual(self.add(*range(1, 22)).status_code, 422)
        self.assertFalse(IndustryProduct.objects.exists())


class CatalogPricingTests(ManageTestCase):
    def setUp(self):
        super().setUp()
        self.product = IndustryProduct.objects.create(
            eve_type=self.eve_type, strategy=Strategy.IMPORTED
        )

    def test_list_and_search(self):
        r = self.call("get", "/manage/pricing?q=thin")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["products"][0]["type_id"], self.eve_type.id)
        self.assertIn("produced", body["strategies"])
        r = self.call("get", "/manage/pricing?q=zzz")
        self.assertEqual(r.json()["products"], [])

    def test_change_strategy_is_audited(self):
        r = self.call(
            "patch",
            f"/manage/pricing/{self.eve_type.id}",
            {"strategy": "supplied"},
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.product.refresh_from_db()
        self.assertEqual(self.product.strategy, "supplied")
        audit = IndustryManageAudit.objects.get()
        self.assertEqual(audit.changes["strategy"], ["imported", "supplied"])
        self.assertEqual(audit.user, self.manager)

    def test_invalid_strategy_and_missing_recipe_refused(self):
        r = self.call(
            "patch",
            f"/manage/pricing/{self.eve_type.id}",
            {"strategy": "magic"},
        )
        self.assertEqual(r.status_code, 400)
        r = self.call(
            "patch",
            f"/manage/pricing/{self.eve_type.id}",
            {"strategy": "produced"},
        )
        self.assertEqual(r.status_code, 400)
        r = self.call("patch", "/manage/pricing/1", {"strategy": "imported"})
        self.assertEqual(r.status_code, 404)
        self.product.refresh_from_db()
        self.assertEqual(self.product.strategy, "imported")
        self.assertFalse(IndustryManageAudit.objects.exists())
