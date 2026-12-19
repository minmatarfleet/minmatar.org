"""Doctrine routes (mounted at /api/doctrines/)."""

from ninja import Router

from authentication import AuthBearer

from fittings.endpoints.doctrines import (
    admin_endpoints,
    post_doctrine_change_request,
)

from fittings.endpoints.doctrines.get_doctrine import (
    PATH as get_doctrine_path,
    ROUTE_SPEC as get_doctrine_spec,
    get_doctrine,
    METHOD as get_doctrine_method,
)
from fittings.endpoints.doctrines.get_doctrines import (
    PATH as get_doctrines_path,
    ROUTE_SPEC as get_doctrines_spec,
    get_doctrines,
    METHOD as get_doctrines_method,
)
from fittings.endpoints.doctrines.get_market_locations_with_doctrines import (
    PATH as get_market_locations_path,
    ROUTE_SPEC as get_market_locations_spec,
    get_market_locations_with_doctrines,
    METHOD as get_market_locations_method,
)

router = Router(tags=["Ships"])

_ROUTES = (
    (
        get_doctrines_method,
        get_doctrines_path,
        get_doctrines_spec,
        get_doctrines,
    ),
    (
        get_market_locations_method,
        get_market_locations_path,
        get_market_locations_spec,
        get_market_locations_with_doctrines,
    ),
    (get_doctrine_method, get_doctrine_path, get_doctrine_spec, get_doctrine),
    (
        post_doctrine_change_request.METHOD,
        post_doctrine_change_request.PATH,
        post_doctrine_change_request.ROUTE_SPEC,
        post_doctrine_change_request.post_doctrine_change_request,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)

# Administration and proposals (admin_endpoints.py): every route needs a login.
for method, path, view, responses in admin_endpoints.ROUTES:
    getattr(router, method)(path, auth=AuthBearer(), response=responses)(view)

__all__ = ["router"]
