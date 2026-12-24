"""What change tools share: a value as one line of text, and a plan that
edits some fields of one thing on the site."""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from typing import Any, Callable

from pydantic import ValidationError

from .arguments import misfit
from .rules import Plan

LONGEST_SHOWN = 200
# A list is what the pilot reads to see what goes and what comes.
LONGEST_LIST = 1500


def shown(value) -> str:
    """A value on one line. Long text goes by its start, its length and a
    fingerprint, so a change anywhere in it still shows."""
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(item) for item in value)
        if len(value) <= LONGEST_LIST:
            return value or "none"
    text = " ".join(str("" if value is None else value).split())
    if len(text) <= LONGEST_SHOWN:
        return text or "none"
    mark = hashlib.sha256(str(value).encode()).hexdigest()[:8]
    return f"{text[:80]}… ({len(str(value))} characters, {mark})"


def whole(value) -> str:
    """All of a value, for whoever has to approve it."""
    if isinstance(value, (list, tuple)):
        return "\n".join(str(item) for item in value) or "none"
    return shown(value) if isinstance(value, bool) else str(value) or "none"


def fields_text(values: dict[str, Any]) -> str:
    return "; ".join(f"{name}: {shown(v)}" for name, v in values.items())


def edit(
    target: str,
    read: Callable[[], dict],
    changes: dict[str, Any],
    save: Callable[[], object],
    also: tuple[str, ...] = (),
    in_full: bool = False,
    more_to_read: str = "",
    **more,
) -> Plan:
    """Change these fields. `read` answers every field as it is saved.
    `also` names fields that must not move meanwhile, such as whether a post
    is published: they are shown, and stay as they are. `in_full` is for a
    change someone else approves: they read all of the new text, and
    `more_to_read` that isn't itself a change."""
    if not changes:
        raise misfit("It says nothing to change.")
    before = read()

    def text(values: dict) -> str:
        return fields_text({name: values[name] for name in (*also, *changes)})

    after = short = text({**before, **changes})
    if in_full and short != text(before):
        after = "\n".join(f"{n}: {whole(v)}" for n, v in changes.items())
        if more_to_read:
            after = f"{after}\n{more_to_read}"

    def now() -> str:
        value = text(read())
        return after if value == short else value

    return Plan(
        target=target,
        before=text(before),
        after=after,
        save=save,
        now=now,
        old={name: before[name] for name in changes},
        **more,
    )


def given(args: dict, *names: str) -> dict[str, str]:
    """The text arguments that were sent, without spaces around them."""
    return {name: args[name].strip() for name in names if name in args}


def listed(text: str) -> list[str]:
    """Comma-separated text as a list."""
    return [part.strip() for part in text.split(",") if part.strip()]


def body_of(schema, **values):
    """The website's own form, filled in. What doesn't fit it is refused as
    a wrong argument, not as our error."""
    try:
        return schema(**values)
    except ValidationError as e:
        first = e.errors()[0]
        where = " ".join(str(part) for part in first["loc"])
        raise misfit(f"{where}: {first['msg']}") from e


def a_date(args: dict, name: str) -> date | None:
    value = args.get(name, "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise misfit(f"{name} is a date, such as 2027-01-05.") from None


def eve_moment(args: dict, name: str) -> datetime:
    """A time argument. Without an offset it is EVE time (UTC)."""
    try:
        moment = datetime.fromisoformat(
            args[name].strip().replace("Z", "+00:00")
        )
    except ValueError:
        raise misfit(
            f"{name} is a date and time in EVE time, such as "
            "2027-01-05 20:00."
        ) from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def eve_time(moment: datetime | None) -> str:
    if moment is None:
        return "none"
    return f"{moment.astimezone(timezone.utc):%Y-%m-%d %H:%M} EVE time"
