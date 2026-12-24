"""The arguments change tools take, and what they answer for a wrong one."""

from __future__ import annotations

import hashlib
from datetime import datetime

from .refusals import FITTING_VALUE, RuleRefused

# How times are read and shown.
EVE_TIME = "%Y-%m-%d %H:%M"
MAX_YEAR = 2100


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


def told_apart(value: str) -> str:
    """Saved text, told apart without repeating it: it can be long, and
    people wrote it, so a preview shows it apart from `current`."""
    if not value:
        return "empty"
    mark = hashlib.sha256(value.encode()).hexdigest()[:8]
    return f"{len(value):,} characters ({mark})"


def eve_time(value: str, name: str = "time") -> datetime:
    """A time as the site's forms take it, without a time zone."""
    try:
        when = datetime.strptime(" ".join(value.split()), EVE_TIME)
        if when.year > MAX_YEAR:
            raise ValueError("too far ahead")
        return when
    except ValueError as e:
        raise misfit(
            f"{name} is “{value[:40]}”. It must look like 2027-01-31 18:05, "
            "in EVE time."
        ) from e
