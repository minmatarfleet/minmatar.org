"""Applications endpoints, one module per route (composed into
applications.router)."""

from ninja import Router

from applications.endpoints import get_application_activity

router = Router(tags=["Applications"])

for module in (get_application_activity,):
    handler = getattr(module, module.__name__.rsplit(".", 1)[1])
    getattr(router, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(handler)
