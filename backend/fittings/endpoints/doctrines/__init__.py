"""Doctrine routes (mounted at /api/doctrines/)."""

from ninja import Router

from fittings.endpoints.doctrines import (
    get_doctrine_board,
    get_doctrine_readiness,
    post_admin_doctrine,
    get_admin_retired_doctrines,
    put_admin_doctrine,
    post_admin_doctrine_protection,
    post_admin_doctrine_retire,
    post_admin_doctrine_restore,
    post_doctrine_proposal,
    post_doctrine_retire_proposal,
    get_doctrine_history,
    post_doctrine_history_restore,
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
        get_doctrine_board.METHOD,
        get_doctrine_board.PATH,
        get_doctrine_board.ROUTE_SPEC,
        get_doctrine_board.get_doctrine_board,
    ),
    (
        get_doctrine_readiness.METHOD,
        get_doctrine_readiness.PATH,
        get_doctrine_readiness.ROUTE_SPEC,
        get_doctrine_readiness.get_doctrine_readiness,
    ),
    (
        post_doctrine_change_request.METHOD,
        post_doctrine_change_request.PATH,
        post_doctrine_change_request.ROUTE_SPEC,
        post_doctrine_change_request.post_doctrine_change_request,
    ),
    (
        post_admin_doctrine.METHOD,
        post_admin_doctrine.PATH,
        post_admin_doctrine.ROUTE_SPEC,
        post_admin_doctrine.post_admin_doctrine,
    ),
    (
        get_admin_retired_doctrines.METHOD,
        get_admin_retired_doctrines.PATH,
        get_admin_retired_doctrines.ROUTE_SPEC,
        get_admin_retired_doctrines.get_admin_retired_doctrines,
    ),
    (
        put_admin_doctrine.METHOD,
        put_admin_doctrine.PATH,
        put_admin_doctrine.ROUTE_SPEC,
        put_admin_doctrine.put_admin_doctrine,
    ),
    (
        post_admin_doctrine_protection.METHOD,
        post_admin_doctrine_protection.PATH,
        post_admin_doctrine_protection.ROUTE_SPEC,
        post_admin_doctrine_protection.post_admin_doctrine_protection,
    ),
    (
        post_admin_doctrine_retire.METHOD,
        post_admin_doctrine_retire.PATH,
        post_admin_doctrine_retire.ROUTE_SPEC,
        post_admin_doctrine_retire.post_admin_doctrine_retire,
    ),
    (
        post_admin_doctrine_restore.METHOD,
        post_admin_doctrine_restore.PATH,
        post_admin_doctrine_restore.ROUTE_SPEC,
        post_admin_doctrine_restore.post_admin_doctrine_restore,
    ),
    (
        post_doctrine_proposal.METHOD,
        post_doctrine_proposal.PATH,
        post_doctrine_proposal.ROUTE_SPEC,
        post_doctrine_proposal.post_doctrine_proposal,
    ),
    (
        post_doctrine_retire_proposal.METHOD,
        post_doctrine_retire_proposal.PATH,
        post_doctrine_retire_proposal.ROUTE_SPEC,
        post_doctrine_retire_proposal.post_doctrine_retire_proposal,
    ),
    (
        get_doctrine_history.METHOD,
        get_doctrine_history.PATH,
        get_doctrine_history.ROUTE_SPEC,
        get_doctrine_history.get_doctrine_history,
    ),
    (
        post_doctrine_history_restore.METHOD,
        post_doctrine_history_restore.PATH,
        post_doctrine_history_restore.ROUTE_SPEC,
        post_doctrine_history_restore.post_doctrine_history_restore,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)


__all__ = ["router"]
