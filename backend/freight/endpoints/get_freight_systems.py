"""GET /systems - the delivery system bank."""

from typing import List

from ninja import Router

from authentication import AuthLenient
from freight.endpoints.freeform_common import system_schema
from freight.endpoints.schemas import FreightSystemResponse
from freight.models import FreightSystem

router = Router(tags=["Freight"])


@router.get(
    "/systems",
    auth=AuthLenient(),
    response=List[FreightSystemResponse],
    summary="Systems we deliver to",
)
def get_freight_systems(request):
    return [
        system_schema(system)
        for system in FreightSystem.objects.filter(active=True)
    ]
