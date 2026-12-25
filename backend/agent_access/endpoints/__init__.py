"""The signed-in member's own AI assistants (account settings).

`/api/assistants/*`: the connected apps (OAuth sign-ins) and recent calls of
the member making the request, and nothing of anyone else's: an id that
isn't theirs is a 404, like one that doesn't exist. Listing and
disconnecting never need `agent.mcp.use`, so a member who lost the feature
can still disconnect everything.
"""

from ninja import Router

from agent_access.endpoints import (
    delete_assistant_app,
    get_assistant_ask,
    get_assistant_calls,
    get_assistants,
)

router = Router(tags=["AI assistants"])

_ROUTES = (
    (
        get_assistants.METHOD,
        get_assistants.PATH,
        get_assistants.ROUTE_SPEC,
        get_assistants.get_assistants,
    ),
    (
        delete_assistant_app.METHOD,
        delete_assistant_app.PATH,
        delete_assistant_app.ROUTE_SPEC,
        delete_assistant_app.delete_assistant_app,
    ),
    (
        get_assistant_calls.METHOD,
        get_assistant_calls.PATH,
        get_assistant_calls.ROUTE_SPEC,
        get_assistant_calls.get_assistant_calls,
    ),
    (
        get_assistant_ask.METHOD,
        get_assistant_ask.PATH,
        get_assistant_ask.ROUTE_SPEC,
        get_assistant_ask.get_assistant_ask,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)

__all__ = ["router"]
