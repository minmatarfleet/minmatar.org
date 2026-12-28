"""GET /settings – public buyback program info."""

from ninja import Router

from buyback.endpoints.schemas import (
    BuybackAcceptedItemResponse,
    BuybackDemandProduct,
    BuybackLocationResponse,
    BuybackRateRules,
    BuybackSettingsResponse,
)
from buyback.models import (
    BUYBACK_CORPORATION_ID,
    BuybackAcceptedItem,
    EveBuybackSettings,
)
from eveonline.models import EveLocation

router = Router(tags=["Buyback"])


def _location(loc: EveLocation) -> BuybackLocationResponse:
    return BuybackLocationResponse(
        location_id=loc.location_id,
        name=loc.location_name,
        short_name=loc.short_name or loc.location_name,
        type_id=loc.type_id,
    )


@router.get(
    "/settings",
    description="Buyback program info: what we buy, rates, location.",
    response=BuybackSettingsResponse,
)
def get_settings(request):
    settings = EveBuybackSettings.load()
    location = _location(settings.location) if settings.location_id else None

    active = bool(settings.active and location)
    rates = settings.rates()

    return BuybackSettingsResponse(
        active=active,
        assignee_name=settings.assignee_name,
        corporation_id=BUYBACK_CORPORATION_ID,
        location=location,
        locations=[_location(loc) for loc in settings.accepted_locations()],
        accepted_categories=settings.accepted_categories,
        accepted_items=[
            BuybackAcceptedItemResponse(
                type_id=item.eve_type_id,
                name=item.eve_type.name,
                category=item.category,
                in_demand=item.in_demand,
                demand_status=item.demand_status,
                demand_quantity=item.demand_quantity,
                demand_products=[
                    BuybackDemandProduct(**product)
                    for product in item.demand_products
                ],
                stockpile_quantity=item.stockpile_quantity,
            )
            for item in BuybackAcceptedItem.objects.filter(active=True)
            .select_related("eve_type")
            .order_by("category", "eve_type__name")
        ],
        rate_rules=BuybackRateRules(
            ore_refine=rates["ore_refine"],
            demand_jita_buy=rates["demand_jita_buy"],
            surplus_jita_buy=rates["surplus_jita_buy"],
        ),
        exclusions=settings.exclusions,
        discord_thread_url=settings.discord_thread_url,
        leading_text=settings.leading_text,
    )
