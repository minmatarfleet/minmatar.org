"""/api/universe/jump-planner endpoints, one per module."""

from ninja import Router

from universe.endpoints.jump_planner.get_jump_route import router as route
from universe.endpoints.jump_planner.get_jump_ships import router as ships

router = Router(tags=["Universe"])
router.add_router("", ships)
router.add_router("", route)

__all__ = ["router"]
