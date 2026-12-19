"""EveFitting list/detail routes (mounted at /api/fittings/)."""

from ninja import Router

from authentication import AuthBearer

from fittings.endpoints.eve_fittings import (
    admin_endpoints,
    get_fitting_skill_plan,
    post_fitting_change_request,
)

from fittings.endpoints.eve_fittings.get_fitting import (
    PATH as get_fitting_path,
    ROUTE_SPEC as get_fitting_spec,
    get_fitting,
    METHOD as get_fitting_method,
)
from fittings.endpoints.eve_fittings.get_fittings import (
    PATH as get_fittings_path,
    ROUTE_SPEC as get_fittings_spec,
    get_fittings,
    METHOD as get_fittings_method,
)

router = Router(tags=["Ships"])

_ROUTES = (
    (get_fittings_method, get_fittings_path, get_fittings_spec, get_fittings),
    (get_fitting_method, get_fitting_path, get_fitting_spec, get_fitting),
    (
        get_fitting_skill_plan.METHOD,
        get_fitting_skill_plan.PATH,
        get_fitting_skill_plan.ROUTE_SPEC,
        get_fitting_skill_plan.get_fitting_skill_plan,
    ),
    (
        post_fitting_change_request.METHOD,
        post_fitting_change_request.PATH,
        post_fitting_change_request.ROUTE_SPEC,
        post_fitting_change_request.post_fitting_change_request,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)

# Administration and proposals (admin_endpoints.py): every route needs a login.
for method, path, view, responses in admin_endpoints.ROUTES:
    getattr(router, method)(path, auth=AuthBearer(), response=responses)(view)

__all__ = ["router"]
