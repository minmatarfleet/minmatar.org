"""Industry planning tools for the pilot MCP (read-only).

Each tool calls the same endpoint function the website's planner calls
(`industry/endpoints/planner/`), with the same inputs and results, only
without HTTP. Nothing here writes: no ESI writes, no site writes, no
orders. A `character_id` (skills for the refine rate) must be one of the
signed-in pilot's own characters; any other is refused, and counted
toward revoking the sign-in, like a tool the pilot isn't offered.

Input schemas stay flat (one level, simple types) so ChatGPT, Gemini and
Claude all accept them: `tests/test_pilot_tools_schema.py`.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Callable, List

from pydantic import TypeAdapter, ValidationError

from app.errors import ErrorResponse
from eveonline.models import EveCharacter
from industry.endpoints.planner.get_facilities import get_facilities
from industry.endpoints.planner.get_facility import get_facility
from industry.endpoints.planner.get_invention_quote import (
    MAX_QUOTE_QUANTITY,
    get_invention_quote,
)
from industry.endpoints.planner.get_system_industry import (
    get_system_industry,
)
from industry.endpoints.planner.post_plan import post_plan
from industry.endpoints.planner.post_refine_rate import post_refine_rate
from industry.endpoints.planner.schemas import (
    FacilityDetailSchema,
    FacilitySummarySchema,
    PlanInventionSchema,
    PlanInventionSkillsSchema,
    PlanRequestSchema,
    PlanResponseSchema,
    RefineRateRequestSchema,
    RefineRateResponseSchema,
    SystemIndustrySchema,
)

MAX_STOCK_PASTE = 20000


class CharacterRefused(Exception):
    """A character that isn't the signed-in pilot's own."""


def _own_character(user, character_id) -> None:
    if character_id is None:
        return
    if not EveCharacter.objects.filter(
        user=user, character_id=character_id
    ).exists():
        raise CharacterRefused("Unknown character_id")


def _site_request(user):
    """What the planner's endpoint functions read from a request: the
    signed-in user as `auth`."""
    return SimpleNamespace(auth=user, user=user)


def _answer(result, schema):
    """(output, error) from an endpoint function's return value."""
    if isinstance(result, tuple) and len(result) == 2:
        status, body = result
        if isinstance(body, ErrorResponse):
            return None, body.detail
        if status == 200:
            result = body
    if isinstance(result, ErrorResponse):
        return None, result.detail
    adapter = TypeAdapter(schema)
    return (
        adapter.dump_python(adapter.validate_python(result), mode="json"),
        "",
    )


def _pick(args: dict, names) -> dict:
    return {n: args[n] for n in names if args.get(n) is not None}


def plan_industry_job(user, args: dict):
    _own_character(user, args.get("character_id"))
    skills = _pick(args, ("science_1", "science_2", "encryption"))
    values = _pick(
        args,
        (
            "product_type_id",
            "quantity",
            "blueprint_me",
            "blueprint_te",
            "facility_key",
            "build_fuel_blocks",
            "compressed",
            "character_id",
            "use_reprocessing_implants",
            "stock_paste",
            "max_runs_per_job",
            "blueprint_source",
            "decryptor",
            "invention_source_type_id",
            "bpc_me",
            "bpc_te",
        ),
    )
    if skills:
        values["invention_skills"] = PlanInventionSkillsSchema(**skills)
    try:
        payload = PlanRequestSchema(**values)
    except ValidationError:
        return None, "Invalid arguments"
    return _answer(post_plan(_site_request(user), payload), PlanResponseSchema)


def quote_invention(user, args: dict):
    values = _pick(
        args,
        (
            "quantity",
            "facility_key",
            "decryptor",
            "source_type_id",
            "science_1",
            "science_2",
            "encryption",
        ),
    )
    result = get_invention_quote(
        _site_request(user), args["type_id"], **values
    )
    return _answer(result, PlanInventionSchema)


def list_industry_facilities(user, args: dict):
    request = _site_request(user)
    key = args.get("facility_key")
    if key is not None:
        return _answer(get_facility(request, key), FacilityDetailSchema)
    output, error = _answer(
        get_facilities(request), List[FacilitySummarySchema]
    )
    # structuredContent is an object in MCP: wrap the list.
    return ({"facilities": output} if not error else None), error


def system_industry_tool(user, args: dict):
    return _answer(
        get_system_industry(_site_request(user), args["system_id"]),
        SystemIndustrySchema,
    )


def get_refine_rate(user, args: dict):
    _own_character(user, args.get("character_id"))
    try:
        payload = RefineRateRequestSchema(
            **_pick(
                args,
                (
                    "facility_key",
                    "character_id",
                    "use_reprocessing_implants",
                ),
            )
        )
    except ValidationError:
        return None, "Invalid arguments"
    return _answer(
        post_refine_rate(_site_request(user), payload),
        RefineRateResponseSchema,
    )


# Tool definitions ---------------------------------------------------------

_FACILITY = {
    "type": "string",
    "description": (
        "Facility key from list_industry_facilities. Default amamake."
    ),
    "maxLength": 64,
}
_CHARACTER = {
    "type": "integer",
    "description": (
        "One of your own characters, to use its skills. Optional."
    ),
    "minimum": 1,
}
_SKILL = {"type": "integer", "minimum": 0, "maximum": 5}
_INVENTION = {
    "decryptor": {
        "type": "string",
        "description": "Decryptor name, none, or auto (default).",
        "maxLength": 64,
    },
    "science_1": {
        **_SKILL,
        "description": "First science skill level, 0-5. Default 5.",
    },
    "science_2": {
        **_SKILL,
        "description": "Second science skill level, 0-5. Default 5.",
    },
    "encryption": {
        **_SKILL,
        "description": "Encryption skill level, 0-5. Default 4.",
    },
}

# name, description, properties, required, handler
TOOL_SPECS: list[tuple[str, str, dict, list, Callable]] = [
    (
        "plan_industry_job",
        "Plan the manufacture and reaction jobs for a product at an "
        "alliance freeport, as the site's industry planner does: jobs, "
        "shopping list, job costs, taxes and total cost. Read-only: it "
        "creates no orders and changes nothing.",
        {
            "product_type_id": {
                "type": "integer",
                "description": "EVE type id of the product.",
                "minimum": 1,
            },
            "quantity": {
                "type": "integer",
                "description": "Units to make. Default 1.",
                "minimum": 1,
                "maximum": 10000000,
            },
            "facility_key": _FACILITY,
            "blueprint_me": {
                "type": "number",
                "description": "Material efficiency percent, 0-10.",
                "minimum": 0,
                "maximum": 10,
            },
            "blueprint_te": {
                "type": "number",
                "description": "Time efficiency percent, 0-20.",
                "minimum": 0,
                "maximum": 20,
            },
            "build_fuel_blocks": {
                "type": "boolean",
                "description": "Build fuel blocks instead of buying them.",
            },
            "compressed": {
                "type": "boolean",
                "description": "Also plan compressed ore and ice.",
            },
            "character_id": _CHARACTER,
            "use_reprocessing_implants": {
                "type": "boolean",
                "description": "Assume reprocessing implants.",
            },
            "stock_paste": {
                "type": "string",
                "description": (
                    "Pasted inventory to subtract from the shopping list."
                ),
                "maxLength": MAX_STOCK_PASTE,
            },
            "max_runs_per_job": {
                "type": "integer",
                "description": "Split jobs longer than this many runs.",
                "minimum": 1,
            },
            "blueprint_source": {
                "type": "string",
                "description": (
                    "T2/T3 only: invent a copy, or use a supplied BPC."
                ),
                "enum": ["invent", "supplied_bpc"],
            },
            "invention_source_type_id": {
                "type": "integer",
                "description": "T2/T3 only: blueprint or relic to invent from.",
                "minimum": 1,
            },
            "bpc_me": {
                "type": "number",
                "description": "Supplied BPC material efficiency percent.",
                "minimum": 0,
                "maximum": 10,
            },
            "bpc_te": {
                "type": "number",
                "description": "Supplied BPC time efficiency percent.",
                "minimum": 0,
                "maximum": 20,
            },
            **_INVENTION,
        },
        ["product_type_id"],
        plan_industry_job,
    ),
    (
        "quote_invention",
        "Quote invention for a T2 or T3 product: chance, copies, expected "
        "attempts, cost per unit and the alternatives. Read-only.",
        {
            "type_id": {
                "type": "integer",
                "description": "EVE type id of the T2 or T3 product.",
                "minimum": 1,
            },
            "quantity": {
                "type": "integer",
                "description": "Units wanted. Default 1.",
                "minimum": 1,
                "maximum": MAX_QUOTE_QUANTITY,
            },
            "facility_key": _FACILITY,
            "source_type_id": {
                "type": "integer",
                "description": "Blueprint or relic to invent from. Optional.",
                "minimum": 1,
            },
            **_INVENTION,
        },
        ["type_id"],
        quote_invention,
    ),
    (
        "list_industry_facilities",
        "The alliance freeports the planner can cost at: system, "
        "structures, fittings and taxes. Give facility_key for one "
        "facility's detail with live cost indices.",
        {"facility_key": _FACILITY},
        [],
        list_industry_facilities,
    ),
    (
        "get_system_industry",
        "A system's industry cost indices (manufacturing and reaction) "
        "and its freeport profile, if it has one.",
        {
            "system_id": {
                "type": "integer",
                "description": "EVE solar system id.",
                "minimum": 1,
            }
        },
        ["system_id"],
        system_industry_tool,
    ),
    (
        "get_refine_rate",
        "The reprocessing yield at a facility, optionally with one of "
        "your characters' skills and implants.",
        {
            "facility_key": _FACILITY,
            "character_id": _CHARACTER,
            "use_reprocessing_implants": {
                "type": "boolean",
                "description": "Assume reprocessing implants.",
            },
        },
        [],
        get_refine_rate,
    ),
]
