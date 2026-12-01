"""GET /manage/pricing/preview - a sample freeform haul at the saved
settings, as checkout would break it down."""

from typing import Optional

from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.pricing_common import (
    PricingPreview,
    PricingPreviewLeg,
)
from freight.helpers.freeform import (
    STANDARD,
    FreightQuoteError,
    bank_systems,
    freeform_price,
    isotope_price,
    jump_path,
)
from freight.models import FreightPricingSettings

PATH = "/manage/pricing/preview"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Sample freeform quote at the saved pricing settings",
    "auth": AuthBearer(),
    "response": {
        200: PricingPreview,
        400: ErrorResponse,
        403: ErrorResponse,
    },
}

# Jita to Huola: the haul the checkout designs use.
DEFAULT_LANE = (30000142, 30003067)
DEFAULT_COLLATERAL = 3_500_000_000


def _lane(systems, origin_id, destination_id):
    if origin_id in systems and destination_id in systems:
        return origin_id, destination_id
    if all(sid in systems for sid in DEFAULT_LANE):
        return DEFAULT_LANE
    ids = sorted(sid for sid, s in systems.items() if s.has_position)
    return (ids[0], ids[-1]) if len(ids) > 1 else (None, None)


def get_manage_pricing_preview(
    request,
    origin_system_id: Optional[int] = None,
    destination_system_id: Optional[int] = None,
    collateral: int = DEFAULT_COLLATERAL,
):
    if not can_manage(request.user):
        return forbidden()
    systems = bank_systems()
    origin_id, destination_id = _lane(
        systems, origin_system_id, destination_system_id
    )
    if origin_id is None or origin_id == destination_id:
        return 400, ErrorResponse.new("Not enough delivery systems")
    settings = FreightPricingSettings.load()
    price = isotope_price()
    collateral = max(0, collateral)
    try:
        path = jump_path(
            systems[origin_id],
            systems[destination_id],
            settings,
            price=price,
            systems=systems,
        )
    except FreightQuoteError as error:
        return 400, ErrorResponse.new(error.message)
    _, parts = freeform_price(
        path, 0, collateral, service=STANDARD, settings=settings, price=price
    )
    fuel = parts["fuel_out"] + parts["fuel_back"]
    midpoints = parts["cynos"] + parts["highsec"]
    return 200, PricingPreview(
        origin_system_id=origin_id,
        origin_system_name=systems[origin_id].name,
        destination_system_id=destination_id,
        destination_system_name=systems[destination_id].name,
        collateral=collateral,
        fuel=fuel,
        fuel_out=parts["fuel_out"],
        fuel_back=parts["fuel_back"],
        out_ly=round(path.total_ly, 2),
        return_ly=round(
            (
                sum(leg.ly for leg in path.return_legs)
                if parts["fuel_back"]
                else 0
            ),
            2,
        ),
        midpoints=midpoints,
        cynos=path.cynos,
        highsec=parts["highsec"],
        legs=[
            PricingPreviewLeg(
                from_system_name=leg.origin.name,
                to_system_name=leg.destination.name,
                ly=round(leg.ly, 2),
            )
            for leg in path.legs
        ],
        cargo=parts["hauler_pay"],
        collateral_fee=parts["collateral"],
        reward=parts["volume_cost"] + parts["collateral"],
    )
