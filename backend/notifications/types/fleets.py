"""Fleet notification type definitions and renderers."""

from __future__ import annotations

import html
import re

from app.links import fleet_scouting_url
from feed.rollups.fleet_kills import format_isk
from fleets.helpers.invite_feedback_discord import (
    answer_button,
    website_button,
)
from fleets.notifications import scout_result
from notifications.discord_buttons import link_button_components
from notifications.discord_format import escape_markdown
from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

REPORTS_LISTED = 5


# The Eve client renders a little HTML in mail: <b>, <br> and <a href>.
# Anything a player typed is escaped before it goes in.


def _text(value) -> str:
    return html.escape(str(value), quote=False)


def _link(url: str, label: str) -> str:
    # The href stays raw: the client may not decode &amp; in it. Our links
    # never hold quotes or brackets, but encode them so they can't break out.
    for char, code in (('"', "%22"), ("<", "%3C"), (">", "%3E")):
        url = url.replace(char, code)
    return f'<a href="{url}">{_text(label)}</a>'


def _plain(body: str) -> str:
    """The mail as plain text, links written out after their labels."""
    body = re.sub(r'<a href="([^"]*)">(.*?)</a>', r"\2 (\1)", body)
    body = body.replace("<br>", "\n")
    return html.unescape(re.sub(r"</?b>", "", body))


def _count(value: int, word: str, plural: str | None = None) -> str:
    return f"{value} {word if value == 1 else plural or word + 's'}"


def _isk(value) -> str:
    return f"{format_isk(int(value or 0))} ISK"


def _ships(ships: int, pods: int, isk) -> str:
    counts = _count(ships, "ship")
    if pods:
        counts += f", {_count(pods, 'pod')}"
    return f"{counts} · {_isk(isk)}"


def _mail(mail: dict | None) -> str:
    if not mail:
        return ""
    who = f" ({mail['victim_name']})" if mail.get("victim_name") else ""
    return _text(f"{mail['ship_name']}{who} · {_isk(mail['isk'])}")


def _header(ctx: dict) -> list[str]:
    title = f"Fleet {ctx['fleet_id']}"
    if objective := (ctx.get("objective") or "").strip():
        title += f" · {objective}"
    details = [
        ctx.get("fleet_type") or "Fleet",
        ctx.get("location_name") or "Ask FC",
    ]
    if doctrine := (ctx.get("doctrine_name") or "").strip():
        details.append(doctrine)
    lines = [f"<b>{_text(title)}</b>", _text(" · ".join(details))]
    if ctx.get("time_window"):
        when = ctx["time_window"]
        if ctx.get("duration"):
            when += f" · {ctx['duration']}"
        lines.append(_text(when))
    return lines


def _result(ctx: dict) -> list[str]:
    totals = ctx.get("totals") or {}
    ours = int(ctx.get("our_pilots") or 0)
    hostiles = int(ctx.get("hostile_pilots") or 0)
    pilots = f"Pilots: {ours} ours"
    if hostiles:
        pilots += f" vs {hostiles} hostile" + ("" if hostiles == 1 else "s")
    lines = ["<b>Result</b>"]

    destroyed = int(totals.get("ships_destroyed") or 0)
    lost = int(totals.get("ships_lost") or 0)
    pods_destroyed = int(totals.get("pods_destroyed") or 0)
    pods_lost = int(totals.get("pods_lost") or 0)
    if not destroyed + lost + pods_destroyed + pods_lost:
        return lines + [pilots, "No kills or losses on record."]

    lines.append(
        "Killed: "
        + _ships(destroyed, pods_destroyed, totals.get("isk_destroyed"))
    )
    lines.append("Lost: " + _ships(lost, pods_lost, totals.get("isk_lost")))
    if totals.get("efficiency") is not None:
        lines.append(f"Efficiency: {totals['efficiency']}%")
    lines.append(pilots)
    rounds = int(ctx.get("round_count") or 0)
    skirmishes = int(ctx.get("skirmish_count") or 0)
    if rounds or skirmishes:
        lines.append(
            f"Fights: {_count(rounds, 'round')}, "
            f"{_count(skirmishes, 'skirmish', 'skirmishes')}"
        )
    groups = ctx.get("hostile_groups") or []
    if groups:
        fought = ", ".join(
            (
                f"{group['name']} ({_count(group['pilots'], 'pilot')})"
                if group["pilots"]
                else group["name"]
            )
            for group in groups
        )
        lines.append(f"Fought: {_text(fought)}")
    if biggest := _mail(ctx.get("biggest_kill")):
        lines.append(f"Biggest kill: {biggest}")
    if biggest := _mail(ctx.get("biggest_loss")):
        lines.append(f"Biggest loss: {biggest}")
    return lines


def _battle_report(report: dict) -> str:
    label = "Round" if report.get("kind", "round") == "round" else "Skirmish"
    if report.get("number"):
        label += f" {report['number']}"
    parts = [
        f"{report['start']} EVE",
        ", ".join(report.get("systems") or []),
        f"{report['ships_destroyed']} killed, {report['ships_lost']} lost",
    ]
    if report.get("efficiency") is not None:
        parts.append(f"{report['efficiency']}%")
    details = " · ".join(part for part in parts if part)
    return f"{_link(report['url'], label)} · {_text(details)}"


def _reports(ctx: dict) -> list[str]:
    fleet_url = ctx.get("fleet_url") or ""
    lines = ["<b>Reports</b>"]
    if ctx.get("kill_report_url"):
        who = "open to anyone" if ctx.get("kill_report_public") else "members"
        lines.append(
            f"{_link(ctx['kill_report_url'], 'Kill report')}"
            f" · every kill and loss, {who}"
        )
    if ctx.get("battle_report_url"):
        lines.append(
            f"{_link(ctx['battle_report_url'], 'Battle report')}"
            " · the whole fleet, every side"
        )
    reports = ctx.get("battle_reports") or []
    lines.extend(
        f"› {_battle_report(report)}" for report in reports[:REPORTS_LISTED]
    )
    if len(reports) > REPORTS_LISTED:
        lines.append(
            f"{len(reports) - REPORTS_LISTED} more on the "
            f"{_link(f'{fleet_url}#aar', 'Fights')}"
        )
    elsewhere = [_link(f"{fleet_url}#aar", "Fights")] if fleet_url else []
    links = ctx.get("links") or {}
    for key, label in (
        ("zkillboard", "zKillboard"),
        ("brtools", "br.evetools"),
        ("evekill", "eve-kill"),
    ):
        if links.get(key):
            elsewhere.append(_link(links[key], label))
    if elsewhere:
        lines.append("Also: " + " · ".join(elsewhere))
    return lines


def _aar(ctx: dict) -> list[str]:
    forum = _link(ctx.get("aar_url") or "", "#aars")
    if ctx.get("fleet_url"):
        page = _link(f"{ctx['fleet_url'].rstrip('/')}/aar", "fleet page")
        line = f"Write it on the {page}; the bot posts it in {forum}"
    else:
        line = f"Write it up in {forum}"
    return ["<b>Your AAR</b>", line + "."]


def render_fleet_closed(ctx: dict) -> dict:
    totals = ctx.get("totals") or {}
    title = f"Fleet {ctx['fleet_id']} report"
    destroyed = int(totals.get("ships_destroyed") or 0)
    lost = int(totals.get("ships_lost") or 0)
    if destroyed or lost:
        title += f" — {destroyed} killed, {lost} lost"
        if totals.get("efficiency") is not None:
            title += f", {totals['efficiency']}%"

    sections = [
        _header(ctx),
        _result(ctx),
        _reports(ctx),
        _aar(ctx),
        ["o7", "BearThatCares"],
    ]
    body = "<br><br>".join("<br>".join(lines) for lines in sections)
    return {
        "title": title,
        "body": title,
        "url": ctx.get("fleet_url") or ctx.get("aar_url") or "",
        "discord_message": _plain(body),
        "subject": title,
        "eve_mail_body": body,
    }


FLEET_CLOSED = register(
    NotificationType(
        key="fleets.closed",
        feature="fleets",
        label="When your fleet closes",
        description=(
            "Send me an Eve mail with my fleet's numbers, an AAR link and "
            "battle report links two hours after I stop tracking a fleet."
        ),
        channels=(
            NotificationChannel.WEB,
            NotificationChannel.EVE_MAIL,
        ),
        defaults={
            NotificationChannel.WEB: True,
            NotificationChannel.EVE_MAIL: True,
        },
        render=render_fleet_closed,
        supports_topic_subscription=False,
    )
)


def render_fleet_invite_feedback(ctx: dict) -> dict:
    title = (ctx.get("title") or "").strip()
    body = (ctx.get("body") or "").strip()
    url = (ctx.get("url") or "").strip()
    message = body
    lines = ctx.get("invite_lines") or []
    if lines:
        heading = (ctx.get("list_heading") or "").strip()
        listed = "\n".join(f"- {line}" for line in lines)
        message = f"{body}\n\n**{heading}**\n{listed}".strip()
    # The buttons are the action, so the payload omits Mark as read. Answer
    # opens the form in Discord (the bot handles it).
    payload = {
        "title": title,
        "body": body,
        "discord_message": message,
    }
    round_id = ctx.get("round_id")
    if round_id:
        buttons = [answer_button(int(round_id))]
        if url:
            buttons.append(website_button(url))
        payload["discord_components"] = [{"type": 1, "components": buttons}]
    elif url:
        payload["discord_components"] = link_button_components(
            "Provide feedback", url
        )
    return payload


# A one-time DM. Discord on, so it shows on Account › Notifications and a
# pilot can turn this message off without turning fleet invites off.
FLEET_INVITE_FEEDBACK = register(
    NotificationType(
        key="fleets.invite_feedback",
        feature="fleets",
        label="Fleet invite feedback",
        description=(
            "A one-time Discord DM asking what recent fleet invites have "
            "been like. Turning this off does not turn fleet invites off."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_fleet_invite_feedback,
        supports_topic_subscription=False,
    )
)


def render_fleet_cancelled(ctx: dict) -> dict:
    title = (ctx.get("title") or "").strip() or f"Fleet {ctx['fleet_id']}"
    # No "the FC cancelled": a fleet whose FC can no longer host it is
    # cancelled automatically (fleets.helpers.ally_fleets).
    message = (
        f"**{title}** ({ctx.get('start') or ''}) is cancelled. "
        "You signed up for it, so you don't need to form up."
    )
    url = (ctx.get("url") or "").strip()
    payload = {
        "title": f"Cancelled: {title}",
        "body": message,
        "url": url,
        "discord_message": message,
    }
    if url:
        payload["discord_components"] = link_button_components(
            "Fleet page", url
        )
    return payload


# One DM per cancelled fleet to each pilot who picked a ship for it
# (fleets.helpers.cancel_notice). Never sent before a fleet.
FLEET_CANCELLED = register(
    NotificationType(
        key="fleets.cancelled",
        feature="fleets",
        label="When a fleet I signed up for is cancelled",
        description=(
            "A Discord DM when the FC cancels a fleet you signed up for on "
            "the site."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_fleet_cancelled,
        supports_topic_subscription=False,
    )
)


def render_fleet_ships_picked(ctx: dict) -> dict:
    title = (ctx.get("title") or "").strip() or f"Fleet {ctx['fleet_id']}"
    message = (
        f"The FC picked ships for **{title}** ({ctx.get('start') or ''}). "
        "You're coming: pick yours."
    )
    url = (ctx.get("url") or "").strip()
    payload = {
        "title": f"Pick your ship: {title}",
        "body": message,
        "url": url,
        "discord_message": message,
    }
    if url:
        payload["discord_components"] = link_button_components(
            "Pick your ship", url
        )
    return payload


# One DM per fleet to each pilot who signed up before it had ships
# (fleets.helpers.coming).
FLEET_SHIPS_PICKED = register(
    NotificationType(
        key="fleets.ships_picked",
        feature="fleets",
        label="When the FC picks ships for a fleet I'm coming to",
        description=(
            "A Discord DM when a fleet you signed up for had no ships yet "
            "and its FC picks them."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_fleet_ships_picked,
        supports_topic_subscription=False,
    )
)


def _render_media_dm(ctx: dict) -> dict:
    return {
        "title": ctx["title"],
        "body": ctx["message"][:200],
        "url": ctx["url"],
        "discord_message": f"**{ctx['title']}**\n{ctx['message']}\n{ctx['url']}",
    }


# To the pilot who shared a video, the fleet's FC and the media team
# (fleets.helpers.media.ask_for_change).
FLEET_MEDIA_REQUEST = register(
    NotificationType(
        key="fleets.media_request",
        feature="fleets",
        label="When someone asks to be cut from a fleet video",
        description=(
            "A Discord DM when a pilot asks to be muted in, or removed from, "
            "a video you shared or look after."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=_render_media_dm,
        supports_topic_subscription=False,
    )
)


# Only when the pilot presses the button for it on a phone
# (fleets.helpers.media.send_log_link).
FLEET_LOG_LINK = register(
    NotificationType(
        key="fleets.log_link",
        feature="fleets",
        label="Combat log links I send myself",
        description=(
            "A Discord DM with the link to a fleet's combat log form, when "
            "you press the button for it on your phone."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=_render_media_dm,
        supports_topic_subscription=False,
    )
)


# Not delivered through notify_user: the invite DM carries its own buttons
# (fleets.helpers.private_fleet_discord). The preference is the pilot's
# "Stop fleet invites"; private fleet invites ignore it.
FLEET_INVITES = register(
    NotificationType(
        key="fleets.invite",
        feature="fleets",
        label="Fleet invites",
        description="A Discord DM when an FC invites you to their fleet.",
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        supports_topic_subscription=False,
    )
)


def render_srp_fleet_denied(ctx: dict) -> dict:
    ship = (ctx.get("ship_name") or "ship").strip()
    reason = (ctx.get("reason") or "").strip()
    message = (
        f"Your SRP request for your {ship} in fleet {ctx['fleet_id']} was "
        f"rejected by the fleet commander.\n\nReason: {reason}"
    )
    url = (ctx.get("url") or "").strip()
    payload = {
        "title": f"SRP rejected: {ship}",
        "body": message,
        "url": url,
        "discord_message": message,
    }
    if url:
        payload["discord_components"] = link_button_components(
            "My SRP requests", url
        )
    return payload


# The pilot's FC rejected their SRP request (FLT-61). The website is on; the
# Discord DM is opt-in, the way every new DM is.
SRP_FLEET_DENIED = register(
    NotificationType(
        key="srp.fleet_denied",
        feature="srp",
        label="When your fleet commander rejects your SRP request",
        description=(
            "Tells you when the FC of the fleet rejects your SRP request, "
            "with their reason."
        ),
        channels=(NotificationChannel.WEB, NotificationChannel.DISCORD),
        defaults={
            NotificationChannel.WEB: True,
            NotificationChannel.DISCORD: False,
        },
        render=render_srp_fleet_denied,
        supports_topic_subscription=False,
    )
)


def _scout_report_title(ctx: dict) -> str:
    result = scout_result(
        watched=ctx["watched"],
        system=ctx["system"],
        pilots=ctx["pilots"],
        resolved=ctx["resolved"],
        hostile=ctx["hostile"],
        here=ctx["system"] == ctx["target"],
        # Missing from a message queued before a release.
        capitals=ctx.get("capitals"),
    )
    return f"{ctx['target']}: {result}"


def render_scout_report(ctx: dict) -> dict:
    lines = [f"{row['count']} {row['name']}" for row in ctx["groups"][:3]]
    parts = ["\n".join(lines)] if lines else []
    if ctx["note"]:
        parts.append(f"“{ctx['note']}”")
    title, body = _scout_report_title(ctx), "\n\n".join(parts)
    url = fleet_scouting_url(ctx["fleet_id"])
    return {
        "title": title,
        "body": body,
        "url": url,
        "discord_embed": {
            "title": title,
            "url": url,
            "description": body,
            "color": 0xB7321E,
        },
        "discord_components": link_button_components("Open scouting", url),
    }


# What Recon saw for a fleet, to its FC (docs/fleets/scouting.md).
FLEET_SCOUT_REPORT = register(
    NotificationType(
        key="fleets.scout_report",
        feature="fleets",
        label="Scouting reports",
        description="A Discord DM when Recon reports on a fleet you command.",
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_scout_report,
        supports_topic_subscription=False,
    )
)


def render_scout_reminder(ctx: dict) -> dict:
    minutes = _count(ctx["minutes"], "minute")
    title = f"{ctx['fleet'][:200]} forms up in {minutes}"
    rows, plain = [], []
    for row in ctx["requests"]:
        name = escape_markdown(row["name"])
        sent = f"sent <t:{row['sent_at']}:R>" if row["sent_at"] else ""
        rows.append(f"**{name}**\n-# {sent or 'not sent yet'}")
        plain.append(row["name"])
    ask = "Send the FC a fresh Local."
    url = fleet_scouting_url(ctx["fleet_id"])
    return {
        "title": title,
        "body": f"{ask}\n\n" + "\n".join(plain),
        "url": url,
        "discord_embed": {
            "title": title,
            "url": url,
            # Discord's limit, for a scout who holds dozens.
            "description": "\n\n".join([ask, "\n".join(rows)])[:4096],
            "color": 0xB7321E,
        },
        "discord_components": link_button_components("Send Local", url),
    }


# To each scout half an hour before form-up (docs/fleets/scouting.md).
FLEET_SCOUT_REMINDER = register(
    NotificationType(
        key="fleets.scout_reminder",
        feature="fleets",
        label="Scouting reminders",
        description=(
            "A Discord DM half an hour before a fleet you scout for, when "
            "the FC could use a fresh Local."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_scout_reminder,
        supports_topic_subscription=False,
    )
)
