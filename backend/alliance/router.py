from ninja import Router

from alliance.endpoints.landing import router as landing_router
from alliance.endpoints.trial import router as trial_router

router = Router(tags=["Alliance"])
router.add_router("landing", landing_router)
router.add_router("trial", trial_router)

__all__ = ["router"]
