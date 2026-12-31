"""Gate for the endpoints that answer everyone from one cache."""

import functools

from market.helpers.contract_access import contracts_denied


def contracts_only(view_func):
    """403 before the cache for a viewer who may not see contracts."""

    @functools.wraps(view_func)
    def wrapper(request, *args, **kwargs):
        denied = contracts_denied(request.user)
        if denied:
            return denied
        return 200, view_func(request, *args, **kwargs)

    return wrapper
