"""/api/universe/jump-planner endpoints, one per module."""

from ninja import Router

from universe.endpoints.jump_planner.delete_cyno_ask import router as unask
from universe.endpoints.jump_planner.get_cyno_pilots import router as pilots
from universe.endpoints.jump_planner.get_jump_route import router as route
from universe.endpoints.jump_planner.get_jump_ships import router as ships
from universe.endpoints.jump_planner.post_cyno_ask import router as ask
from universe.endpoints.jump_planner.post_undock_watch import router as watch
from universe.endpoints.jump_planner.put_cyno_pilot import router as pilot

router = Router(tags=["Universe"])
router.add_router("", ships)
router.add_router("", route)
router.add_router("", ask)
router.add_router("", unask)
router.add_router("", pilots)
router.add_router("", pilot)
router.add_router("", watch)

__all__ = ["router"]
