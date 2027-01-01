"""Order manager tools: delivery locations and catalog pricing."""

from ninja import Router

from industry.endpoints.manage import (
    get_delivery_locations,
    get_location_candidates,
    get_pricing,
    patch_delivery_location,
    patch_pricing,
    post_delivery_location,
    post_pricing,
)

router = Router(tags=["Industry - Manage"])

_ROUTES = (
    get_delivery_locations,
    get_location_candidates,
    post_delivery_location,
    patch_delivery_location,
    get_pricing,
    post_pricing,
    patch_pricing,
)
for module in _ROUTES:
    handler = getattr(module, module.__name__.rsplit(".", maxsplit=1)[-1])
    getattr(router, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(handler)

__all__ = ["router"]
