"""The arguments change tools take, and what they answer for a wrong one."""

from __future__ import annotations

from .refusals import FITTING_VALUE, RuleRefused


def text(description: str, longest: int = 200) -> dict:
    return {
        "type": "string",
        "description": description,
        "maxLength": longest,
    }


def whole_id(description: str) -> dict:
    return {
        "type": "integer",
        "description": description,
        "minimum": 1,
        "maximum": 2**63 - 1,
    }


def choice_of(description: str, options) -> dict:
    return {
        "type": "string",
        "description": description,
        "enum": list(options),
    }


def misfit(problem: str) -> RuleRefused:
    return RuleRefused(
        FITTING_VALUE, problem, "the same call with that put right."
    )


def need(args: dict, name: str, verb: str) -> str:
    """An argument this action can't do without."""
    value = args.get(name)
    if isinstance(value, str) and value.strip():
        return value
    raise misfit(f"{verb} needs {name}.")
