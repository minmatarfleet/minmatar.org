"""Tests for industry orders endpoints: GET /orders, GET /orders/{id} (public)."""

import importlib
import json
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import jwt
from django.conf import settings
from django.contrib.auth.models import User
from django.db import DataError, connection
from django.test import Client
from django.utils import timezone

from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter, EveCorporation, EveLocation
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase as AppTestCase
from app.testing import make_community_member
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncPilotFeaturesCommand,
)
from groups.models import PilotFeature
from industry.helpers.order_pricing import LinePricing
from industry.helpers.order_submit import (
    MAX_ORDER_LINE_QUANTITY,
    MAX_ORDER_MARGIN_PERCENT,
)
from industry.models import (
    IndustryOrder,
    IndustryOrderItem,
    IndustryOrderItemAssignment,
    IndustryProduct,
    Strategy,
)
from industry.test_utils import (
    create_industry_order,
    set_stored_profit_breakdown,
)
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)
from tribes.models import Tribe, TribeGroup, TribeGroupMembership
from tribes.models import TribeGroupChief

# The package re-exports the handler under the module's name, so patch the
# module object itself.
POST_ORDER_MODULE = importlib.import_module(
    "industry.endpoints.orders.post_order"
)


def _acknowledge_orders_onboarding(user):
    make_community_member(user)
    program, _ = OnboardingProgram.objects.get_or_create(
        program_type=OnboardingProgramType.ORDERS,
        defaults={"version": uuid.uuid4()},
    )
    UserOnboardingAcknowledgment.objects.update_or_create(
        user=user,
        program=program,
        defaults={"acknowledged_version": program.version},
    )


class OrdersEndpointTestCase(AppTestCase):
    """Tests for GET /api/industry/orders and GET /api/industry/orders/{id} (public, no auth)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eve_category, _ = EveCategory.objects.get_or_create(
            id=1, defaults={"name": "Test Category", "published": True}
        )
        cls.eve_group, _ = EveGroup.objects.get_or_create(
            id=1,
            defaults={
                "name": "Test Group",
                "published": True,
                "eve_category": cls.eve_category,
            },
        )

    def setUp(self):
        super().setUp()
        self.client = Client()
        self.character = EveCharacter.objects.get_or_create(
            character_id=999001,
            defaults={"character_name": "Test Char", "user": self.user},
        )[0]
        set_primary_character(self.user, self.character)
        self.eve_type = EveType.objects.create(
            id=999201,
            name="Test Mineral",
            published=True,
            eve_group=self.eve_group,
        )
        self.location = EveLocation.objects.create(
            location_id=1999001,
            location_name="Test Station",
            solar_system_id=300001,
            solar_system_name="Test System",
            short_name="TST",
            staging_active=True,
        )
        _acknowledge_orders_onboarding(self.user)

    def test_get_orders_returns_list_with_location(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
            location=self.location,
        )
        IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=2
        )
        response = self.client.get("/api/industry/orders")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["id"], order.pk)
        self.assertEqual(
            data[0]["character_name"], self.character.character_name
        )
        self.assertIsNotNone(data[0]["location"])
        self.assertEqual(
            data[0]["location"]["location_id"], self.location.location_id
        )
        self.assertEqual(
            data[0]["location"]["location_name"], self.location.location_name
        )
        self.assertEqual(len(data[0]["items"]), 1)
        self.assertEqual(data[0]["items"][0]["eve_type_id"], self.eve_type.id)
        self.assertEqual(
            data[0]["items"][0]["eve_type_name"], self.eve_type.name
        )
        self.assertEqual(data[0]["items"][0]["quantity"], 2)
        self.assertEqual(data[0]["assigned_to"], [])
        self.assertEqual(data[0]["public_short_code"], order.public_short_code)

    def test_get_orders_returns_empty_when_none(self):
        response = self.client.get("/api/industry/orders")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_get_orders_returns_all_orders_public(self):
        """List includes orders from any user (public endpoint)."""
        other_user = self.user.__class__.objects.create(username="other")
        other_char = EveCharacter.objects.create(
            character_id=999005,
            character_name="Other Owner",
            user=other_user,
        )
        order1 = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        order2 = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=14)).date(),
            character=other_char,
        )
        response = self.client.get("/api/industry/orders")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 2)
        ids = {o["id"] for o in data}
        self.assertEqual(ids, {order1.pk, order2.pk})

    def test_get_orders_includes_flat_items_and_assigned_to(self):
        """List response includes items (type + quantity) and unique assignees."""
        assignee = EveCharacter.objects.create(
            character_id=999006,
            character_name="Builder One",
            user=self.user,
        )
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
            location=self.location,
        )
        item1 = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=10
        )
        eve_type2 = EveType.objects.create(
            id=999202,
            name="Test Alloy",
            published=True,
            eve_group=self.eve_group,
        )
        item2 = IndustryOrderItem.objects.create(
            order=order, eve_type=eve_type2, quantity=5
        )
        IndustryOrderItemAssignment.objects.create(
            order_item=item1, character=assignee, quantity=10
        )
        IndustryOrderItemAssignment.objects.create(
            order_item=item2, character=assignee, quantity=5
        )
        response = self.client.get("/api/industry/orders")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(len(data[0]["items"]), 2)
        by_type = {it["eve_type_id"]: it for it in data[0]["items"]}
        self.assertEqual(
            by_type[self.eve_type.id]["eve_type_name"], "Test Mineral"
        )
        self.assertEqual(by_type[self.eve_type.id]["quantity"], 10)
        self.assertEqual(by_type[eve_type2.id]["eve_type_name"], "Test Alloy")
        self.assertEqual(by_type[eve_type2.id]["quantity"], 5)
        self.assertEqual(len(data[0]["assigned_to"]), 1)
        self.assertEqual(data[0]["assigned_to"][0]["character_id"], 999006)
        self.assertEqual(
            data[0]["assigned_to"][0]["character_name"], "Builder One"
        )

    def test_get_orders_items_include_assignment_targets(self):
        assignee = EveCharacter.objects.create(
            character_id=999007,
            character_name="Target Builder",
            user=self.user,
        )
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
            location=self.location,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=3
        )
        IndustryOrderItemAssignment.objects.create(
            order_item=item,
            character=assignee,
            quantity=3,
            target_unit_price=Decimal("1234567.50"),
        )
        set_stored_profit_breakdown(order, {self.eve_type.id: 89000})
        response = self.client.get("/api/industry/orders")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data[0]["items"]), 1)
        row = data[0]["items"][0]
        self.assertEqual(row["eve_type_id"], self.eve_type.id)
        self.assertEqual(row["target_unit_price"], "1234567.50")
        self.assertEqual(row["estimated_profit_per_unit"], 89000)

    def test_get_orders_items_use_line_targets_when_set(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
            location=self.location,
        )
        IndustryOrderItem.objects.create(
            order=order,
            eve_type=self.eve_type,
            quantity=2,
            target_unit_price=Decimal("500000.00"),
        )
        response = self.client.get("/api/industry/orders")
        self.assertEqual(response.status_code, 200)
        row = response.json()[0]["items"][0]
        self.assertEqual(row["target_unit_price"], "500000.00")
        self.assertIsNone(row["estimated_profit_per_unit"])

    def test_get_order_returns_detail_with_items_and_assignments(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
            location=self.location,
        )
        item = IndustryOrderItem.objects.create(
            order=order,
            eve_type=self.eve_type,
            quantity=5,
            target_unit_price=Decimal("99.50"),
        )
        set_stored_profit_breakdown(order, {self.eve_type.id: -12})
        assignee = EveCharacter.objects.create(
            character_id=999004,
            character_name="Assignee Char",
            user=self.user,
        )
        IndustryOrderItemAssignment.objects.create(
            order_item=item, character=assignee, quantity=3
        )
        response = self.client.get(f"/api/industry/orders/{order.pk}")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["id"], order.pk)
        self.assertEqual(data["character_name"], self.character.character_name)
        self.assertEqual(
            data["location"]["location_name"], self.location.location_name
        )
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["eve_type_id"], self.eve_type.id)
        self.assertEqual(data["items"][0]["eve_type_name"], self.eve_type.name)
        self.assertEqual(data["items"][0]["quantity"], 5)
        self.assertEqual(data["items"][0]["target_unit_price"], "99.50")
        self.assertEqual(data["items"][0]["estimated_profit_per_unit"], -12)
        self.assertEqual(len(data["items"][0]["assignments"]), 1)
        self.assertEqual(
            data["items"][0]["assignments"][0]["character_name"],
            assignee.character_name,
        )
        self.assertEqual(data["items"][0]["assignments"][0]["quantity"], 3)
        self.assertFalse(data["items"][0]["assignments"][0]["has_blueprints"])

    def test_get_order_orderitems_returns_items_with_assignments(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
            location=self.location,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=4
        )
        assignee = EveCharacter.objects.create(
            character_id=999007,
            character_name="Orderitems Assignee",
            user=self.user,
        )
        IndustryOrderItemAssignment.objects.create(
            order_item=item, character=assignee, quantity=2
        )
        response = self.client.get(
            f"/api/industry/orders/{order.pk}/orderitems"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["id"], item.pk)
        self.assertEqual(data[0]["eve_type_id"], self.eve_type.id)
        self.assertEqual(data[0]["quantity"], 4)
        self.assertEqual(len(data[0]["assignments"]), 1)
        self.assertEqual(
            data[0]["assignments"][0]["character_name"],
            assignee.character_name,
        )
        self.assertEqual(data[0]["assignments"][0]["quantity"], 2)

    def test_get_order_orderitems_returns_404_when_order_not_found(self):
        response = self.client.get("/api/industry/orders/999999/orderitems")
        self.assertEqual(response.status_code, 404)

    def test_get_order_returns_200_for_any_order_public(self):
        """Single order can be viewed by anyone (public endpoint)."""
        other_user = self.user.__class__.objects.create(username="other2")
        other_char = EveCharacter.objects.create(
            character_id=999006,
            character_name="Other Owner 2",
            user=other_user,
        )
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=other_char,
        )
        response = self.client.get(f"/api/industry/orders/{order.pk}")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["id"], order.pk)
        self.assertEqual(data["character_name"], other_char.character_name)
        self.assertEqual(data["public_short_code"], order.public_short_code)

    def test_get_order_returns_404_when_not_found(self):
        response = self.client.get("/api/industry/orders/999999")
        self.assertEqual(response.status_code, 404)
        self.assertIn("not found", response.json()["detail"])


class OrderMutationApiTests(OrdersEndpointTestCase):
    """Authenticated POST/PATCH/DELETE on industry orders."""

    def setUp(self):
        super().setUp()
        # POST /orders requires industry.order.submit (industry tribe chief).
        tribe = Tribe.objects.create(
            name="Industry", slug="industry", chief=self.user
        )
        tribe_group = TribeGroup.objects.create(
            tribe=tribe, name="Mining", code="industry.mining"
        )
        SyncPilotFeaturesCommand().handle()
        feature = PilotFeature.objects.get(code="industry.order.submit")
        feature.tribe_groups.set([tribe_group])
        PilotFeature.objects.get(
            code="industry.order.manage"
        ).tribe_groups.set([tribe_group])
        clear_feature_cache()

    def _patch_order(self, order, body, token=None):
        return self.client.patch(
            f"/api/industry/orders/{order.pk}",
            data=json.dumps(body),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token or self.token}",
        )

    def test_patch_order_manager_edits_any_order(self):
        other = User.objects.create_user(username="other_owner")
        other_char = EveCharacter.objects.create(
            character_id=999777, character_name="Other", user=other
        )
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=other_char,
        )
        new_day = (timezone.now() + timedelta(days=20)).date()
        r = self._patch_order(
            order,
            {
                "needed_by": new_day.isoformat(),
                "location_id": self.location.pk,
                "contract_to": " Corp X ",
                "fulfilled": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.content)
        order.refresh_from_db()
        self.assertEqual(order.needed_by, new_day)
        self.assertEqual(order.location_id, self.location.pk)
        self.assertEqual(order.contract_to, "Corp X")
        self.assertIsNotNone(order.fulfilled_at)
        r = self._patch_order(order, {"fulfilled": False})
        order.refresh_from_db()
        self.assertIsNone(order.fulfilled_at)
        r = self._patch_order(order, {"location_id": 1})
        self.assertEqual(r.status_code, 400)

    def test_patch_order_owner_without_feature_limited_to_campaign(self):
        PilotFeature.objects.get(
            code="industry.order.manage"
        ).tribe_groups.set([])
        clear_feature_cache()
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        r = self._patch_order(order, {"contract_to": "x"})
        self.assertEqual(r.status_code, 403)
        r = self._patch_order(order, {"campaign_id": None})
        self.assertEqual(r.status_code, 200)

    def test_post_assignment_requires_orders_onboarding(self):
        UserOnboardingAcknowledgment.objects.filter(
            user=self.user,
            program_id=OnboardingProgramType.ORDERS,
        ).delete()
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=5
        )
        assignee = EveCharacter.objects.create(
            character_id=999031,
            character_name="No Ack Assignee",
            user=self.user,
        )
        url = (
            f"/api/industry/orders/{order.pk}/orderitems/{item.pk}/assignments"
        )
        response = self.client.post(
            url,
            data=json.dumps(
                {"character_id": assignee.character_id, "quantity": 1}
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(
            response.json()["detail"], "orders_onboarding_required"
        )

    def test_post_assignment_creates_row(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=5
        )
        assignee = EveCharacter.objects.create(
            character_id=999030,
            character_name="Assign Self",
            user=self.user,
        )
        url = (
            f"/api/industry/orders/{order.pk}/orderitems/{item.pk}/assignments"
        )
        response = self.client.post(
            url,
            data=json.dumps(
                {"character_id": assignee.character_id, "quantity": 2}
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertEqual(data["quantity"], 2)
        self.assertEqual(data["character_id"], assignee.character_id)
        self.assertFalse(data["has_blueprints"])
        assignment = IndustryOrderItemAssignment.objects.get(
            order_item=item, character=assignee
        )
        self.assertFalse(assignment.has_blueprints)

    def test_post_assignment_sets_has_blueprints(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=5
        )
        assignee = EveCharacter.objects.create(
            character_id=999035,
            character_name="Has BPs",
            user=self.user,
        )
        url = (
            f"/api/industry/orders/{order.pk}/orderitems/{item.pk}/assignments"
        )
        response = self.client.post(
            url,
            data=json.dumps(
                {
                    "character_id": assignee.character_id,
                    "quantity": 2,
                    "has_blueprints": True,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertTrue(data["has_blueprints"])
        assignment = IndustryOrderItemAssignment.objects.get(
            order_item=item, character=assignee
        )
        self.assertTrue(assignment.has_blueprints)

    def test_post_assignment_rejects_over_remaining(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=2
        )
        assignee = EveCharacter.objects.create(
            character_id=999031,
            character_name="Over Qty",
            user=self.user,
        )
        url = (
            f"/api/industry/orders/{order.pk}/orderitems/{item.pk}/assignments"
        )
        response = self.client.post(
            url,
            data=json.dumps(
                {"character_id": assignee.character_id, "quantity": 3}
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 400)

    def test_post_assignment_rejects_other_users_character(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=5
        )
        other = self.user.__class__.objects.create(username="other_assign")
        other_char = EveCharacter.objects.create(
            character_id=999032,
            character_name="Not Yours",
            user=other,
        )
        url = (
            f"/api/industry/orders/{order.pk}/orderitems/{item.pk}/assignments"
        )
        response = self.client.post(
            url,
            data=json.dumps(
                {"character_id": other_char.character_id, "quantity": 1}
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 403)

    def test_post_assignment_self_assign_maximum_in_48h_window(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        item = IndustryOrderItem.objects.create(
            order=order,
            eve_type=self.eve_type,
            quantity=10,
            self_assign_maximum=5,
        )
        assignee = EveCharacter.objects.create(
            character_id=999033,
            character_name="Capped Builder",
            user=self.user,
        )
        url = (
            f"/api/industry/orders/{order.pk}/orderitems/{item.pk}/assignments"
        )
        r1 = self.client.post(
            url,
            data=json.dumps(
                {"character_id": assignee.character_id, "quantity": 5}
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(r1.status_code, 201)
        r2 = self.client.post(
            url,
            data=json.dumps(
                {"character_id": assignee.character_id, "quantity": 1}
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(r2.status_code, 400)

    def test_post_assignment_after_48h_ignores_self_assign_maximum(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        item = IndustryOrderItem.objects.create(
            order=order,
            eve_type=self.eve_type,
            quantity=10,
            self_assign_maximum=5,
        )
        assignee = EveCharacter.objects.create(
            character_id=999034,
            character_name="Late Builder",
            user=self.user,
        )
        old = timezone.now() - timedelta(hours=49)
        IndustryOrder.objects.filter(pk=order.pk).update(created_at=old)
        url = (
            f"/api/industry/orders/{order.pk}/orderitems/{item.pk}/assignments"
        )
        r1 = self.client.post(
            url,
            data=json.dumps(
                {"character_id": assignee.character_id, "quantity": 7}
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(r1.status_code, 201)
        r2 = self.client.post(
            url,
            data=json.dumps(
                {"character_id": assignee.character_id, "quantity": 3}
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(r2.status_code, 201)

    def test_patch_assignment_delivered_assignee_and_owner(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=5
        )
        assignee_user = self.user.__class__.objects.create(
            username="assignee_owner_test"
        )
        _acknowledge_orders_onboarding(assignee_user)
        assignee = EveCharacter.objects.create(
            character_id=999035,
            character_name="Deliveree",
            user=assignee_user,
        )
        assignee_token = jwt.encode(
            {"user_id": assignee_user.id},
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        a = IndustryOrderItemAssignment.objects.create(
            order_item=item, character=assignee, quantity=2
        )
        url = f"/api/industry/orders/{order.pk}/orderitems/{item.pk}/assignments/{a.pk}"
        r = self.client.patch(
            url,
            data=json.dumps({"delivered": True}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {assignee_token}",
        )
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(r.json().get("delivered_at"))
        self.assertEqual(r.json().get("delivered_quantity"), 2)

        r2 = self.client.patch(
            url,
            data=json.dumps({"delivered": False}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {assignee_token}",
        )
        self.assertEqual(r2.status_code, 200)
        self.assertIsNone(r2.json().get("delivered_at"))
        self.assertEqual(r2.json().get("delivered_quantity"), 0)

        r3 = self.client.patch(
            url,
            data=json.dumps({"delivered": True}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(r3.status_code, 200)

    def test_patch_assignment_partial_delivery_batches(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=50
        )
        assignee_user = self.user.__class__.objects.create(
            username="partial_deliveree"
        )
        _acknowledge_orders_onboarding(assignee_user)
        assignee = EveCharacter.objects.create(
            character_id=999037,
            character_name="Partial Deliveree",
            user=assignee_user,
        )
        assignee_token = jwt.encode(
            {"user_id": assignee_user.id},
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        a = IndustryOrderItemAssignment.objects.create(
            order_item=item, character=assignee, quantity=50
        )
        url = (
            f"/api/industry/orders/{order.pk}/orderitems/{item.pk}"
            f"/assignments/{a.pk}"
        )

        r1 = self.client.patch(
            url,
            data=json.dumps({"delivered": True, "quantity": 39}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {assignee_token}",
        )
        self.assertEqual(r1.status_code, 200)
        body1 = r1.json()
        self.assertEqual(body1.get("delivered_quantity"), 39)
        self.assertIsNone(body1.get("delivered_at"))

        r_over = self.client.patch(
            url,
            data=json.dumps({"delivered": True, "quantity": 12}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {assignee_token}",
        )
        self.assertEqual(r_over.status_code, 400)

        r2 = self.client.patch(
            url,
            data=json.dumps({"delivered": True, "quantity": 11}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {assignee_token}",
        )
        self.assertEqual(r2.status_code, 200)
        body2 = r2.json()
        self.assertEqual(body2.get("delivered_quantity"), 50)
        self.assertIsNotNone(body2.get("delivered_at"))

        r3 = self.client.patch(
            url,
            data=json.dumps({"delivered": True, "quantity": 1}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {assignee_token}",
        )
        self.assertEqual(r3.status_code, 400)

    def test_patch_assignment_delivered_forbidden_for_stranger(self):
        order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.eve_type, quantity=5
        )
        assignee = EveCharacter.objects.create(
            character_id=999036,
            character_name="Assignee Only",
            user=self.user,
        )
        a = IndustryOrderItemAssignment.objects.create(
            order_item=item, character=assignee, quantity=1
        )
        stranger = self.user.__class__.objects.create(username="stranger_ind")
        payload = jwt.encode(
            {"user_id": stranger.id},
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        url = f"/api/industry/orders/{order.pk}/orderitems/{item.pk}/assignments/{a.pk}"
        r = self.client.patch(
            url,
            data=json.dumps({"delivered": True}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {payload}",
        )
        self.assertEqual(r.status_code, 403)

    def test_post_create_order_and_delete(self):
        needed = (timezone.now() + timedelta(days=14)).date().isoformat()
        body = {
            "needed_by": needed,
            "character_id": self.character.character_id,
            "location_id": self.location.location_id,
            "contract_to": self.character.character_name,
            "items": [
                {
                    "eve_type_id": self.eve_type.id,
                    "quantity": 3,
                    "self_assign_maximum": 2,
                },
            ],
        }
        r = self.client.post(
            "/api/industry/orders",
            data=json.dumps(body),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(r.status_code, 201, r.content)
        data = r.json()
        self.assertEqual(len(data["public_short_code"]), 3)
        self.assertNotIn("order_identifier", data)
        oid = data["order_id"]
        order = IndustryOrder.objects.get(pk=oid)
        self.assertEqual(data["public_short_code"], order.public_short_code)
        self.assertEqual(order.contract_to, self.character.character_name)
        self.assertEqual(order.items.get().self_assign_maximum, 2)

        r_del = self.client.delete(
            f"/api/industry/orders/{oid}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(r_del.status_code, 204)
        self.assertFalse(IndustryOrder.objects.filter(pk=oid).exists())

    def test_post_create_two_orders_distinct_public_short_codes(self):
        needed = (timezone.now() + timedelta(days=14)).date().isoformat()
        base = {
            "needed_by": needed,
            "character_id": self.character.character_id,
            "location_id": self.location.location_id,
            "contract_to": self.character.character_name,
            "items": [{"eve_type_id": self.eve_type.id, "quantity": 1}],
        }
        r1 = self.client.post(
            "/api/industry/orders",
            data=json.dumps(base),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        r2 = self.client.post(
            "/api/industry/orders",
            data=json.dumps(base),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        c1 = r1.json()["public_short_code"]
        c2 = r2.json()["public_short_code"]
        self.assertNotEqual(c1, c2)

    def _create_body(self, **item):
        line = {"eve_type_id": self.eve_type.id, "quantity": 1}
        line.update(item)
        return {
            "needed_by": (timezone.now() + timedelta(days=14))
            .date()
            .isoformat(),
            "character_id": self.character.character_id,
            "location_id": self.location.location_id,
            "contract_to": self.character.character_name,
            "items": [line],
        }

    def _post_create(self, body, client=None):
        return (client or self.client).post(
            "/api/industry/orders",
            data=json.dumps(body),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    @patch.object(POST_ORDER_MODULE, "_enqueue_post_create_tasks")
    def test_post_create_failed_line_leaves_no_order(self, enqueue):
        """#3451 IND-1: a line insert failure rolls back the order too."""
        client = Client(raise_request_exception=False)
        with patch.object(
            POST_ORDER_MODULE.IndustryOrderItem.objects,
            "create",
            side_effect=DataError("Out of range value for column 'quantity'"),
        ):
            with self.captureOnCommitCallbacks(execute=True):
                response = self._post_create(self._create_body(), client)
        self.assertEqual(response.status_code, 500)
        self.assertFalse(IndustryOrder.objects.exists())
        enqueue.assert_not_called()

    @patch.object(POST_ORDER_MODULE, "_enqueue_post_create_tasks")
    def test_post_create_enqueues_tasks_after_commit(self, enqueue):
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            response = self._post_create(self._create_body())
        self.assertEqual(response.status_code, 201, response.content)
        enqueue.assert_not_called()
        for callback in callbacks:
            callback()
        enqueue.assert_called_once_with(
            response.json()["order_id"], self.user.id
        )

    def test_post_create_rejects_quantity_over_max(self):
        """#3451 IND-2: an out-of-range quantity is a 400 naming the line."""
        response = self._post_create(
            self._create_body(quantity=MAX_ORDER_LINE_QUANTITY + 1)
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn(str(self.eve_type.id), response.json()["detail"])
        self.assertFalse(IndustryOrder.objects.exists())

    def test_post_create_allows_quantity_at_max(self):
        response = self._post_create(
            self._create_body(quantity=MAX_ORDER_LINE_QUANTITY)
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_post_create_rejects_self_assign_maximum_over_max(self):
        response = self._post_create(
            self._create_body(self_assign_maximum=MAX_ORDER_LINE_QUANTITY + 1)
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_post_create_rejects_margin_over_max(self):
        response = self._post_create(
            self._create_body(
                price_basis="margin",
                margin_percent=MAX_ORDER_MARGIN_PERCENT + 1,
            )
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("Margin", response.json()["detail"])
        self.assertFalse(IndustryOrder.objects.exists())

    def test_post_create_rejects_negative_margin(self):
        response = self._post_create(
            self._create_body(price_basis="margin", margin_percent=-5)
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_post_create_same_idempotency_key_twice_makes_one_order(self):
        """IND-3 follow-up: a double tap, two tabs or a retried POST of the
        same order (same key) makes one order and answers with it."""
        body = self._create_body()
        body["idempotency_key"] = "a" * 64
        first = self._post_create(body)
        second = self._post_create(body)
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(second.json(), first.json())
        self.assertEqual(IndustryOrder.objects.count(), 1)
        order = IndustryOrder.objects.get()
        self.assertEqual(order.created_by, self.user)
        self.assertEqual(order.idempotency_key, "a" * 64)
        self.assertEqual(order.items.count(), 1)

    def test_post_create_same_items_with_new_key_makes_second_order(self):
        """Ordering the same items again later (a new key) still works."""
        body = self._create_body()
        body["idempotency_key"] = "first-submit"
        first = self._post_create(body)
        body["idempotency_key"] = "later-submit"
        second = self._post_create(body)
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(second.status_code, 201, second.content)
        self.assertNotEqual(
            first.json()["order_id"], second.json()["order_id"]
        )
        self.assertEqual(IndustryOrder.objects.count(), 2)

    def test_post_create_without_idempotency_key_makes_an_order_each_time(
        self,
    ):
        """Old clients send no key and keep today's behaviour."""
        first = self._post_create(self._create_body())
        second = self._post_create(self._create_body())
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(second.status_code, 201, second.content)
        self.assertEqual(IndustryOrder.objects.count(), 2)
        self.assertEqual(
            set(
                IndustryOrder.objects.values_list("idempotency_key", flat=True)
            ),
            {None},
        )

    def test_post_create_idempotency_key_race_returns_first_order(self):
        """Two requests with one key that both pass the early check: the
        unique constraint inside the create transaction keeps one order."""
        body = self._create_body()
        body["idempotency_key"] = "race"
        first = self._post_create(body)
        self.assertEqual(first.status_code, 201, first.content)
        calls = []

        def miss_first_lookup(user, key):
            calls.append(key)
            if len(calls) == 1:
                return None
            return IndustryOrder.objects.filter(
                created_by=user, idempotency_key=key
            ).first()

        with patch.object(
            POST_ORDER_MODULE,
            "_existing_order_for_key",
            side_effect=miss_first_lookup,
        ):
            second = self._post_create(body)
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(second.json()["order_id"], first.json()["order_id"])
        self.assertEqual(IndustryOrder.objects.count(), 1)
        self.assertEqual(IndustryOrderItem.objects.count(), 1)


class MarketOrderSubmitApiTests(OrdersEndpointTestCase):
    """Active supply.market members may create produced-only orders."""

    def setUp(self):
        super().setUp()
        SyncPilotFeaturesCommand().handle()
        clear_feature_cache()
        tribe = Tribe.objects.create(name="Supply", slug="supply-market-test")
        self.market_group = TribeGroup.objects.create(
            tribe=tribe, name="Market", code="supply.market"
        )
        feature = PilotFeature.objects.get(
            code="industry.order.submit.produced"
        )
        feature.tribe_groups.set([self.market_group])
        clear_feature_cache()

        self.produced_type = EveType.objects.create(
            id=999501,
            name="Produced Hull",
            published=True,
            eve_group=self.eve_group,
        )
        product = IndustryProduct.objects.create(
            eve_type=self.produced_type,
            strategy=Strategy.IMPORTED,
        )
        IndustryProduct.objects.filter(pk=product.pk).update(
            strategy=Strategy.PRODUCED
        )

        self.imported_type = EveType.objects.create(
            id=999502,
            name="Imported Mineral",
            published=True,
            eve_group=self.eve_group,
        )
        IndustryProduct.objects.create(
            eve_type=self.imported_type,
            strategy=Strategy.IMPORTED,
        )

        TribeGroupMembership.objects.create(
            user=self.user,
            tribe_group=self.market_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        clear_feature_cache()

    def _create_body(self, eve_type_id: int, **overrides):
        needed = (timezone.now() + timedelta(days=14)).date().isoformat()
        body = {
            "needed_by": needed,
            "character_id": self.character.character_id,
            "location_id": self.location.location_id,
            "contract_to": self.character.character_name,
            "items": [{"eve_type_id": eve_type_id, "quantity": 1}],
        }
        body.update(overrides)
        return body

    def test_capabilities_for_market_member(self):
        response = self.client.get(
            "/api/industry/orders/capabilities",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["can_submit"])
        self.assertTrue(data["produced_only"])

    def test_capabilities_for_non_member(self):
        outsider = User.objects.create_user(username="outsider")
        token = jwt.encode(
            {"user_id": outsider.id},
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        response = self.client.get(
            "/api/industry/orders/capabilities",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertFalse(data["can_submit"])
        self.assertFalse(data["produced_only"])

    def test_market_member_can_create_produced_order(self):
        response = self.client.post(
            "/api/industry/orders",
            data=json.dumps(self._create_body(self.produced_type.id)),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(
            IndustryOrder.objects.filter(
                pk=response.json()["order_id"]
            ).exists()
        )

    def test_order_opens_immediately_without_a_claiming_window(self):
        """Provisional orders are gone: a start time is ignored."""
        starts = (timezone.now() + timedelta(hours=36)).isoformat()
        response = self.client.post(
            "/api/industry/orders",
            data=json.dumps(
                self._create_body(self.produced_type.id, starts_at=starts)
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        order_id = response.json()["order_id"]

        detail = self.client.get(f"/api/industry/orders/{order_id}").json()
        for field in ("provisional", "starts_at", "started_at"):
            self.assertNotIn(field, detail)
        self.assertNotIn("unfulfilled_items", detail)
        self.assertNotIn("provisional", detail["items"][0])

        listing = self.client.get("/api/industry/orders").json()
        row = next(item for item in listing if item["id"] == order_id)
        self.assertNotIn("provisional", row)

    def test_market_member_rejected_for_imported_item(self):
        response = self.client.post(
            "/api/industry/orders",
            data=json.dumps(self._create_body(self.imported_type.id)),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("produced", response.json()["detail"].lower())

    def test_non_member_forbidden(self):
        outsider = User.objects.create_user(username="no-market")
        EveCharacter.objects.create(
            character_id=999888,
            character_name="Outsider Char",
            user=outsider,
        )
        set_primary_character(
            outsider, EveCharacter.objects.get(character_id=999888)
        )
        token = jwt.encode(
            {"user_id": outsider.id},
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        body = {
            "needed_by": (timezone.now() + timedelta(days=14))
            .date()
            .isoformat(),
            "character_id": 999888,
            "items": [{"eve_type_id": self.produced_type.id, "quantity": 1}],
        }
        response = self.client.post(
            "/api/industry/orders",
            data=json.dumps(body),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 403, response.content)

    def test_chief_capabilities_not_produced_only(self):
        tribe = Tribe.objects.create(
            name="Supply Chiefs", slug="supply-chief-test", chief=self.user
        )
        chief_group = TribeGroup.objects.create(
            tribe=tribe,
            name="Subcap",
            code="supply.subcapital-production-test",
        )
        TribeGroupChief.objects.create(
            tribe_group=chief_group, region="US", user=self.user
        )
        feature = PilotFeature.objects.get(code="industry.order.submit")
        feature.tribe_groups.add(chief_group)
        clear_feature_cache()
        response = self.client.get(
            "/api/industry/orders/capabilities",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["can_submit"])
        self.assertFalse(data["produced_only"])

    def test_chief_can_create_non_produced_item(self):
        tribe = Tribe.objects.create(
            name="Supply Chiefs 2", slug="supply-chief-test-2", chief=self.user
        )
        chief_group = TribeGroup.objects.create(
            tribe=tribe,
            name="Subcap 2",
            code="supply.subcapital-production-test-2",
        )
        TribeGroupChief.objects.create(
            tribe_group=chief_group, region="US", user=self.user
        )
        feature = PilotFeature.objects.get(code="industry.order.submit")
        feature.tribe_groups.add(chief_group)
        clear_feature_cache()
        response = self.client.post(
            "/api/industry/orders",
            data=json.dumps(self._create_body(self.imported_type.id)),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_create_requires_staging_location(self):
        self.location.staging_active = False
        self.location.save(update_fields=["staging_active"])
        response = self.client.post(
            "/api/industry/orders",
            data=json.dumps(self._create_body(self.produced_type.id)),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("staging", response.json()["detail"].lower())

    def test_create_requires_owned_delivery_entity(self):
        response = self.client.post(
            "/api/industry/orders",
            data=json.dumps(
                self._create_body(
                    self.produced_type.id,
                    contract_to="Not My Corp",
                )
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("delivery entity", response.json()["detail"].lower())

    def test_create_allows_owned_corporation_delivery(self):
        EveCorporation.objects.create(
            corporation_id=98000001,
            name="Owned Delivery Corp",
        )
        self.character.corporation_id = 98000001
        self.character.save(update_fields=["corporation_id"])
        response = self.client.post(
            "/api/industry/orders",
            data=json.dumps(
                self._create_body(
                    self.produced_type.id,
                    contract_to="Owned Delivery Corp",
                )
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        order = IndustryOrder.objects.get(pk=response.json()["order_id"])
        self.assertEqual(order.contract_to, "Owned Delivery Corp")

    def _post_needed_by(self, needed_by):
        return self.client.post(
            "/api/industry/orders",
            data=json.dumps(
                self._create_body(
                    self.produced_type.id,
                    needed_by=needed_by.isoformat(),
                )
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_create_allows_needed_by_under_two_weeks(self):
        for days in (0, 7):
            needed_by = timezone.localdate() + timedelta(days=days)
            response = self._post_needed_by(needed_by)
            self.assertEqual(response.status_code, 201, response.content)
            order = IndustryOrder.objects.get(pk=response.json()["order_id"])
            self.assertEqual(order.needed_by, needed_by)

    def test_create_rejects_needed_by_in_the_past(self):
        response = self._post_needed_by(
            timezone.localdate() - timedelta(days=1)
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("past", response.json()["detail"])

    def _line_pricing(self, floor=137_500_000):
        return LinePricing(
            type_id=self.produced_type.id,
            quantity=10,
            build_cost_per_unit=floor,
            jita_buy=138_100_000,
            jita_split=146_550_000,
            jita_sell=155_000_000,
            ship_in_per_unit=22_500_000,
            jita_delivered=177_500_000,
        )

    def test_line_pricing_endpoint(self):
        with patch(
            "industry.helpers.order_pricing.line_pricing",
            return_value=self._line_pricing(),
        ) as pricing:
            response = self.client.get(
                f"/api/industry/orders/pricing?type_id={self.produced_type.id}"
                "&quantity=10",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(response.status_code, 200, response.content)
        pricing.assert_called_once_with(self.produced_type.id, 10)
        data = response.json()
        self.assertEqual(data["build_cost_per_unit"], 137_500_000)
        self.assertEqual(data["jita_delivered"], 177_500_000)

    def test_create_sets_ask_from_price_basis(self):
        body = self._create_body(
            self.produced_type.id,
            items=[
                {
                    "eve_type_id": self.produced_type.id,
                    "quantity": 10,
                    "price_basis": "jita_split",
                }
            ],
        )
        with patch(
            "industry.helpers.order_pricing.line_pricing",
            return_value=self._line_pricing(),
        ):
            response = self.client.post(
                "/api/industry/orders",
                data=json.dumps(body),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(response.status_code, 201, response.content)
        item = IndustryOrderItem.objects.get(
            order_id=response.json()["order_id"]
        )
        self.assertEqual(item.target_unit_price, Decimal("146550000"))

    def test_create_holds_ask_at_build_cost(self):
        body = self._create_body(
            self.produced_type.id,
            items=[
                {
                    "eve_type_id": self.produced_type.id,
                    "quantity": 10,
                    "price_basis": "jita_buy",
                }
            ],
        )
        with patch(
            "industry.helpers.order_pricing.line_pricing",
            return_value=self._line_pricing(floor=140_000_000),
        ):
            response = self.client.post(
                "/api/industry/orders",
                data=json.dumps(body),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(response.status_code, 201, response.content)
        item = IndustryOrderItem.objects.get(
            order_id=response.json()["order_id"]
        )
        self.assertEqual(item.target_unit_price, Decimal("140000000"))

    def test_create_without_price_basis_leaves_ask_unset(self):
        response = self.client.post(
            "/api/industry/orders",
            data=json.dumps(self._create_body(self.produced_type.id)),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        item = IndustryOrderItem.objects.get(
            order_id=response.json()["order_id"]
        )
        self.assertIsNone(item.target_unit_price)


class ProvisionalSchemaRemovedTests(AppTestCase):
    """The provisional order columns and table are dropped (migration 0059)."""

    def test_order_table_has_no_provisional_columns(self):
        with connection.cursor() as cursor:
            columns = {
                column.name
                for column in connection.introspection.get_table_description(
                    cursor, IndustryOrder._meta.db_table
                )
            }
        for name in ("starts_at", "started_at", "selection_notified_at"):
            self.assertNotIn(name, columns)

    def test_unfulfilled_items_table_is_gone(self):
        self.assertNotIn(
            "industry_industryorderunfulfilleditem",
            connection.introspection.table_names(),
        )
