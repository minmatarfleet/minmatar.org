"""The jump planner's messages (docs/universe/jump-planner.md)."""

from __future__ import annotations

from app.links import jump_planner_url
from notifications.discord_buttons import link_button_components
from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

CYNO_ASK_KEY = "jumps.cyno_ask"


def _message(title: str, body: str, url: str = "") -> dict:
    embed = {"title": title, "description": body, "color": 0xB7321E}
    if url:
        embed["url"] = url
    return {"title": title, "body": body, "url": url, "discord_embed": embed}


def render_cyno_ask(ctx: dict) -> dict:
    title = f"Can you light a cyno in {ctx['system']} at {ctx['at']}?"
    body = (
        f"For {ctx['pilot']}'s {ctx['ship']}, with your {ctx['cyno_ship']} "
        f"in {ctx['system']}. Times are EVE time."
    )
    return {**_message(title, body), "asked_id": ctx["asked_id"]}


def _answer_cyno_ask(delivery, says_yes: bool) -> str:
    # pylint: disable=import-outside-toplevel
    from universe.jump.asks import answer

    return answer(delivery.user_id, delivery.payload.get("asked_id"), says_yes)


CYNO_ASK = register(
    NotificationType(
        key=CYNO_ASK_KEY,
        feature="jumps",
        label="Cyno requests",
        description=(
            "A Discord DM when a capital pilot asks for a cyno where one of "
            "your pilots has a ship for it."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_cyno_ask,
        ask_yes_no=True,
        yes_no_labels=("I'll light it", "Not this time"),
        on_answer=_answer_cyno_ask,
    )
)


def _still_waiting(systems: list[str]) -> str:
    if not systems:
        return "Every stop you asked for has a cyno."
    if len(systems) == 1:
        return f"{systems[0]} is still waiting for a yes."
    names = f"{', '.join(systems[:-1])} and {systems[-1]}"
    return f"{names} are still waiting for a yes."


def render_cyno_answer(ctx: dict) -> dict:
    where = f"in {ctx['system']} at {ctx['at']}"
    title = (
        f"{ctx['pilot']} will light your cyno {where}"
        if ctx["says_yes"]
        else f"{ctx['pilot']} can't light your cyno {where} after all"
    )
    url = jump_planner_url(ctx["query"])
    return {
        **_message(title, _still_waiting(ctx["waiting"]), url),
        "discord_components": link_button_components("Open your route", url),
    }


CYNO_ANSWER = register(
    NotificationType(
        key="jumps.cyno_answer",
        feature="jumps",
        label="Answers to your cyno requests",
        description="A Discord DM when a pilot says yes to a cyno you asked for.",
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_cyno_answer,
    )
)


def render_cyno_off(ctx: dict) -> dict:
    title = f"No cyno needed in {ctx['system']} at {ctx['at']}"
    return _message(title, f"{ctx['pilot']} took back the ask. Thanks anyway.")


CYNO_OFF = register(
    NotificationType(
        key="jumps.cyno_off",
        feature="jumps",
        label="Cynos no longer needed",
        description=(
            "A Discord DM when a cyno you said yes to isn't needed any more."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_cyno_off,
    )
)


def render_undock(ctx: dict) -> dict:
    title = f"Your {ctx['ship']} can undock in {ctx['system']}"
    url = jump_planner_url(ctx["query"])
    return {
        **_message(
            title,
            "The system fell or went frontline. It can close again.",
            url,
        ),
        "discord_components": link_button_components("Plan the jump", url),
    }


UNDOCK = register(
    NotificationType(
        key="jumps.undock",
        feature="jumps",
        label="Your capital can undock",
        description=(
            "A Discord DM when a capital you asked about can leave its "
            "station again."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_undock,
    )
)
