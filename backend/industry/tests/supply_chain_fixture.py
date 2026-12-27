"""Shared data for the supply chain tests: one product per tab, two pilots."""

from datetime import timedelta
from itertools import count

from django.contrib.auth.models import User
from django.core.cache import cache
from django.utils import timezone

from app.test import TestCase as AppTestCase
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterIndustryJob,
    EveCorporation,
    EveLocation,
    EvePlayer,
)
from eveuniverse.models import (
    EveCategory,
    EveGroup,
    EveIndustryActivityProduct,
    EveMarketPrice,
    EveType,
)
from industry.helpers.product_insights import compute_product_insights
from industry.models import IndustryProduct
from market.models import (
    EveMarketContract,
    EveMarketContractItem,
    EveMarketInferredSale,
)

ALLIANCE_ID = 99011978


class SupplyChainFixture(AppTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.now = timezone.now()
        self.ids = count(1)
        self.ship = self.make_type(990001, "Test Hull", 27, "Battleship", 6)
        self.other_ship = self.make_type(
            990005, "Other Hull", 26, "Cruiser", 6
        )
        self.component = self.make_type(
            990003, "Test Component", 334, "Construction Components", 17
        )
        self.mineral = self.make_type(34, "Tritanium", 18, "Mineral", 4)
        self.blueprint = self.make_type(
            990002, "Test Hull Blueprint", 107, "Battleship Blueprint", 9
        )
        self.formula = self.make_type(
            990006, "Test Reaction Formula", 1888, "Reaction Formulas", 9
        )
        self.recipe(self.blueprint, self.ship)
        self.product, self.component_product, self.mineral_product = (
            IndustryProduct.objects.create(
                eve_type=eve_type, strategy="imported"
            )
            for eve_type in (self.ship, self.component, self.mineral)
        )

        EveAlliance.objects.create(alliance_id=ALLIANCE_ID, name="Ours")
        self.corporation = EveCorporation.objects.create(
            corporation_id=3001, name="Build Corp"
        )
        self.main = self.pilot(2001, "Main Builder")
        self.alt = self.pilot(2002, "Builder Alt", user=self.main.user)
        EvePlayer.objects.create(
            nickname="builder",
            user=self.main.user,
            primary_character=self.main,
        )
        self.location = EveLocation.objects.create(
            location_id=6001,
            location_name="Amamake Freeport",
            solar_system_id=1,
            solar_system_name="Amamake",
            market_active=True,
        )

    def make_type(
        self, type_id, name, group_id, group_name, category_id, **kwargs
    ):
        category, _ = EveCategory.objects.get_or_create(
            id=category_id,
            defaults={"name": f"Category {category_id}", "published": True},
        )
        group, _ = EveGroup.objects.get_or_create(
            id=group_id,
            defaults={
                "name": group_name,
                "published": True,
                "eve_category": category,
            },
        )
        return EveType.objects.create(
            id=type_id, name=name, published=True, eve_group=group, **kwargs
        )

    def pilot(self, character_id, name, user=None, **kwargs):
        return EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            user=user or User.objects.create(username=name),
            alliance_id=ALLIANCE_ID,
            **kwargs,
        )

    def recipe(self, blueprint, product, activity=1, makes=1):
        EveIndustryActivityProduct.objects.create(
            eve_type=blueprint,
            activity_id=activity,
            product_eve_type=product,
            quantity=makes,
        )

    def price(self, eve_type, isk):
        EveMarketPrice.objects.create(eve_type=eve_type, average_price=isk)

    def ago(self, days):
        return self.now - timedelta(days=days)

    def job(self, model, days_ago, runs=1, pilot=None, **kwargs):
        job_id = next(self.ids)
        end = self.ago(days_ago)
        pilot = pilot or self.main
        owner = (
            {"character": pilot}
            if model is EveCharacterIndustryJob
            else {"corporation": self.corporation}
        )
        return model.objects.create(
            **{
                "job_id": job_id,
                "activity_id": 1,
                "blueprint_id": job_id,
                "blueprint_type_id": self.blueprint.id,
                "blueprint_location_id": 1,
                "facility_id": 1,
                "location_id": 1,
                "output_location_id": 1,
                "status": "delivered",
                "start_date": end - timedelta(hours=1),
                "end_date": end,
                "duration": 3600,
                "runs": runs,
                "installer_id": pilot.character_id,
                **owner,
                **kwargs,
            }
        )

    def sale(self, eve_type, units, price, days_ago=2):
        EveMarketInferredSale.objects.create(
            location=self.location,
            item=eve_type,
            quantity=units,
            price=price,
            inferred_at=self.ago(days_ago),
            reason="sellout",
        )

    def contract(self, units, price=100, days_ago=2, **kwargs):
        completed = None if days_ago is None else self.ago(days_ago)
        contract = EveMarketContract.objects.create(
            **{
                "id": next(self.ids),
                "status": "finished",
                "title": "",
                "price": price,
                "issuer_external_id": 1,
                "issued_at": completed,
                "completed_at": completed,
                **kwargs,
            }
        )
        for eve_type, quantity in units.items():
            EveMarketContractItem.objects.create(
                contract=contract,
                type_id=eve_type.id,
                quantity=quantity,
                is_included=True,
            )
        return contract

    def insights(self, eve_type):
        product = IndustryProduct.objects.get(eve_type=eve_type)
        return compute_product_insights(self.now)[product.pk]

    def way(self, eve_type, way):
        """(units, ISK) over the whole 90 days, not a month's average."""
        ways = {w["way"]: w for w in self.insights(eve_type)["moved"]["ways"]}
        return round(ways[way]["units"] * 3, 2), round(ways[way]["isk"] * 3, 2)
