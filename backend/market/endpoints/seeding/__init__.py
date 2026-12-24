"""Market seeding (#3886): what to bring, who is bringing it, what sold."""

from ninja import Router

from market.endpoints.seeding import get_orders, post_order
from market.endpoints.seeding.get_fit import router as get_fit_router
from market.endpoints.seeding.get_fits import router as get_fits_router
from market.endpoints.seeding.get_item import router as get_item_router
from market.endpoints.seeding.get_items import router as get_items_router
from market.endpoints.seeding.get_markets import router as get_markets_router
from market.endpoints.seeding.get_report import router as get_report_router
from market.endpoints.seeding.patch_order import router as patch_order_router
from market.endpoints.seeding.post_quote import router as post_quote_router

router = Router(tags=["Market"])
router.add_router("", get_markets_router)
router.add_router("", get_items_router)
router.add_router("", get_item_router)
router.add_router("", get_fits_router)
router.add_router("", get_fit_router)
router.add_router("", get_report_router)
router.add_router("", post_quote_router)
router.add_router("", patch_order_router)
# One router for both: Ninja answers 405 when two share a path.
router.add_api_operation(
    get_orders.PATH,
    ["GET"],
    get_orders.get_seeding_orders,
    **get_orders.ROUTE_SPEC
)
router.add_api_operation(
    post_order.PATH,
    ["POST"],
    post_order.post_seeding_order,
    **post_order.ROUTE_SPEC
)

__all__ = ["router"]
