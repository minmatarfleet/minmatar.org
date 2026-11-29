from ninja import Router

from users.endpoints import (
    delete_me_deletion,
    get_me_deletion,
    post_me_deletion,
)
from users.endpoints.get_me_gates import router as get_me_gates_router

router = Router(tags=["Authentication"])
router.add_router("", get_me_gates_router)

# The deletion endpoints share a path, so they go on one router: ninja
# answers 405 when a second router repeats a path with another method.
deletion_router = Router(tags=["Authentication"])
for endpoint in (get_me_deletion, post_me_deletion, delete_me_deletion):
    view = getattr(endpoint, endpoint.__name__.rsplit(".", 1)[-1])
    getattr(deletion_router, endpoint.METHOD)(
        endpoint.PATH, **endpoint.ROUTE_SPEC
    )(view)
router.add_router("", deletion_router)

__all__ = ["router"]
