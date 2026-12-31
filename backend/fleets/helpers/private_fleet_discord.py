"""Discord pieces of fleet invites: the invite DM and its edits, on any
fleet, and a private fleet's coordination thread.

A standard fleet's DM is a friendly nudge with a Stop fleet invites button;
a private fleet's carries the opsec line.

The thread is a private Discord thread (not invitable) under the fleet
audience's channel, #pings for the alliance audience, or
DISCORD_PRIVATE_FLEET_CHANNEL_ID when set. The bot adds the FC, every
Strategic FC and each pilot who says I'm in; the start ping posts there with
@everyone, which in a thread reaches only its members.

The I'm available, I'm not available and Stop fleet invites buttons are
handled by the bot;
their prefixes must match bot/app/custom_ids.py
(backend/discord/test_bot_custom_ids.py checks them).
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.contrib.auth.models import Permission, User
from django.db.models import Q

from app.links import first_fleet_guide_url, fleet_url
from discord.client import PRIVATE_THREAD
from fleets.helpers.private_fleets import OPSEC_LINE, target_progress
from fleets.notifications import without_coming_button

logger = logging.getLogger(__name__)

AVAILABLE = "I'm available"
NOT_AVAILABLE = "I'm not available"
ONLY_THIS_FLEET = (
    "Saying you're not available only skips this fleet. You'll still get "
    "invites to future ones."
)
CONFIDENCE_LINES = {
    "medium": "You said you might be 10–15 minutes late.",
    "low": "You said you might not make it, so you aren't counted yet.",
}
WEEKLY_CAP_LINE = (
    "Pilots get at most one of these invites a week, so a quiet week "
    "doesn't mean you were dropped."
)

AVAILABLE_CUSTOM_ID_PREFIX = "fleet_invite:in:"
SIT_OUT_CUSTOM_ID_PREFIX = "fleet_invite:out:"
STOP_INVITES_CUSTOM_ID_PREFIX = "fleet_invite:stop:"

_ACTION_ROW = 1
_BUTTON = 2
_STYLE_SUCCESS = 3
_STYLE_SECONDARY = 2
_STYLE_LINK = 5
# The fleet ping red.
_COLOR = 0xB53620
_COLOR_IN = 0x23A55A
_COLOR_DONE = 0x4E5058


def available_custom_id(invite_id: int) -> str:
    return f"{AVAILABLE_CUSTOM_ID_PREFIX}{int(invite_id)}"


def sit_out_custom_id(invite_id: int) -> str:
    return f"{SIT_OUT_CUSTOM_ID_PREFIX}{int(invite_id)}"


def stop_invites_custom_id(invite_id: int) -> str:
    return f"{STOP_INVITES_CUSTOM_ID_PREFIX}{int(invite_id)}"


def _author(fleet) -> dict:
    return {"name": "Fleets · Private" if fleet.invite_only else "Fleets"}


def _opsec(fleet) -> str:
    return f"\n\n🔒 **{OPSEC_LINE}**" if fleet.invite_only else ""


def _link(label: str, url: str) -> dict:
    return {"type": _BUTTON, "style": _STYLE_LINK, "label": label, "url": url}


def _available_button(invite_id: int, label: str = AVAILABLE) -> dict:
    """Opens a 10-minute sign-up link only the invited pilot can see
    (docs/fleets/invite-rsvp.md)."""
    return {
        "type": _BUTTON,
        "style": _STYLE_SUCCESS,
        "label": label,
        "custom_id": available_custom_id(invite_id),
    }


def _sit_out_button(invite_id: int) -> dict:
    return {
        "type": _BUTTON,
        "style": _STYLE_SECONDARY,
        "label": NOT_AVAILABLE,
        "custom_id": sit_out_custom_id(invite_id),
    }


def _stop_invites_button(invite) -> dict | None:
    """Standard Non-Strategic and Training fleets only: those are the
    invites a pilot can turn off."""
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.private_fleets import is_capped_fleet

    if not is_capped_fleet(invite.eve_fleet):
        return None
    return {
        "type": _BUTTON,
        "style": _STYLE_SECONDARY,
        "label": "Stop fleet invites",
        "custom_id": stop_invites_custom_id(invite.id),
    }


def _not_available_note(fleet) -> str:
    """Saying no only skips this fleet. The weekly cap applies to standard
    fleets only, so only they say so."""
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.private_fleets import is_capped_fleet

    note = (
        "This only skips this fleet. You'll still get invites to future ones."
    )
    if is_capped_fleet(fleet):
        note += f"\n-# {WEEKLY_CAP_LINE}"
    return note


def _row(*buttons) -> list[dict]:
    buttons = [b for b in buttons if b]
    return [{"type": _ACTION_ROW, "components": buttons}] if buttons else []


def _eve_time(value) -> str:
    return value.strftime("%a %d %b, %H:%M EVE")


def _discord_time(value) -> str:
    return f"<t:{int(value.timestamp())}:F>"


def _fc_name(fleet) -> str:
    fc = fleet.fleet_commander
    if fc:
        return fc.character_name
    return fleet.created_by.username if fleet.created_by else "The FC"


def fleet_title(fleet) -> str:
    return fleet.objective or fleet.description[:80] or f"Fleet {fleet.id}"


def thread_url(fleet) -> str | None:
    if not fleet.discord_thread_id:
        return None
    return (
        f"https://discord.com/channels/{settings.DISCORD_GUILD_ID}/"
        f"{fleet.discord_thread_id}"
    )


def _wanted(fleet) -> str:
    return " · ".join(
        f"{row['target']} {row['name']}" for row in target_progress(fleet)
    )


def reminder_embed(invite) -> dict:
    """The re-ping: a short nudge under the original invite, which already
    has the details."""
    fleet = invite.eve_fleet
    return {
        "author": _author(fleet),
        "title": f"Still coming? {fleet_title(fleet)}",
        "url": fleet_url(fleet.id),
        "description": "You haven't answered yet. **Not this time?** Hit "
        f"**{NOT_AVAILABLE}** so {_fc_name(fleet)} isn't waiting on you. "
        "It only skips this fleet. Running late? Hit "
        f"**{AVAILABLE}** and join when you can.",
        "color": _COLOR,
    }


def _in_your_ship(invite) -> str:
    """ " in your **Typhoon**", for a pilot asked to bring a ship."""
    if not invite.ship_type_id:
        return ""
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveType

    hull = EveType.objects.filter(id=invite.ship_type_id).first()
    return f" in your **{hull.name}**" if hull else ""


def invite_embed(invite, *, reminder: bool = False) -> dict:
    if reminder:
        return reminder_embed(invite)
    fleet = invite.eve_fleet
    fields = [
        {
            "name": "When",
            "value": f"{_eve_time(fleet.start_time)}\n"
            f"{_discord_time(fleet.start_time)}",
            "inline": True,
        },
        {
            "name": "Form-up",
            "value": (
                fleet.formup_location.location_name
                if fleet.formup_location
                else "Ask FC"
            ),
            "inline": True,
        },
    ]
    if fleet.doctrine_id:
        fields.append(
            {"name": "Doctrine", "value": fleet.doctrine.name, "inline": True}
        )
    wanted = _wanted(fleet)
    if wanted:
        fields.append({"name": "Wanted", "value": wanted, "inline": False})
    if invite.source_kind in ("first_week", "more_fleets"):
        fields.append(
            {
                "name": "New to fleets?",
                "value": f"[Your first fleet: what to expect]"
                f"({first_fleet_guide_url()})",
                "inline": False,
            }
        )
    note = invite.wave.note
    if fleet.invite_only:
        description = (
            f"**{_fc_name(fleet)}** is inviting you to a private "
            f"{fleet.get_type_display()}{_in_your_ship(invite)}."
        )
    else:
        description = (
            f"**{_fc_name(fleet)}** would like you on this fleet"
            f"{_in_your_ship(invite)}."
        )
    if note:
        description += f"\n> {note}"
    description += (
        f"\n\nTap **{AVAILABLE}** or **{NOT_AVAILABLE}** so "
        f"{_fc_name(fleet)} can plan. Either answer is fine.\n"
        f"Running late? Still hit **{AVAILABLE}** and join when you can."
    )
    description += _opsec(fleet)
    return {
        "author": _author(fleet),
        "title": f"You're invited: {fleet_title(fleet)}",
        "url": fleet_url(fleet.id),
        "description": description,
        "fields": fields,
        "footer": {"text": ONLY_THIS_FLEET},
        "color": _COLOR,
    }


def invite_payload(invite, *, reminder: bool = False) -> dict:
    payload = {
        "embeds": [invite_embed(invite, reminder=reminder)],
        "components": _row(
            _available_button(invite.id),
            _sit_out_button(invite.id),
            _stop_invites_button(invite),
        ),
    }
    if reminder and invite.dm_message_id:
        # Reply to the last DM, so the details are one click up.
        payload["message_reference"] = {
            "message_id": str(invite.dm_message_id),
            "fail_if_not_exists": False,
        }
    return payload


def answered_payload(invite) -> dict:
    """What the invite DM is edited to once something changes."""
    fleet = invite.eve_fleet
    title = fleet_title(fleet)
    page = fleet_url(fleet.id)
    if fleet.status == "cancelled":
        return {
            "embeds": [
                {
                    "author": _author(fleet),
                    "title": "This fleet was cancelled",
                    "description": f"{_fc_name(fleet)} cancelled {title}."
                    + (
                        " Keep it quiet all the same."
                        if fleet.invite_only
                        else ""
                    ),
                    "color": _COLOR_DONE,
                }
            ],
            "components": [],
        }
    if fleet.status in ("active", "complete"):
        return {
            "embeds": [
                {
                    "author": _author(fleet),
                    "title": f"This fleet has started: {title}",
                    "url": page,
                    "color": _COLOR_DONE,
                }
            ],
            "components": _row(
                _link("View Fleet Information", page),
            ),
        }
    if invite.answer == invite.ANSWER_IN:
        ships = _signed_up(invite)
        if fleet.invite_only:
            description = (
                f"{_eve_time(fleet.start_time)}. You're in the private "
                "thread, where the FC coordinates and the start ping goes."
            )
        else:
            description = f"{_eve_time(fleet.start_time)}."
        if ships:
            description += "\nYou're bringing:\n" + ships
        elif not fleet.invite_only:
            description += " No ship yet: pick one, or ask on comms."
        confidence_line = CONFIDENCE_LINES.get(invite.confidence)
        if confidence_line:
            description += f"\n{confidence_line}"
        description += _opsec(fleet)
        url = thread_url(fleet)
        return {
            "embeds": [
                {
                    "author": _author(fleet),
                    "title": f"You're signed up: {title}",
                    "url": page,
                    "description": description,
                    "color": _COLOR_IN,
                }
            ],
            "components": _row(
                _link("Open coordination thread", url) if url else None,
                _available_button(invite.id, "Change ships"),
                _sit_out_button(invite.id),
            ),
        }
    if invite.answer == invite.ANSWER_OUT:
        return {
            "embeds": [
                {
                    "author": _author(fleet),
                    "title": "You're not available for this one",
                    "description": f"{title}, {_eve_time(fleet.start_time)}. "
                    f"Changed your mind? {AVAILABLE} still works until the "
                    "fleet starts.\n\n"
                    + _not_available_note(fleet)
                    + _opsec(fleet),
                    "color": _COLOR_DONE,
                }
            ],
            "components": _row(_available_button(invite.id)),
        }
    return invite_payload(invite)


def _signed_up(invite) -> str:
    # pylint: disable=import-outside-toplevel
    from eveonline.models import EveCharacter
    from fleets.models import EveFleetShipVolunteer

    character_ids = list(
        EveCharacter.objects.filter(user_id=invite.user_id).values_list(
            "character_id", flat=True
        )
    )
    lines = []
    for volunteer in EveFleetShipVolunteer.objects.filter(
        eve_fleet_id=invite.eve_fleet_id, character_id__in=character_ids
    ).select_related("fitting", "fleet_fitting"):
        ship = volunteer.ship_name
        if volunteer.fitting_id:
            ship = volunteer.fitting.name
        elif volunteer.fleet_fitting_id:
            ship = volunteer.fleet_fitting.name
        lines.append(f"**{volunteer.character_name}** · {ship}")
    return "\n".join(lines)


def send_invite_dm(client, invite, *, reminder: bool = False) -> bool:
    """DM one invite (Celery only) and keep the message id, so the DM can be
    edited once the pilot answers. Not routed through notify_user: an invite
    can't be muted and must carry its own buttons."""
    # pylint: disable=import-outside-toplevel
    from django.utils import timezone

    from discord.models import DiscordUser

    discord_user = DiscordUser.objects.filter(user_id=invite.user_id).first()
    if discord_user is None:
        invite.dm_delivered = False
        invite.save(update_fields=["dm_delivered"])
        return False
    try:
        message = client.send_dm(
            str(discord_user.id),
            payload=invite_payload(invite, reminder=reminder),
        ).json()
    except Exception:  # pylint: disable=broad-except
        logger.warning(
            "Could not DM private fleet invite %s", invite.id, exc_info=True
        )
        if not reminder:
            invite.dm_delivered = False
            invite.sent_at = timezone.now()
            invite.save(update_fields=["dm_delivered", "sent_at"])
        return False
    invite.dm_delivered = True
    invite.dm_channel_id = int(message["channel_id"])
    invite.dm_message_id = int(message["id"])
    fields = ["dm_delivered", "dm_channel_id", "dm_message_id"]
    if not reminder:
        invite.sent_at = timezone.now()
        fields.append("sent_at")
    invite.save(update_fields=fields)
    return True


# --- The coordination thread -----------------------------------------------


def thread_parent_channel_id(fleet) -> int | None:
    override = getattr(settings, "DISCORD_PRIVATE_FLEET_CHANNEL_ID", None)
    if override:
        return int(override)
    if fleet.audience and fleet.audience.discord_channel_id:
        return int(fleet.audience.discord_channel_id)
    return None


def thread_name(fleet) -> str:
    """A plain name: thread names show in the server audit log."""
    return f"Op {fleet.id}"


def strategic_fc_user_ids() -> set[int]:
    """Users holding the Strategic FC permission (fleets.manage_any)."""
    perm = Permission.objects.filter(
        codename="manage_any_fleet", content_type__app_label="fleets"
    ).first()
    if perm is None:
        return set()
    return set(
        User.objects.filter(is_active=True)
        .filter(Q(user_permissions=perm) | Q(groups__permissions=perm))
        .values_list("id", flat=True)
        .distinct()
    )


def summary_payload(fleet) -> dict:
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.private_fleets import invite_totals

    totals = invite_totals(fleet)
    fields = [
        {
            "name": row["name"],
            "value": _target_value(row),
            "inline": True,
        }
        for row in target_progress(fleet)
    ]
    location = (
        fleet.formup_location.location_name
        if fleet.formup_location
        else "Ask FC"
    )
    return {
        "embeds": [
            {
                "author": _author(fleet),
                "title": fleet_title(fleet),
                "url": fleet_url(fleet.id),
                "description": (
                    f"{_eve_time(fleet.start_time)} "
                    f"{_discord_time(fleet.start_time)} · {location} · "
                    f"FC {_fc_name(fleet)}\n"
                    f"{_count(totals['in'], 'player is', 'players are')} in "
                    f"with {_count(totals['characters_in'], 'character')}."
                    "\n\n"
                    f"🔒 **{OPSEC_LINE}**"
                ),
                "fields": fields,
                "color": _COLOR,
            }
        ],
        "components": _row(
            _link("View Fleet Information", fleet_url(fleet.id)),
            _link("Change my ships", fleet_url(fleet.id)),
        ),
    }


def _target_value(row: dict) -> str:
    """'14 / 40 · 26 needed', or '4 / 4 · ✓ Met' once the line is full."""
    status = f"{row['short']} needed" if row["short"] else "✓ Met"
    return f"{row['have']} / {row['target']} · {status}"


def _count(number: int, one: str, many: str = "") -> str:
    """'1 player is', '3 players are'; '1 character', '2 characters'."""
    return f"{number} {one if number == 1 else (many or one + 's')}"


def is_private_thread(client, thread_id) -> bool:
    """Guard for @everyone: only ever post it into a private thread."""
    try:
        channel = client.get_channel(thread_id)
    except Exception:  # pylint: disable=broad-except
        logger.warning("Could not read thread %s", thread_id, exc_info=True)
        return False
    return int(channel.get("type", -1)) == PRIVATE_THREAD


def thread_start_ping_payload(ping_payload: dict) -> dict:
    """The usual start ping, for a private thread: @everyone (thread
    members only) and the audience reading Private."""
    payload = without_coming_button(ping_payload)
    payload["content"] = "@everyone"
    payload["allowed_mentions"] = {"parse": ["everyone"]}
    embeds = []
    for embed in payload.get("embeds") or []:
        embed = dict(embed)
        description = embed.get("description") or ""
        lines = [
            (
                "**AUDIENCE**: PRIVATE · INVITE ONLY"
                if line.startswith("**AUDIENCE**")
                else line
            )
            for line in description.split("\n")
        ]
        embed["description"] = "\n".join(lines)
        embeds.append(embed)
    if embeds:
        payload["embeds"] = embeds
    return payload
