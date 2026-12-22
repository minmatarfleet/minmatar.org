"""What to bring to a staging market: items, fits and the count of both."""

from ninja import Router

from market.endpoints.restock.get_restock_contracts import (
    router as get_restock_contracts_router,
)
from market.endpoints.restock.get_restock_count import (
    router as get_restock_count_router,
)
from market.endpoints.restock.get_restock_items import (
    router as get_restock_items_router,
)

router = Router(tags=["Market"])
router.add_router("", get_restock_items_router)
router.add_router("", get_restock_contracts_router)
router.add_router("", get_restock_count_router)

__all__ = ["router"]
