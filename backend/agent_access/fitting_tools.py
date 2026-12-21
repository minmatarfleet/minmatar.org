"""Doctrine and fitting tools for the pilot MCP: the Readiness chief's work.

Readiness owns doctrines, fittings and skill plans; its chief reviews the
changes pilots propose. These tools are offered to whoever has the
`fittings.doctrine.approve` feature (the Readiness tribe's chief by default,
and superusers), and each calls the same endpoint function the website
calls, so the website's rules apply unchanged: `review_change_request`
still checks the reviewer's right for that request's tier, and refuses a
request that is no longer pending.

Input schemas stay flat (one level, simple types) so ChatGPT, Gemini and
Claude all accept them: `tests/test_pilot_tools_schema.py`.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import List

from pydantic import TypeAdapter, ValidationError

from app.errors import ErrorResponse
from fittings.endpoints.change_requests.get_change_requests import (
    get_change_requests,
)
from fittings.endpoints.change_requests.post_review_change_request import (
    post_review_change_request,
)
from fittings.endpoints.change_requests.schemas import (
    MAX_NOTE_CHARS,
    ChangeRequestResponse,
    ReviewRequest,
)
from fittings.endpoints.doctrines.get_doctrine import get_doctrine
from fittings.endpoints.doctrines.get_doctrines import get_doctrines
from fittings.endpoints.doctrines.schemas import DoctrineResponse
from fittings.endpoints.eve_fittings.get_fitting import get_fitting
from fittings.endpoints.eve_fittings.schemas import FittingResponse
from groups.helpers.feature_access import can_use_feature

REVIEW_FEATURE = "fittings.doctrine.approve"

ROLES = ("primary", "secondary", "support", "utility", "alts", "capitals")


def is_readiness_chief(user) -> bool:
    """May review doctrine and fitting changes (the Readiness chief)."""
    return can_use_feature(user, REVIEW_FEATURE)


def _site_request(user):
    return SimpleNamespace(auth=user, user=user)


def _answer(result, schema):
    """(output, error) from an endpoint function's return value."""
    if isinstance(result, tuple) and len(result) == 2:
        status, body = result
        if status != 200:
            if isinstance(body, ErrorResponse):
                return None, body.detail
            return None, (body or {}).get("detail", "Refused")
        result = body
    adapter = TypeAdapter(schema)
    return (
        adapter.dump_python(adapter.validate_python(result), mode="json"),
        "",
    )


def list_doctrines(user, args: dict):  # pylint: disable=unused-argument
    output, error = _answer(
        get_doctrines(_site_request(user)), List[DoctrineResponse]
    )
    if error:
        return None, error
    doctrines = [
        {
            "id": doctrine["id"],
            "name": doctrine["name"],
            "type": doctrine["type"],
            "updated_at": doctrine["updated_at"],
            "fittings": {
                role: [
                    {"id": fitting["id"], "name": fitting["name"]}
                    for fitting in doctrine[f"{role}_fittings"]
                ]
                for role in ROLES
                if doctrine[f"{role}_fittings"]
            },
        }
        for doctrine in output
    ]
    return {"doctrines": doctrines}, ""


def doctrine_tool(user, args: dict):
    return _answer(
        get_doctrine(_site_request(user), args["doctrine_id"]),
        DoctrineResponse,
    )


def fitting_tool(user, args: dict):
    return _answer(
        get_fitting(_site_request(user), args["fitting_id"]), FittingResponse
    )


def list_change_requests(user, args: dict):
    status = "pending" if args.get("status", "pending") == "pending" else "all"
    output, error = _answer(
        get_change_requests(_site_request(user), status=status),
        List[ChangeRequestResponse],
    )
    return ({"change_requests": output} if not error else None), error


def review_change_request(user, args: dict):
    try:
        payload = ReviewRequest(
            action=args["action"], review_note=args.get("review_note", "")
        )
    except ValidationError:
        return None, "Invalid arguments"
    return _answer(
        post_review_change_request(
            _site_request(user), args["kind"], args["request_id"], payload
        ),
        ChangeRequestResponse,
    )


_ID = {"type": "integer", "minimum": 1}

# (name, description, properties, required, handler, read_only)
TOOL_SPECS = [
    (
        "list_doctrines",
        "The alliance's live doctrines: name, type, and each role's "
        "fittings (id and name). Use get_doctrine or get_fitting for the "
        "details.",
        {},
        [],
        list_doctrines,
        True,
    ),
    (
        "get_doctrine",
        "One doctrine with every fitting by role (EFT included), its "
        "description, SIGs and market locations. Retired doctrines too.",
        {"doctrine_id": {**_ID, "description": "The doctrine's id."}},
        ["doctrine_id"],
        doctrine_tool,
        True,
    ),
    (
        "get_fitting",
        "One fitting: EFT, description, pods, fleet role, tags and refits.",
        {"fitting_id": {**_ID, "description": "The fitting's id."}},
        ["fitting_id"],
        fitting_tool,
        True,
    ),
    (
        "list_change_requests",
        "Doctrine and fitting changes pilots proposed, newest first, each "
        "with its diff against the live version and whether you may review "
        "it. Pending only by default.",
        {
            "status": {
                "type": "string",
                "enum": ["pending", "all"],
                "description": "pending (default), or all for the latest 25 "
                "of each kind.",
            }
        },
        [],
        list_change_requests,
        True,
    ),
    (
        "review_change_request",
        "Approve or reject a pending doctrine or fitting change request. "
        "Approving changes the live doctrine or fitting. Only after the "
        "pilot asked for this exact decision.",
        {
            "kind": {
                "type": "string",
                "enum": ["doctrine", "fitting"],
                "description": "From list_change_requests.",
            },
            "request_id": {**_ID, "description": "From list_change_requests."},
            "action": {"type": "string", "enum": ["approve", "reject"]},
            "review_note": {
                "type": "string",
                "maxLength": MAX_NOTE_CHARS,
                "description": "Why, shown to the pilot who proposed it.",
            },
        },
        ["kind", "request_id", "action"],
        review_change_request,
        False,
    ),
]
