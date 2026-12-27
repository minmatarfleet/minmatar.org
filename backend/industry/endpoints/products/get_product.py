"""GET /products/{product_id} - full detail for one industry product."""

from app.errors import ErrorResponse
from authentication import AuthLenient
from groups.helpers.feature_access import is_community_member
from industry.endpoints.products.schemas import (
    CharacterProducerRef,
    CorporationProducerRef,
    IndustryProductDetail,
    IndustryProductRef,
    ProductMaterial,
)
from industry.helpers.producers import get_producers_for_types
from industry.helpers.product_kinds import product_tab_and_kind
from industry.helpers.stored_data import stored_data
from industry.helpers.type_breakdown import get_recipe_materials
from industry.models import IndustryProduct

PATH = "{int:product_id}"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Industry product detail: what it is made from, relations, and for members who produces it",
    "auth": AuthLenient(),
    "response": {
        200: IndustryProductDetail,
        404: ErrorResponse,
    },
}


def _refs(products):
    return [
        IndustryProductRef(
            id=p.id, type_id=p.eve_type_id, name=p.eve_type.name
        )
        for p in products
    ]


def _made_from(eve_type) -> tuple[list[ProductMaterial], int]:
    """The recipe's inputs for one run, and how many units a run makes."""
    materials, units_per_run = get_recipe_materials(eve_type)
    product_ids = dict(
        IndustryProduct.objects.filter(
            eve_type_id__in=[m.id for m, _ in materials]
        ).values_list("eve_type_id", "pk")
    )
    return [
        ProductMaterial(
            type_id=material.id,
            name=material.name,
            quantity=quantity,
            product_id=product_ids.get(material.id),
        )
        for material, quantity in materials
    ], units_per_run


def get_product(request, product_id: int):
    try:
        product = (
            IndustryProduct.objects.filter(pk=product_id)
            .select_related("eve_type__eve_group")
            .prefetch_related("supplied_for__eve_type", "supplies__eve_type")
            .get()
        )
    except IndustryProduct.DoesNotExist:
        return 404, ErrorResponse(
            detail=f"Industry product {product_id} not found."
        )
    by_type = {}
    # Who makes what, and for how much ISK, is for members.
    if is_community_member(request.user):
        by_type = get_producers_for_types([product.eve_type_id]).get(
            product.eve_type_id, {}
        )
    # A page view never waits on the SDE host for a recipe we don't store.
    with stored_data():
        made_from, units_per_run = _made_from(product.eve_type)
        blueprint_type_id = product.blueprint_or_reaction_type_id
    tab, kind = product_tab_and_kind(product.eve_type)
    return 200, IndustryProductDetail(
        id=product.pk,
        type_id=product.eve_type_id,
        name=product.eve_type.name,
        strategy=product.strategy,
        tab=tab,
        kind=kind,
        volume=product.volume,
        blueprint_or_reaction_type_id=blueprint_type_id,
        supplied_for=_refs(product.supplied_for.all()),
        supplies=_refs(product.supplies.all()),
        made_from=made_from,
        units_per_run=units_per_run,
        character_producers=[
            CharacterProducerRef(
                id=c["id"],
                name=c["name"],
                total_value_isk=c.get("total_value_isk", 0.0),
            )
            for c in by_type.get("character_producers", [])
        ],
        corporation_producers=[
            CorporationProducerRef(
                id=c["id"],
                name=c["name"],
                total_value_isk=c.get("total_value_isk", 0.0),
            )
            for c in by_type.get("corporation_producers", [])
        ],
    )
