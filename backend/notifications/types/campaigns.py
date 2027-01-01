"""Campaign notification type definitions and renderers."""

from __future__ import annotations

import html

from notifications.discord_format import feature_color
from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

CAMPAIGN_COORDINATOR_INVITED_KEY = "campaigns.coordinator_invited"

# Campaign roles (``campaigns.services.roles``), as the DM names them.
ROLE_NAMES = {
    "coordinator": "a Coordinator",
    "fc": "an FC",
    "diplomat": "a Diplomat",
    "recon": "Recon",
    "it": "IT",
}


# What each role is for, as the Eve mail tells someone new to the site
# (``campaigns.services.roles`` READS and EDITS).
ROLE_ACCESS = {
    "coordinator": (
        "You can see the whole plan: sides, structures, timers, fleets and "
        "fittings. You can change the sides, structures and timers, and add "
        "other people."
    ),
    "fc": (
        "You can see the structures, timers, fleets and fittings, and "
        "schedule fleets for the campaign."
    ),
    "diplomat": "You can see who is on which side, and change it.",
    "recon": "You can see the structures and timers, and add what you scout.",
    "it": (
        "You can add our bot to your alliance's Discord server, so the "
        "campaign's posts arrive there."
    ),
}


def _joined(words: list[str]) -> str:
    if len(words) < 2:
        return "".join(words)
    return f"{', '.join(words[:-1])} and {words[-1]}"


def _invite_mail(ctx: dict) -> str:
    """The Eve mail: what they were added to, what it lets them do, and
    where to go. ``sign_in_url`` is for someone not on the site yet."""

    def link(url: str, text: str) -> str:
        return f'<a href="{html.escape(url)}">{html.escape(text)}</a>'

    def clean(text: str) -> str:
        # The Eve client renders HTML in mail: names people typed are escaped.
        return html.escape(text, quote=False)

    campaign = clean(ctx["campaign_name"])
    character = clean(ctx["character_name"])
    inviter = clean(ctx.get("inviter") or "Minmatar Fleet")
    url = ctx.get("url") or ""
    sign_in = ctx.get("sign_in_url") or ""
    role = ctx.get("role") or ""
    role_name = ROLE_NAMES.get(role)
    if role_name:
        access = ROLE_ACCESS[role]
    else:
        scopes = _joined(list(ctx.get("scopes") or []))
        access = (f"You can see its {scopes}. " if scopes else "") + (
            "You can also add our bot to your own Discord server, to get the "
            "campaign's timers and fleet pings there."
        )
    parts = [
        f"o7 {character},",
        f"{inviter} added you to {campaign}, a campaign run by Minmatar "
        f"Fleet Alliance, as {role_name or 'a coordinator'}. {access}",
    ]
    if sign_in:
        parts.append(
            f"{link(sign_in, 'Sign in to see the campaign')}<br>"
            "You sign in with Discord first, then log in to EVE with "
            f"{character}. It has to be this character: that is how the site "
            "knows you were invited."
        )
    elif url:
        parts.append(link(url, "Open the campaign"))
    join_url = ctx.get("join_url") or ""
    if role_name and join_url:
        parts.append(
            f"{link(join_url, 'Join the coordination Discord')}<br>"
            "You get your role there once you have signed in on the site. "
            "The link stops working after a few days."
        )
    if sign_in and url:
        parts.append(f"The campaign's page, for later: {link(url, url)}")
    parts.append("Fly safe,<br>Minmatar Fleet Alliance")
    return "<br><br>".join(parts)


def render_coordinator_invited(ctx: dict) -> dict:
    campaign = ctx["campaign_name"]
    character = ctx["character_name"]
    inviter = ctx.get("inviter") or "Minmatar Fleet"
    url = ctx.get("url") or ""
    role = ROLE_NAMES.get(ctx.get("role") or "")
    if role:
        title = f"You’re {role} for {campaign}"
        body = (
            f"{inviter} invited {character} to {campaign} as {role}. "
            "Open the campaign page to see the plan, even before it is "
            "announced."
        )
        description = (
            f"**{inviter}** invited **{character}** to **{campaign}** as "
            f"{role}.\nOpen the campaign page to see the plan, even before "
            "it is announced."
        )
    else:
        title = f"You’re a coordinator for {campaign}"
        body = (
            f"{inviter} invited {character} to help coordinate {campaign}. "
            "Open the campaign page to see the plan, and add our bot to "
            "your Discord server to get its timers and fleet pings there."
        )
        description = (
            f"**{inviter}** invited **{character}** to help coordinate "
            f"**{campaign}**.\nOpen the campaign page to see the plan, and "
            "add our bot to your Discord server to get its timers and fleet "
            "pings there."
        )
    join_url = ctx.get("join_url") or ""
    if role and join_url:
        body += " Join the coordination Discord to get your role there."
        description += (
            "\nJoin the coordination Discord to get your role there."
        )
    embed = {
        "author": {"name": "Campaigns"},
        "color": feature_color("campaigns"),
        "title": title,
        "description": description,
    }
    buttons = []
    if url:
        embed["url"] = url
        buttons.append(
            {"type": 2, "style": 5, "label": "Open the campaign", "url": url}
        )
    if role and join_url:
        buttons.append(
            {
                "type": 2,
                "style": 5,
                "label": "Join the coordination Discord",
                "url": join_url,
            }
        )
    components = [{"type": 1, "components": buttons}] if buttons else []
    return {
        "title": title,
        "body": body,
        "url": url,
        "subject": title,
        "eve_mail_body": _invite_mail(ctx),
        "discord_message": description,
        "discord_embed": embed,
        "discord_components": components,
    }


CAMPAIGN_COORDINATOR_INVITED = register(
    NotificationType(
        key=CAMPAIGN_COORDINATOR_INVITED_KEY,
        feature="campaigns",
        label="Invited to coordinate a campaign",
        description="Tell me when I'm invited to help run a campaign.",
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
            NotificationChannel.EVE_MAIL,
        ),
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: True,
            NotificationChannel.EVE_MAIL: True,
        },
        render=render_coordinator_invited,
        supports_topic_subscription=False,
    )
)
