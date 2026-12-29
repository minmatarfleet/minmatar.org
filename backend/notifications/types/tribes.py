"""Tribe notification type definitions and renderers."""

from __future__ import annotations

from notifications.discord_buttons import link_button_components
from notifications.discord_format import feature_color
from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

TRIBE_MEMBERSHIP_REQUESTED_KEY = "tribes.membership_requested"


def render_membership_requested(ctx: dict) -> dict:
    group_name = ctx["group_name"]
    tribe_name = ctx["tribe_name"]
    applicant = ctx["applicant"]
    url = ctx.get("url") or ""
    title = "New tribe membership application"
    # The Review button opens the group's members page, where the pending
    # applications are listed. Without a url there is nowhere to link.
    where = (
        "Review it on the group's members page."
        if url
        else "Review it on the group's page on the website."
    )
    discord_message = (
        f"**{title}** for **{group_name}** ({tribe_name}): "
        f"{applicant} has applied. {where}"
    )
    payload = {
        "title": title,
        "body": f"{applicant} applied to {group_name} ({tribe_name}).",
        "url": url,
        "discord_message": discord_message,
    }
    if url:
        payload["discord_components"] = link_button_components("Review", url)
    return payload


TRIBE_MEMBERSHIP_REQUESTED = register(
    NotificationType(
        key=TRIBE_MEMBERSHIP_REQUESTED_KEY,
        feature="tribes",
        label="Applications to a group I lead",
        description=(
            "Ping me when a pilot applies to a tribe group I am chief of."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        # Discord on, as before; web push is opt-in.
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: False,
        },
        render=render_membership_requested,
        supports_topic_subscription=False,
    )
)


TRIBE_INVITED_KEY = "tribes.invited"
TRIBE_INVITE_ANSWERED_KEY = "tribes.invite_answered"


def render_invited(ctx: dict) -> dict:
    """The invite DM: who asked, the group, the note, and two buttons.

    Open invite links to the group page (the pilot picks characters there);
    Decline is a bot button. ``discord_components`` replaces the usual
    Mark as read button.
    """
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.invitation_discord import invite_components

    group_name = ctx["group_name"]
    tribe_name = ctx["tribe_name"]
    inviter = ctx["inviter"]
    note = (ctx.get("note") or "").strip()
    url = ctx.get("url") or ""
    title = f"You’re invited to {group_name}"
    body = (
        f"{inviter} invited you to join {group_name} in the {tribe_name} "
        "tribe. No application needed: open the invite, pick your "
        "characters and you’re in."
    )
    description = (
        f"**{inviter}** invited you to join **{group_name}** in the "
        f"{tribe_name} tribe. No application needed: open the invite, pick "
        "your characters and you’re in."
    )
    if note:
        description += f"\n> {note}"
    fields = []
    if ctx.get("requirements"):
        fields.append(
            {"name": "Group needs", "value": ctx["requirements"][:1024]}
        )
    if ctx.get("expires"):
        fields.append({"name": "Expires", "value": ctx["expires"]})
    embed = {
        "author": {"name": "Tribes"},
        "color": feature_color("tribes"),
        "title": title,
        "description": description,
    }
    if url:
        embed["url"] = url
    if fields:
        embed["fields"] = fields
    return {
        "title": title,
        "body": body,
        "url": url,
        "discord_message": description,
        "discord_embed": embed,
        "discord_components": invite_components(ctx["invitation_id"], url),
    }


def render_invite_answered(ctx: dict) -> dict:
    group_name = ctx["group_name"]
    pilot = ctx["pilot"]
    if ctx.get("outcome") == "accepted":
        title = f"{pilot} joined {group_name}"
        body = (
            f"{pilot} accepted your invite. They have the {group_name} "
            "Discord role now."
        )
    else:
        title = f"{pilot} declined your invite to {group_name}"
        reinvite = ctx.get("reinvite_after")
        body = (
            f"You can invite {pilot} again from {reinvite}."
            if reinvite
            else f"{pilot} said no for now."
        )
    return {
        "title": title,
        "body": body,
        "url": ctx.get("url") or "",
        "discord_message": f"**{title}**\n{body}",
    }


TRIBE_INVITED = register(
    NotificationType(
        key=TRIBE_INVITED_KEY,
        feature="tribes",
        label="Invitations to a tribe group",
        description=(
            "Ping me when a chief invites me to their tribe group. Invites "
            "still show on the group page when this is off."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: True,
        },
        render=render_invited,
        supports_topic_subscription=False,
    )
)


TRIBE_INVITE_ANSWERED = register(
    NotificationType(
        key=TRIBE_INVITE_ANSWERED_KEY,
        feature="tribes",
        label="Answers to your tribe invitations",
        description=(
            "Ping me when a pilot I invited joins my group or declines."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: False,
        },
        render=render_invite_answered,
        supports_topic_subscription=False,
    )
)


TRIBE_CHIEF_VOLUNTEERED_KEY = "tribes.chief_volunteered"


def render_chief_volunteered(ctx: dict) -> dict:
    """The executor's DM: who volunteered for which open seat, with
    Appoint / Not now bot buttons in place of Mark as read."""
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.chief_discord import volunteer_components

    pilot = ctx["pilot"]
    seat = ctx["seat_name"]
    tribe_name = ctx["tribe_name"]
    note = (ctx.get("note") or "").strip()
    url = ctx.get("url") or ""
    title = f"{pilot} volunteered to lead {seat}"
    if ctx.get("is_tribe_seat"):
        where = f"The {tribe_name} tribe has no chief."
    else:
        where = f"{seat} ({tribe_name}) has no chief."
    interim = ctx.get("interim")
    if interim:
        where += f" {interim} is interim."
    body = where
    description = where
    if note:
        description += f"\n> {note}"
    embed = {
        "author": {"name": "Tribes"},
        "color": feature_color("tribes"),
        "title": title,
        "description": description,
    }
    if url:
        embed["url"] = url
    return {
        "title": title,
        "body": body,
        "url": url,
        "discord_message": f"**{title}**\n{description}",
        "discord_embed": embed,
        "discord_components": volunteer_components(ctx["volunteer_id"], url),
    }


TRIBE_CHIEF_VOLUNTEERED = register(
    NotificationType(
        key=TRIBE_CHIEF_VOLUNTEERED_KEY,
        feature="tribes",
        label="Chief volunteers",
        description=(
            "Ping me when a pilot volunteers to lead a tribe or group that "
            "has no chief. Only the alliance executor gets these."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: True,
        },
        render=render_chief_volunteered,
        supports_topic_subscription=False,
    )
)


TRIBE_CHIEF_STEPPED_DOWN_KEY = "tribes.chief_stepped_down"


def render_chief_stepped_down(ctx: dict) -> dict:
    """ctx: chief, successor, seat_name, tribe_name, url. A chief stepped
    down and named someone; the executor confirms on the website."""
    title = f"{ctx['chief']} stepped down from {ctx['seat_name']}"
    body = (
        f"{ctx['chief']} named {ctx['successor']} to follow them in "
        f"{ctx['seat_name']} ({ctx['tribe_name']}). Review the offer on the "
        "website; nobody is seated until you appoint them."
    )
    url = ctx.get("url") or ""
    payload = {
        "title": title,
        "body": body,
        "url": url,
        "discord_message": f"**{title}**\n{body}",
    }
    if url:
        payload["discord_components"] = link_button_components("Review", url)
    return payload


TRIBE_CHIEF_STEPPED_DOWN = register(
    NotificationType(
        key=TRIBE_CHIEF_STEPPED_DOWN_KEY,
        feature="tribes",
        label="Chief successors named",
        description=(
            "Tell me when a chief steps down and names a successor for me "
            "to confirm. Only the alliance executor gets these."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        defaults={
            NotificationChannel.DISCORD: False,
            NotificationChannel.WEB: True,
        },
        render=render_chief_stepped_down,
        supports_topic_subscription=False,
    )
)


TRIBE_EXTERNAL_GUILD_CLEANUP_KEY = "tribes.external_guild_cleanup_failed"


def render_external_guild_cleanup(ctx: dict) -> dict:
    """ctx: group_name, guild_name, who, error, url."""
    group_name = ctx["group_name"]
    guild_name = ctx.get("guild_name") or "the group's Discord"
    who = ctx["who"]
    title = f"Remove {who} from {guild_name}"
    body = (
        f"{who} left {group_name}, but the bot couldn't kick them from "
        f"{guild_name}. It's on your task list until they're gone."
    )
    error = (ctx.get("error") or "").strip()
    message = f"**{title}**\n{body}"
    if error:
        message += f"\n- Error: `{error[:500]}`"
    return {
        "title": title,
        "body": body,
        "url": ctx.get("url") or "",
        "discord_message": message,
    }


TRIBE_EXTERNAL_GUILD_CLEANUP = register(
    NotificationType(
        key=TRIBE_EXTERNAL_GUILD_CLEANUP_KEY,
        feature="tribes",
        label="The bot can't remove someone from your group's Discord",
        description=(
            "Ping me once when a pilot who left a group I lead is stuck in "
            "the group's own Discord server. The task stays on my list "
            "either way."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        # Discord on, as the old chief DM was; web push is opt-in.
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: False,
        },
        render=render_external_guild_cleanup,
        supports_topic_subscription=False,
    )
)


TRIBE_MEMBERSHIP_APPROVED_KEY = "tribes.membership_approved"
TRIBE_MEMBERSHIP_DECLINED_KEY = "tribes.membership_declined"


def _decision_embed(title: str, description: str, url: str) -> dict:
    embed = {
        "author": {"name": "Tribes"},
        "color": feature_color("tribes"),
        "title": title,
        "description": description,
    }
    if url:
        embed["url"] = url
    return embed


def _quote(text: str) -> str:
    return "\n".join(f"> {line}" for line in text.splitlines() if line)


def render_membership_approved(ctx: dict) -> dict:
    """The pilot's DM when a chief approves them, with the welcome note."""
    group_name = ctx["group_name"]
    chief = ctx.get("chief") or "A chief"
    note = (ctx.get("note") or "").strip()
    url = ctx.get("url") or ""
    title = f"Welcome to {group_name}"
    body = f"{chief} approved your application to {group_name}."
    description = f"{chief} approved your application to **{group_name}**."
    if note:
        description += f"\n{_quote(note)}"
    payload = {
        "title": title,
        "body": f"{body} {note}".strip(),
        "url": url,
        "discord_message": f"**{title}**\n{description}",
        "discord_embed": _decision_embed(title, description, url),
    }
    if url:
        payload["discord_link"] = {"label": f"Open {group_name}", "url": url}
    return payload


def render_membership_declined(ctx: dict) -> dict:
    """The pilot's DM when a chief declines them: the reason, the chief's
    message and when they can apply again."""
    group_name = ctx["group_name"]
    chief = ctx.get("chief") or "A chief"
    reason = ctx.get("reason") or ""
    message = (ctx.get("message") or "").strip()
    reapply = ctx.get("reapply_after") or ""
    url = ctx.get("url") or ""
    title = f"Your application to {group_name} was declined"
    lines = [f"{chief} declined your application to **{group_name}**."]
    if reason:
        lines.append(f"**Reason:** {reason}")
    if message:
        lines.append(_quote(message))
    lines.append(
        f"You can apply again from {reapply}."
        if reapply
        else "You can apply again any time."
    )
    description = "\n".join(lines)
    payload = {
        "title": title,
        "body": " ".join(
            line.replace("**", "").replace("> ", "") for line in lines
        ),
        "url": url,
        "discord_message": f"**{title}**\n{description}",
        "discord_embed": _decision_embed(title, description, url),
    }
    if url:
        payload["discord_link"] = {"label": f"Open {group_name}", "url": url}
    return payload


# On by default: a pilot who applied is waiting for the answer. Pilots can
# turn either off in their notification settings.
TRIBE_MEMBERSHIP_APPROVED = register(
    NotificationType(
        key=TRIBE_MEMBERSHIP_APPROVED_KEY,
        feature="tribes",
        label="Your tribe applications approved",
        description=(
            "Ping me when a chief approves my application, with their "
            "welcome note."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: False,
        },
        render=render_membership_approved,
        supports_topic_subscription=False,
    )
)


TRIBE_MEMBERSHIP_DECLINED = register(
    NotificationType(
        key=TRIBE_MEMBERSHIP_DECLINED_KEY,
        feature="tribes",
        label="Your tribe applications declined",
        description=(
            "Ping me when a chief declines my application, with the reason "
            "and when I can apply again."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: False,
        },
        render=render_membership_declined,
        supports_topic_subscription=False,
    )
)


TRIBE_GOAL_PROPOSED_KEY = "tribes.goal_proposed"


def render_goal_proposed(ctx: dict) -> dict:
    title = f"{ctx['month']} {ctx['group_name']} goal: {ctx['goal']} m³"
    body = f"{ctx['reasoning']} Confirm it or change it."
    url = ctx.get("url") or ""
    payload = {
        "title": title,
        "body": body,
        "url": url,
        "discord_message": f"**{title}**\n{body}",
    }
    if url:
        payload["discord_components"] = link_button_components("Review", url)
    return payload


TRIBE_GOAL_PROPOSED = register(
    NotificationType(
        key=TRIBE_GOAL_PROPOSED_KEY,
        feature="tribes",
        label="Monthly goal to confirm",
        description=(
            "Ping me when a goal is proposed for a tribe group I lead."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: False,
        },
        render=render_goal_proposed,
        supports_topic_subscription=False,
    )
)
