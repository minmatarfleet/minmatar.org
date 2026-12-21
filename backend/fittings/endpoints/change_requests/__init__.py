"""Change-request review queue (mounted at /api/change-requests/)."""

from ninja import Router

from fittings.endpoints.change_requests import (
    get_change_request,
    get_change_requests,
    get_my_proposals,
    post_review_change_request,
    post_withdraw_proposal,
)

router = Router(tags=["Ships"])

_ROUTES = (
    (
        get_change_requests.METHOD,
        get_change_requests.PATH,
        get_change_requests.ROUTE_SPEC,
        get_change_requests.get_change_requests,
    ),
    (
        get_change_request.METHOD,
        get_change_request.PATH,
        get_change_request.ROUTE_SPEC,
        get_change_request.get_change_request,
    ),
    (
        post_review_change_request.METHOD,
        post_review_change_request.PATH,
        post_review_change_request.ROUTE_SPEC,
        post_review_change_request.post_review_change_request,
    ),
    (
        get_my_proposals.METHOD,
        get_my_proposals.PATH,
        get_my_proposals.ROUTE_SPEC,
        get_my_proposals.get_my_proposals,
    ),
    (
        post_withdraw_proposal.METHOD,
        post_withdraw_proposal.PATH,
        post_withdraw_proposal.ROUTE_SPEC,
        post_withdraw_proposal.post_withdraw_proposal,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)

__all__ = ["router"]
