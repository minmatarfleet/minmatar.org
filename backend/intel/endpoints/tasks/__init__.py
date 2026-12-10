"""The intel task API, one endpoint per module."""

from ninja import Router

from intel.endpoints.tasks import (
    get_activity,
    get_tasks,
    post_task_action,
    post_task_note,
    post_tasks,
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


# /activity before the /{task_id} routes.
tasks_router = _router(
    get_tasks, post_tasks, get_activity, post_task_action, post_task_note
)

__all__ = ["tasks_router"]
