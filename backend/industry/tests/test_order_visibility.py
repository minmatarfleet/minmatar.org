"""Orders are public; where they deliver and the campaign they are for are
shown only to viewers who may know about them."""

from django.contrib.auth.models import User
from django.test import Client
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from app.testing import auth_headers, make_community_member
from campaigns.tests.helpers import make_campaign
from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveCorporationContract,
    EveLocation,
)
from industry.helpers.build_packs import BUILD_ALLIANCE_ID
from industry.models import IndustryOrderItem
from industry.test_utils import create_industry_order

ORDERS = "/api/industry/orders"
HIDDEN = "Kamela - Quiet Yard"


class OrderVisibilityTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        category = EveCategory.objects.create(id=1, name="C", published=True)
        group = EveGroup.objects.create(
            id=1, name="G", published=True, eve_category=category
        )
        eve_type = EveType.objects.create(
            id=999401, name="Thing", published=True, eve_group=group
        )
        self.location = self.make_location(
            1000401, HIDDEN, EveLocation.AUDIENCE_ALLIANCE
        )
        self.campaign = make_campaign(slug="quiet-war", undisclosed=True)
        owner = User.objects.create(username="orderer")
        self.order = create_industry_order(
            needed_by="2030-01-01",
            character=EveCharacter.objects.create(
                character_id=777401, character_name="Orderer", user=owner
            ),
            location=self.location,
            campaign=self.campaign,
        )
        self.item = IndustryOrderItem.objects.create(
            order=self.order, eve_type=eve_type, quantity=1
        )
        self.outsider = User.objects.create(username="outsider")
        self.member = User.objects.create(username="member")
        make_community_member(self.member)
        self.boss = User.objects.create(username="boss", is_superuser=True)

    def make_location(self, location_id, name, audience):
        return EveLocation.objects.create(
            location_id=location_id,
            location_name=name,
            short_name=name,
            solar_system_id=30003067,
            solar_system_name="Kamela",
            audience=audience,
        )

    def get(self, path, user=None):
        headers = auth_headers(user) if user else {}
        response = self.client.get(f"{ORDERS}{path}", **headers)
        self.assertEqual(200, response.status_code, response.content)
        return response

    def test_a_delivery_location_is_named_to_its_audience_only(self):
        for path in ("", f"/{self.order.id}", "/profit-summary"):
            for user in (None, self.outsider):
                with self.subTest(path=path, user=user):
                    self.assertNotIn(
                        HIDDEN, self.get(path, user).content.decode()
                    )
            with self.subTest(path=path, user="member"):
                self.assertIn(
                    HIDDEN, self.get(path, self.member).content.decode()
                )
        # The order itself stays listed, without a location.
        (row,) = self.get("").json()
        self.assertEqual(self.order.id, row["id"])
        self.assertIsNone(row["location"])
        (row,) = self.get("/profit-summary").json()["orders"]
        self.assertEqual("Unknown", row["location_label"])

    def test_a_public_location_is_named_to_everyone(self):
        self.location.audience = EveLocation.AUDIENCE_PUBLIC
        self.location.save()
        self.assertEqual(
            HIDDEN, self.get("").json()[0]["location"]["location_name"]
        )
        detail = self.get(f"/{self.order.id}").json()
        self.assertEqual(HIDDEN, detail["location"]["location_name"])

    def test_a_deleted_location_keeps_its_name_and_audience(self):
        self.location.delete()
        for path in ("", f"/{self.order.id}"):
            with self.subTest(path=path):
                self.assertNotIn(HIDDEN, self.get(path).content.decode())
                self.assertIn(
                    HIDDEN, self.get(path, self.member).content.decode()
                )

    def test_an_expired_sign_in_still_reads_the_public_list(self):
        response = self.client.get(ORDERS, HTTP_AUTHORIZATION="Bearer stale")
        self.assertEqual(200, response.status_code)
        self.assertNotIn(HIDDEN, response.content.decode())

    def test_claiming_does_not_name_a_hidden_location(self):
        path = f"/{self.order.id}/claim-characters"
        self.assertEqual(
            "", self.get(path, self.outsider).json()["location_name"]
        )
        self.assertEqual(
            HIDDEN, self.get(path, self.member).json()["location_name"]
        )

    def test_a_pack_contract_names_its_location_to_its_audience_only(self):
        EveCorporationContract.objects.create(
            contract_id=1,
            corporation=EveCorporation.objects.create(
                corporation_id=9001, name="Builders"
            ),
            title="Thing BPC pack",
            type="item_exchange",
            status="outstanding",
            issuer_id=777401,
            assignee_id=BUILD_ALLIANCE_ID,
            start_location_id=self.location.location_id,
        )
        path = f"/{self.order.id}/orderitems/{self.item.id}/build-packs"
        (pack,) = self.get(path).json()
        self.assertIsNone(pack["location_name"])
        (pack,) = self.get(path, self.member).json()
        self.assertEqual(HIDDEN, pack["location_name"])

    def test_the_campaign_is_named_to_those_who_may_know_it(self):
        path = f"/{self.order.id}"
        for user in (None, self.outsider, self.member):
            with self.subTest(user=user):
                detail = self.get(path, user).json()
                self.assertIsNone(detail["campaign_slug"])
                self.assertIsNone(detail["campaign_id"])
        self.assertEqual(
            "quiet-war", self.get(path, self.boss).json()["campaign_slug"]
        )

        self.campaign.undisclosed = False
        self.campaign.status = "draft"
        self.campaign.save()
        self.assertIsNone(self.get(path).json()["campaign_slug"])
        self.campaign.status = "active"
        self.campaign.save()
        self.assertEqual("quiet-war", self.get(path).json()["campaign_slug"])
