"""Reactions tracker router."""

from ninja import Router

from industry.endpoints.reactions.get_reactions import (
    PATH as get_reactions_path,
    ROUTE_SPEC as get_reactions_spec,
    get_reactions,
    METHOD as get_reactions_method,
)

router = Router(tags=["Industry - Reactions"])

_ROUTES = (
    (
        get_reactions_method,
        get_reactions_path,
        get_reactions_spec,
        get_reactions,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)

__all__ = ["router"]
