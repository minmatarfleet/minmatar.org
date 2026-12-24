"""Assets nobody uses: the pages under /assets/ (docs/idle-assets.md)."""

from ninja import Router

from idle_assets.endpoints import (
    get_exports,
    get_organizers,
    post_export,
    post_organizer,
)
from idle_assets.endpoints.delete_organizer import (
    router as delete_organizer_router,
)
from idle_assets.endpoints.get_access import router as get_access_router
from idle_assets.endpoints.get_capital_pilots import (
    router as get_capital_pilots_router,
)
from idle_assets.endpoints.get_capitals import router as get_capitals_router
from idle_assets.endpoints.get_doctrine_ship_pilots import (
    router as get_doctrine_ship_pilots_router,
)
from idle_assets.endpoints.get_doctrine_ships import (
    router as get_doctrine_ships_router,
)
from idle_assets.endpoints.get_export import router as get_export_router
from idle_assets.endpoints.get_mine import router as get_mine_router
from idle_assets.endpoints.get_mine_everything import (
    router as get_mine_everything_router,
)
from idle_assets.endpoints.get_needed_item_pilots import (
    router as get_needed_item_pilots_router,
)
from idle_assets.endpoints.get_needed_items import (
    router as get_needed_items_router,
)
from idle_assets.endpoints.post_ask import router as post_ask_router
from idle_assets.endpoints.post_ask_answer import (
    router as post_ask_answer_router,
)
from idle_assets.endpoints.post_export_stop import (
    router as post_export_stop_router,
)
from idle_assets.endpoints.post_offer_accept import (
    router as post_offer_accept_router,
)
from idle_assets.endpoints.put_privacy import router as put_privacy_router

router = Router(tags=["Idle assets"])
# The fixed paths first: the rest start with a scope's name.
router.add_router("", get_mine_router)
router.add_router("", get_mine_everything_router)
router.add_router("", put_privacy_router)
router.add_router("", get_access_router)
router.add_router("", post_ask_answer_router)
# One router for both: Ninja answers 405 when two share a path.
router.add_api_operation(
    get_organizers.PATH,
    ["GET"],
    get_organizers.get_organizers,
    **get_organizers.ROUTE_SPEC,
)
router.add_api_operation(
    post_organizer.PATH,
    ["POST"],
    post_organizer.post_organizer,
    **post_organizer.ROUTE_SPEC,
)
router.add_router("", delete_organizer_router)
router.add_api_operation(
    get_exports.PATH,
    ["GET"],
    get_exports.get_exports,
    **get_exports.ROUTE_SPEC,
)
router.add_api_operation(
    post_export.PATH,
    ["POST"],
    post_export.post_export,
    **post_export.ROUTE_SPEC,
)
router.add_router("", get_export_router)
router.add_router("", post_export_stop_router)
router.add_router("", post_offer_accept_router)
router.add_router("", get_capitals_router)
router.add_router("", get_capital_pilots_router)
router.add_router("", get_doctrine_ships_router)
router.add_router("", get_doctrine_ship_pilots_router)
router.add_router("", get_needed_items_router)
router.add_router("", get_needed_item_pilots_router)
router.add_router("", post_ask_router)
