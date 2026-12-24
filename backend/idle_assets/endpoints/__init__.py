"""Assets nobody uses: the pages under /assets/ (docs/idle-assets.md)."""

from ninja import Router

from idle_assets.endpoints.get_mine import router as get_mine_router
from idle_assets.endpoints.get_mine_everything import (
    router as get_mine_everything_router,
)
from idle_assets.endpoints.put_privacy import router as put_privacy_router

router = Router(tags=["Idle assets"])
router.add_router("", get_mine_router)
router.add_router("", get_mine_everything_router)
router.add_router("", put_privacy_router)
