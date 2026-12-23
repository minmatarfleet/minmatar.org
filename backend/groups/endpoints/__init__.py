"""Who can see a feature, mounted at /api/features/."""

from ninja import Router

from groups.endpoints import (
    delete_audience_pilot,
    get_audience,
    get_audience_candidates,
    patch_audience,
    post_audience_pilot,
)

router = Router(tags=["Features"])

# One router: GET and PATCH share a path.
for module, view in (
    (get_audience, get_audience.get_audience),
    (patch_audience, patch_audience.patch_audience),
    (
        get_audience_candidates,
        get_audience_candidates.get_audience_candidates,
    ),
    (post_audience_pilot, post_audience_pilot.post_audience_pilot),
    (delete_audience_pilot, delete_audience_pilot.delete_audience_pilot),
):
    getattr(router, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(view)

__all__ = ["router"]
