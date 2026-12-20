"""Member-only economy data: an outsider (a Discord login with no
affiliation) and an anonymous caller are refused; a community member is not."""

import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from app.test import TestCase as AppTestCase
from app.testing import make_community_member, make_token
from eveonline.models import EveCharacter, EveLocation
from industry.endpoints.orders.serialization import lp_stockpile_to_response
from industry.helpers.order_submit import delivery_locations
from industry.models import IndustryOrderItem
from industry.test_utils import create_industry_order
from eveuniverse.models import EveCategory, EveGroup, EveType


class MemberOnlyEconomyReadsTestCase(AppTestCase):
    PATHS = (
        "/api/industry/blueprints/",
        "/api/industry/blueprints/copies/copies",
        "/api/industry/blueprints/1",
        "/api/industry/planetary/planets",
        "/api/industry/planetary/harvest/1",
        "/api/industry/planetary/production/1",
        "/api/industry/orders/delivery-locations",
        "/api/industry/products/1/insights",
        "/api/market/fitting-buy-orders",
    )

    def setUp(self):
        super().setUp()
        self.client = Client()
        self.outsider = User.objects.create(username="outsider")
        self.outsider_token = make_token(self.outsider)
        make_community_member(self.user)

    def _status(self, path, token=None):
        headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
        return self.client.get(path, **headers).status_code

    def test_anonymous_is_turned_away(self):
        for path in self.PATHS:
            with self.subTest(path=path):
                self.assertIn(self._status(path), (401, 403))

    def test_outsider_is_turned_away(self):
        for path in self.PATHS:
            with self.subTest(path=path):
                self.assertEqual(self._status(path, self.outsider_token), 403)

    def test_member_is_not_turned_away(self):
        for path in self.PATHS:
            with self.subTest(path=path):
                self.assertNotEqual(self._status(path, self.token), 403)


class OrderClaimNeedsCommunityTestCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        category, _ = EveCategory.objects.get_or_create(
            id=1, defaults={"name": "Cat", "published": True}
        )
        group, _ = EveGroup.objects.get_or_create(
            id=1,
            defaults={
                "name": "Grp",
                "published": True,
                "eve_category": category,
            },
        )
        self.eve_type = EveType.objects.create(
            id=999701, name="Claim Thing", published=True, eve_group=group
        )
        self.outsider = User.objects.create(username="claim-outsider")
        self.character = EveCharacter.objects.create(
            character_id=999711,
            character_name="Outsider Alt",
            user=self.outsider,
        )
        self.order = create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
        )
        self.item = IndustryOrderItem.objects.create(
            order=self.order, eve_type=self.eve_type, quantity=3
        )

    def test_outsider_cannot_claim_a_line(self):
        response = self.client.post(
            f"/api/industry/orders/{self.order.pk}/orderitems/"
            f"{self.item.pk}/assignments",
            data=json.dumps(
                {"character_id": self.character.character_id, "quantity": 1}
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.outsider)}",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.item.assignments.exists())


class OrderPageContactsTestCase(AppTestCase):
    def test_lp_contacts_carry_no_discord_identity(self):
        class Contact:
            character_name = "Contact Main"
            discord_user_id = 123456789
            discord_username = "someone"

        class Row:
            account_id = 1
            account_name = "pot"
            loyalty_point_id = 1
            loyalty_point_name = "TLF"
            corporation_id = 2
            balance = 5
            contacts = [Contact()]
            character_id = None
            account_corporation_id = None

        contact = lp_stockpile_to_response(Row()).contacts[0]
        self.assertEqual(contact.character_name, "Contact Main")
        self.assertIsNone(contact.discord_user_id)
        self.assertEqual(contact.discord_username, "")


class LpLedgerGateTestCase(AppTestCase):
    def test_ledger_needs_the_manage_feature(self):
        client = Client()
        self.assertIn(
            client.get("/api/industry/loyalty/ledger").status_code, (401, 403)
        )
        make_community_member(self.user)
        response = client.get(
            "/api/industry/loyalty/ledger",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 403)


class PlannerCharacterOwnershipTestCase(AppTestCase):
    def test_another_pilots_character_is_refused(self):
        from industry.endpoints.planner.auth_helpers import (  # pylint: disable=import-outside-toplevel
            auth_required_for_character,
        )

        other = User.objects.create(username="other-pilot")
        EveCharacter.objects.create(
            character_id=999721, character_name="Theirs", user=other
        )
        EveCharacter.objects.create(
            character_id=999722, character_name="Mine", user=self.user
        )

        class Request:
            auth = self.user

        self.assertIsNone(auth_required_for_character(Request, None))
        self.assertIsNone(auth_required_for_character(Request, 999722))
        status, _ = auth_required_for_character(Request, 999721)
        self.assertEqual(status, 400)
        status, _ = auth_required_for_character(Request, 12345)
        self.assertEqual(status, 400)

        class Anon:
            auth = None

        self.assertEqual(auth_required_for_character(Anon, 999722)[0], 401)


class DeliveryLocationAudienceTestCase(AppTestCase):
    def test_a_viewer_gets_only_the_locations_they_may_see(self):
        for location_id, audience in (
            (11, EveLocation.AUDIENCE_PUBLIC),
            (12, EveLocation.AUDIENCE_GROUPS),
        ):
            EveLocation.objects.create(
                location_id=location_id,
                location_name=f"Dock {location_id}",
                solar_system_id=30002537,
                solar_system_name="Amamake",
                short_name=f"D{location_id}",
                industry_delivery=True,
                audience=audience,
            )
        make_community_member(self.user)
        ids = {loc.location_id for loc in delivery_locations(self.user)}
        self.assertEqual(ids, {11})
        everything = {loc.location_id for loc in delivery_locations()}
        self.assertEqual(everything, {11, 12})
