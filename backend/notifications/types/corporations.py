"""Corporation notification type definitions and renderers."""

from __future__ import annotations

from app.links import site_url
from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

DISCORD_MEMBERS_KEY = "corporations.discord_members"

# Keep Discord embeds / Eve mail / web push under size limits.
_MAX_PEOPLE = 15


def corporation_settings_url(corporation, section: str = "") -> str:
    # pylint: disable-next=import-outside-toplevel
    from eveonline.helpers.corporations.slugs import corporation_slug

    slug = corporation_slug(corporation.name)
    query = f"?section={section}" if section else ""
    return site_url(f"/alliance/corporations/{slug}/{query}#settings")


def _person_line(person: dict) -> str:
    name = person.get("name") or person.get("username") or "Someone"
    username = person.get("username") or ""
    handle = f" (@{username})" if username and username != name else ""
    return f"- {name}{handle}: {person.get('reason') or 'Not allowed'}"


def render_discord_members(ctx: dict) -> dict:
    """People on a corp server the member policy doesn't allow."""
    people = ctx.get("people") or []
    server = ctx.get("server") or "your Discord"
    count = len(people)
    noun = "person" if count == 1 else "people"
    title = f"{count} {noun} to remove from {server}"
    lines = [_person_line(person) for person in people[:_MAX_PEOPLE]]
    if count > _MAX_PEOPLE:
        lines.append(f"And {count - _MAX_PEOPLE} more.")
    advice = (
        "Remove them in Discord, or allow them from the Discord settings on "
        "the site."
    )
    return {
        "title": title,
        "body": (
            f"{count} {noun} on {server} aren’t allowed by "
            f"{ctx.get('corporation') or 'your corporation'}’s Discord "
            "settings."
        ),
        "url": ctx.get("url") or "",
        "discord_message": "\n".join(lines + ["", advice]),
    }


DISCORD_MEMBERS = register(
    NotificationType(
        key=DISCORD_MEMBERS_KEY,
        feature="corporations",
        label="People to remove from your corporation’s Discord",
        description=(
            "When the corporation's Discord is set to tell the CEO, list "
            "people on the server who aren't allowed there."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: True,
        },
        render=render_discord_members,
        supports_topic_subscription=False,
    )
)


DISCORD_ADDED_KEY = "corporations.discord_added"


def render_discord_added(ctx: dict) -> dict:
    """Another corporation added this one to its Discord setup (#4236)."""
    corporation = ctx.get("corporation") or "your corporation"
    other = ctx.get("from_corporation") or "Another corporation"
    server = ctx.get("server") or "its server"
    return {
        "title": f"{other} added {corporation} to its Discord",
        "body": (
            f"Accept it in {corporation}’s Discord settings, and your "
            f"pilots can get a role on {server}."
        ),
        "url": ctx.get("url") or "",
    }


DISCORD_ADDED = register(
    NotificationType(
        key=DISCORD_ADDED_KEY,
        feature="corporations",
        label="Another corporation’s Discord",
        description=(
            "When another corporation adds yours to its Discord, and a "
            "leader has to accept."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: True,
        },
        render=render_discord_added,
        supports_topic_subscription=False,
    )
)


DISCORD_INVITE_KEY = "corporations.discord_invite"


def corporation_page_url(corporation) -> str:
    """The corporation's page, which links its live Discord invite. The DM
    points here, never at an invite code: the bot's invite rotates and the
    old one expires within days (#3639)."""
    # pylint: disable-next=import-outside-toplevel
    from eveonline.helpers.corporations.slugs import corporation_slug

    slug = corporation_slug(corporation.name)
    return site_url(f"/alliance/corporations/{slug}/")


def render_discord_invite(ctx: dict) -> dict:
    """The bot DM inviting a member to their corporation's Discord: who
    asked, the optional note, Join server and Mark as read."""
    corporation = ctx.get("corporation") or "your corporation"
    sender = ctx.get("sender") or "Your CEO"
    note = (ctx.get("note") or "").strip()
    url = ctx.get("url") or ""
    title = f"Join the {corporation} Discord"
    body = f"{sender} invited you to the corporation’s server."
    lines = [body]
    if note:
        # Every line quoted, so the note can't pass as the bot's own text.
        lines.extend(f"> {line}".rstrip() for line in note.splitlines())
    lines.append(
        "You can switch these messages off in your notification settings."
    )
    return {
        "title": title,
        "body": body,
        "url": url,
        "discord_message": "\n".join(lines),
        "discord_link": {"label": "Join server", "url": url},
    }


DISCORD_INVITE = register(
    NotificationType(
        key=DISCORD_INVITE_KEY,
        feature="corporations",
        label="Invites to your corporation’s Discord",
        description=(
            "When your CEO or a director invites you to the corporation's "
            "Discord server."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_discord_invite,
        supports_topic_subscription=False,
    )
)
