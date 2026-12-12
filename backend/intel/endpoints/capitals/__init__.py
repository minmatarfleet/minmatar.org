"""Capital pilot intel for FCs, one endpoint per module."""

from ninja import Router

from intel.endpoints.capitals import (
    delete_target,
    get_pilots,
    get_targets,
    post_check,
    post_target,
)


def _router(*modules) -> Router:
    router = Router(tags=["Intel"])
    for module in modules:
        for handler in vars(module).values():
            route = getattr(handler, "route", None)
            if callable(handler) and route:
                method, path, spec = route
                getattr(router, method)(path, **spec)(handler)
    return router


capitals_router = _router(
    get_targets, post_target, delete_target, get_pilots, post_check
)

__all__ = ["capitals_router"]
