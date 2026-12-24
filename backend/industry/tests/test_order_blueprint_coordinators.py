"""Tests for order blueprint coordinators."""

import json
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from eveuniverse.models import (
    EveCategory,
    EveGroup,
    EveType,
)

from app.test import TestCase as AppTestCase
from app.testing import make_community_member
from industry.helpers.order_coordinator_materials import (
    validate_coordinator_eve_type_ids,
)
from industry.models import (
    IndustryOrderBlueprintCoordinator,
    IndustryOrderItem,
)
from industry.test_utils import create_industry_order
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)

TLIB_CORP_ID = 1000182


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


class BlueprintCoordinatorApiTestCase(AppTestCase):
    """POST/PATCH/DELETE blueprint coordinators and order detail payload."""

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
        self.character = EveCharacter.objects.get_or_create(
            character_id=911001,
            defaults={"character_name": "Coord Pilot", "user": self.user},
        )[0]
        set_primary_character(self.user, self.character)
        self.eve_type = EveType.objects.create(
            id=911201,
            name="Coord Ship A",
            published=True,
            eve_group=self.eve_group,
        )
        self.eve_type_b = EveType.objects.create(
            id=911202,
            name="Coord Ship B",
            published=True,
            eve_group=self.eve_group,
        )
        self.order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        IndustryOrderItem.objects.create(
            order=self.order, eve_type=self.eve_type, quantity=5
        )
        IndustryOrderItem.objects.create(
            order=self.order, eve_type=self.eve_type_b, quantity=3
        )
        _acknowledge_orders_onboarding(self.user)

    def test_validate_rejects_types_not_on_order(self):
        err = validate_coordinator_eve_type_ids(self.order, [999999])
        self.assertIsNotNone(err)
        self.assertIn("999999", err)

    def test_post_creates_coordinator(self):
        response = self.client.post(
            f"/api/industry/orders/{self.order.pk}/blueprint-coordinators",
            data=json.dumps(
                {
                    "character_id": self.character.character_id,
                    "eve_type_ids": [self.eve_type.id],
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data["character_id"], self.character.character_id)
        self.assertEqual(len(data["eve_types"]), 1)
        self.assertEqual(data["eve_types"][0]["eve_type_id"], self.eve_type.id)
        self.assertEqual(
            IndustryOrderBlueprintCoordinator.objects.filter(
                order=self.order
            ).count(),
            1,
        )

    def test_post_upserts_same_character(self):
        url = f"/api/industry/orders/{self.order.pk}/blueprint-coordinators"
        self.client.post(
            url,
            data=json.dumps(
                {
                    "character_id": self.character.character_id,
                    "eve_type_ids": [self.eve_type.id],
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        response = self.client.post(
            url,
            data=json.dumps(
                {
                    "character_id": self.character.character_id,
                    "eve_type_ids": [self.eve_type.id, self.eve_type_b.id],
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(response.json()["eve_types"]), 2)
        self.assertEqual(
            IndustryOrderBlueprintCoordinator.objects.filter(
                order=self.order
            ).count(),
            1,
        )

    def test_multiple_coordinators_allowed(self):
        other_user = self.user.__class__.objects.create(username="other_coord")
        other_char = EveCharacter.objects.create(
            character_id=911002,
            character_name="Other Coord",
            user=other_user,
        )
        IndustryOrderBlueprintCoordinator.objects.create(
            order=self.order, character=self.character
        ).eve_types.set([self.eve_type])
        IndustryOrderBlueprintCoordinator.objects.create(
            order=self.order, character=other_char
        ).eve_types.set([self.eve_type_b])
        self.assertEqual(
            IndustryOrderBlueprintCoordinator.objects.filter(
                order=self.order
            ).count(),
            2,
        )

    def test_post_rejects_foreign_character(self):
        other_user = self.user.__class__.objects.create(username="foreign")
        foreign = EveCharacter.objects.create(
            character_id=911003,
            character_name="Foreign",
            user=other_user,
        )
        response = self.client.post(
            f"/api/industry/orders/{self.order.pk}/blueprint-coordinators",
            data=json.dumps(
                {
                    "character_id": foreign.character_id,
                    "eve_type_ids": [self.eve_type.id],
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 403)

    def test_post_rejects_types_not_on_order(self):
        response = self.client.post(
            f"/api/industry/orders/{self.order.pk}/blueprint-coordinators",
            data=json.dumps(
                {
                    "character_id": self.character.character_id,
                    "eve_type_ids": [self.eve_type.id, 999888],
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 400)

    def test_patch_and_delete(self):
        coordinator = IndustryOrderBlueprintCoordinator.objects.create(
            order=self.order, character=self.character
        )
        coordinator.eve_types.set([self.eve_type])

        patch_response = self.client.patch(
            f"/api/industry/orders/{self.order.pk}/blueprint-coordinators/"
            f"{coordinator.pk}",
            data=json.dumps({"eve_type_ids": [self.eve_type_b.id]}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(
            patch_response.status_code, 200, patch_response.content
        )
        self.assertEqual(
            patch_response.json()["eve_types"][0]["eve_type_id"],
            self.eve_type_b.id,
        )

        delete = self.client.delete(
            f"/api/industry/orders/{self.order.pk}/blueprint-coordinators/"
            f"{coordinator.pk}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(delete.status_code, 204)
        self.assertFalse(
            IndustryOrderBlueprintCoordinator.objects.filter(
                pk=coordinator.pk
            ).exists()
        )

    @patch("industry.helpers.loyalty_store.sync_loyalty_store_offers")
    def test_order_detail_includes_coordinators(self, mock_sync):
        coordinator = IndustryOrderBlueprintCoordinator.objects.create(
            order=self.order, character=self.character
        )
        coordinator.eve_types.set([self.eve_type])
        response = self.client.get(f"/api/industry/orders/{self.order.pk}")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("blueprint_coordinators", data)
        self.assertEqual(len(data["blueprint_coordinators"]), 1)
        self.assertEqual(
            data["blueprint_coordinators"][0]["character_id"],
            self.character.character_id,
        )
        self.assertEqual(
            data["blueprint_coordinators"][0]["eve_types"][0]["eve_type_id"],
            self.eve_type.id,
        )
