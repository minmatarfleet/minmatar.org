"""Tests for industry.helpers.blueprint_sde."""

import copy
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase
from eveuniverse.models import (
    EveCategory,
    EveGroup,
    EveIndustryActivityDuration,
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveType,
)

from industry.helpers.blueprint_sde import (
    load_missing_blueprints,
    refresh_changed_blueprints,
)
from industry.helpers.type_breakdown import get_blueprint_or_reaction_type_id
from industry.models import IndustryProduct, Strategy

TFI_TYPE_ID = 95632
TFI_BP_TYPE_ID = 95637
TRITANIUM = 34
SKILL = 3380

TFI_BLUEPRINT = {
    "_key": TFI_BP_TYPE_ID,
    "activities": {
        "copying": {"time": 12000},
        "manufacturing": {
            "materials": [{"quantity": 3640000, "typeID": TRITANIUM}],
            "products": [{"quantity": 1, "typeID": TFI_TYPE_ID}],
            "skills": [{"level": 1, "typeID": SKILL}],
            "time": 15000,
        },
    },
    "maxProductionLimit": 10,
}
OTHER_BLUEPRINT = {
    "_key": 999002,
    "activities": {
        "manufacturing": {
            "products": [{"quantity": 1, "typeID": 999001}],
            "time": 10,
        }
    },
}


def _with_materials(materials):
    """The Tornado Fleet Issue blueprint with other materials."""
    blueprint = copy.deepcopy(TFI_BLUEPRINT)
    blueprint["activities"]["manufacturing"]["materials"] = [
        {"quantity": quantity, "typeID": type_id}
        for type_id, quantity in materials.items()
    ]
    return blueprint


class BlueprintSdeTests(TestCase):
    def setUp(self):
        ship = EveCategory.objects.create(id=6, name="Ship", published=True)
        bc = EveGroup.objects.create(
            id=419,
            name="Combat Battlecruiser",
            eve_category=ship,
            published=True,
        )
        bpc = EveCategory.objects.create(
            id=9, name="Blueprint", published=True
        )
        bpg = EveGroup.objects.create(
            id=105,
            name="Battlecruiser Blueprint",
            eve_category=bpc,
            published=True,
        )
        mat = EveCategory.objects.create(id=4, name="Material", published=True)
        misc = EveGroup.objects.create(
            id=18, name="Mineral", eve_category=mat, published=True
        )
        self.tfi = EveType.objects.create(
            id=TFI_TYPE_ID,
            name="Tornado Fleet Issue",
            eve_group=bc,
            published=True,
        )
        EveType.objects.create(
            id=TFI_BP_TYPE_ID,
            name="Tornado Fleet Issue Blueprint",
            eve_group=bpg,
            published=True,
        )
        EveType.objects.create(
            id=TRITANIUM, name="Tritanium", eve_group=misc, published=True
        )
        EveType.objects.create(
            id=SKILL, name="Industry", eve_group=misc, published=True
        )
        with patch(
            "industry.tasks.ensure_loyalty_store_offers_for_product_task.delay"
        ):
            IndustryProduct.objects.create(
                eve_type=self.tfi, strategy=Strategy.IMPORTED
            )

    def _load(self, rows, load=load_missing_blueprints):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "blueprints.jsonl").write_text(
                "\n".join(json.dumps(r) for r in rows), encoding="utf8"
            )
            return load(tmp)

    def _refresh(self, rows):
        return self._load(rows, refresh_changed_blueprints)

    def _materials(self):
        return dict(
            EveIndustryActivityMaterial.objects.filter(
                eve_type_id=TFI_BP_TYPE_ID, activity_id=1
            ).values_list("material_eve_type_id", "quantity")
        )

    def test_loads_a_blueprint_the_mirror_lacks(self):
        self.assertEqual(self._load([TFI_BLUEPRINT, OTHER_BLUEPRINT]), 1)
        self.assertEqual(
            get_blueprint_or_reaction_type_id(self.tfi), TFI_BP_TYPE_ID
        )
        material = EveIndustryActivityMaterial.objects.get(
            eve_type_id=TFI_BP_TYPE_ID, activity_id=1
        )
        self.assertEqual(material.quantity, 3640000)
        # Types nobody builds or orders are left alone.
        self.assertFalse(
            EveIndustryActivityProduct.objects.filter(
                eve_type_id=999002
            ).exists()
        )

    def test_skips_products_that_already_have_a_recipe(self):
        self._load([TFI_BLUEPRINT])
        self.assertEqual(self._load([TFI_BLUEPRINT]), 0)
        self.assertEqual(
            EveIndustryActivityProduct.objects.filter(
                product_eve_type_id=TFI_TYPE_ID
            ).count(),
            1,
        )

    def test_loads_every_reaction_formula(self):
        """The reactions tracker prices every formula, wanted or not."""
        for type_id, name in (
            (16670, "Crystallite Alloy"),
            (46166, "Crystallite Alloy Reaction Formula"),
        ):
            EveType.objects.create(
                id=type_id,
                name=name,
                eve_group=EveGroup.objects.get(id=18),
                published=True,
            )
        formula = {
            "_key": 46166,
            "activities": {
                "reaction": {
                    "materials": [{"quantity": 100, "typeID": TRITANIUM}],
                    "products": [{"quantity": 200, "typeID": 16670}],
                    "time": 10800,
                }
            },
        }
        self.assertEqual(self._load([formula, OTHER_BLUEPRINT]), 1)
        product = EveIndustryActivityProduct.objects.get(
            eve_type_id=46166, activity_id=11
        )
        self.assertEqual(product.quantity, 200)
        self.assertEqual(self._load([formula]), 0)

    def test_refreshes_a_recipe_ccp_changed(self):
        """A new quantity, a dropped material and the new build time."""
        old = _with_materials({TRITANIUM: 3640000, SKILL: 30})
        self._load([old])
        new = _with_materials({TRITANIUM: 1200000})
        new["activities"]["manufacturing"]["time"] = 9000
        self.assertEqual(self._refresh([new, OTHER_BLUEPRINT]), 1)
        self.assertEqual(self._materials(), {TRITANIUM: 1200000})
        self.assertEqual(
            EveIndustryActivityDuration.objects.get(
                eve_type_id=TFI_BP_TYPE_ID, activity_id=1
            ).time,
            9000,
        )
        self.assertEqual(
            get_blueprint_or_reaction_type_id(self.tfi), TFI_BP_TYPE_ID
        )
        # Nothing left to change, and no new blueprint was added.
        self.assertEqual(self._refresh([new, OTHER_BLUEPRINT]), 0)
        self.assertFalse(
            EveIndustryActivityProduct.objects.filter(
                eve_type_id=999002
            ).exists()
        )

    def test_refresh_keeps_the_recipe_when_a_material_is_unknown(self):
        """Leaving the material out would make the hull look too cheap."""
        self._load([TFI_BLUEPRINT])
        new = _with_materials({TRITANIUM: 1200000, 999003: 5})
        self.assertEqual(self._refresh([new]), 0)
        self.assertEqual(self._materials(), {TRITANIUM: 3640000})

    def test_refresh_keeps_a_recipe_ccp_no_longer_lists(self):
        self._load([TFI_BLUEPRINT])
        emptied = {"_key": TFI_BP_TYPE_ID, "activities": {}}
        self.assertEqual(self._refresh([emptied]), 0)
        self.assertEqual(self._refresh([OTHER_BLUEPRINT]), 0)
        self.assertEqual(self._materials(), {TRITANIUM: 3640000})

    def test_refresh_clears_stored_breakdowns_with_the_product(self):
        self._load([TFI_BLUEPRINT])
        tree = {
            "type_id": TFI_TYPE_ID,
            "children": [{"type_id": TRITANIUM, "children": []}],
        }
        products = IndustryProduct.objects
        products.filter(eve_type=self.tfi).update(breakdown=tree)
        other = EveType.objects.get(id=TRITANIUM)
        products.bulk_create(
            [
                IndustryProduct(
                    eve_type=other,
                    strategy=Strategy.IMPORTED,
                    breakdown={"type_id": TRITANIUM, "children": []},
                )
            ]
        )
        self._refresh([_with_materials({TRITANIUM: 1200000})])
        self.assertIsNone(products.get(eve_type=self.tfi).breakdown)
        self.assertIsNotNone(products.get(eve_type=other).breakdown)
