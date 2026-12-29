"""GET "" - list all industry products with type, strategy, volume, relations.

Producers are loaded separately via GET /products/{id} (lazy on the products page).
"""

from typing import List

from industry.endpoints.products.schemas import (
    IndustryProductListItem,
    IndustryProductRef,
)
from industry.helpers.product_kinds import product_tab_and_kind
from industry.helpers.type_breakdown import (
    stored_blueprint_or_reaction_type_ids,
)
from industry.models import IndustryProduct

PATH = ""
METHOD = "get"
ROUTE_SPEC = {
    "summary": "List all industry products with strategy, volume, and relations (no producers)",
    "response": {200: List[IndustryProductListItem]},
}


def _refs(products):
    return [
        IndustryProductRef(
            id=p.id, type_id=p.eve_type_id, name=p.eve_type.name
        )
        for p in products
    ]


def get_products(request):
    products = (
        IndustryProduct.objects.select_related("eve_type__eve_group")
        .prefetch_related("supplied_for__eve_type", "supplies__eve_type")
        .order_by("eve_type__name")
    )
    kinds = {p.pk: product_tab_and_kind(p.eve_type) for p in products}
    # The list never waits on the SDE host for a recipe we don't store.
    blueprints = stored_blueprint_or_reaction_type_ids(
        p.eve_type_id for p in products
    )
    return [
        IndustryProductListItem(
            id=p.pk,
            type_id=p.eve_type_id,
            name=p.eve_type.name,
            strategy=p.strategy,
            tab=kinds[p.pk][0],
            kind=kinds[p.pk][1],
            volume=p.volume,
            blueprint_or_reaction_type_id=blueprints.get(p.eve_type_id),
            supplied_for=_refs(p.supplied_for.all()),
            supplies=_refs(p.supplies.all()),
        )
        for p in products
    ]
