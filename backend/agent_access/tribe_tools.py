"""Tribe groups' settings for assistants (#3850, step 4): the Discord channel
a group's posts go to.

Superusers only, here and on the website, so a chief can't look through
channels that aren't theirs. Saved by the website's own endpoint.
"""

from __future__ import annotations

from tribes.endpoints.publishing.patch_group_publishing import (
    patch_group_publishing,
)
from tribes.endpoints.publishing.schemas import TribeGroupPublishingPatch
from tribes.helpers.config import can_link_channel
from tribes.helpers.discord_channels import (
    DiscordChannelsUnavailable,
    channels_of_kind,
)
from tribes.models import TribeGroup

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .models import AgentArea
from .refusals import FITTING_VALUE, RuleRefused
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match

_WHO_SEES = (
    "The group's fleet pings, posts, events and any contract alerts go to "
    "this channel. Should everyone who can see it get them?"
)
CHANNEL = {
    "link": Action(
        ("Is this the group and the channel the pilot named?", _WHO_SEES),
        RIGHT_AWAY,
    ),
    "unlink": Action(
        ("Did the pilot ask to stop using the group's own channel?",),
        RIGHT_AWAY,
    ),
}


def _text_channels() -> dict[int, str]:
    try:
        channels = channels_of_kind("text", strict=True)
    except DiscordChannelsUnavailable:
        raise RuleRefused(
            FITTING_VALUE,
            "Discord didn't answer, so the channel can't be checked.",
            "the same call in a few minutes.",
        ) from None
    return {int(c["id"]): c["name"] for c in channels}


def _plan_channel(user, args: dict) -> Plan:
    group = (
        TribeGroup.objects.select_related("tribe")
        .filter(pk=args["group_id"])
        .first()
    )
    if group is None or not can_link_channel(user):
        raise misfit("There is no tribe group with that group_id to change.")
    channels = _text_channels()

    def words(channel_id: int | None) -> str:
        if channel_id:
            known = channels.get(channel_id)
            name = f"#{known}" if known else "not in the text channel list"
            return f"{name} ({channel_id})"
        if group.tribe.discord_channel_id:
            return f"the tribe's, {words(group.tribe.discord_channel_id)}"
        return "none"

    channel_id = None
    about = {}
    if args["action"] == "link":
        channel_id = one_match(
            "channel",
            need(args, "channel", "link").strip().removeprefix("#"),
            {str(i): (name, i) for i, name in channels.items()},
        )
        shared = [
            f"{other.tribe.name} / {other.name}"
            for other in TribeGroup.objects.select_related("tribe")
            .filter(discord_channel_id=channel_id)
            .exclude(pk=group.pk)
            .order_by("tribe__name", "name")
        ]
        if shared:
            about["also_the_channel_of"] = shared

    def now() -> str:
        return words(
            TribeGroup.objects.values_list(
                "discord_channel_id", flat=True
            ).get(pk=group.pk)
        )

    return Plan(
        target=f"Discord channel of {group.tribe.name} / {group.name}",
        before=words(group.discord_channel_id),
        after=words(channel_id),
        save=lambda: site_calls.call(
            user,
            patch_group_publishing,
            group_id=group.pk,
            payload=TribeGroupPublishingPatch(discord_channel_id=channel_id),
        ),
        now=now,
        about=about,
        old={"discord_channel_id": group.discord_channel_id},
    )


TRIBE_TOOLS = (
    ChangeTool(
        "set_group_channel",
        AgentArea.TRIBES,
        "For superusers. Link a tribe group to a text channel on our Discord server, where "
        "its fleet pings, posts and events go; unlink goes back to the "
        "tribe's channel. Changes nothing on Discord, such as who can see "
        "the channel. A channel made on Discord can take 10 minutes to be "
        "found.",
        {
            "group_id": whole_id("The group, from get_tribe, section groups."),
            "action": choice_of("What to do.", CHANNEL),
            "channel": text("For link: the channel's name or id.", 100),
        },
        ("group_id", "action"),
        "action",
        CHANNEL,
        _plan_channel,
        ("group_id", "action"),
    ),
)
