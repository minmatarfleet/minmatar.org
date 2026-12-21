"""Tax changes pilots suggest (/api/structures/locations/...), one endpoint
per module."""

from ninja import Router

from .post_approve_tax_request import router as approve_router
from .post_decline_tax_request import router as decline_router
from .post_tax_request import router as submit_router

router = Router(tags=["Structure browser"])
router.add_router("", submit_router)
router.add_router("", approve_router)
router.add_router("", decline_router)

__all__ = ["router"]
