"""/api/universe/structures endpoints, one per module.

Mounted beside ``universe.router``, whose structure schema they answer with.
"""

from ninja import Router

from universe.endpoints.put_structure_condition import router as condition
from universe.endpoints.put_structure_target import router as target

router = Router(tags=["Universe"])
router.add_router("", target)
router.add_router("", condition)

__all__ = ["router"]
