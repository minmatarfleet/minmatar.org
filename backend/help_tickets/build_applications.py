"""Walk a corporation through joining BUILD from its `build` help ticket.

A corporation applies to BUILD (Minmatar Fleet Associates) by opening a help
ticket in the `build` category. The BUILD director used to remind each
applicant of the rules by hand, check them by hand, and close the ticket by
hand once the corporation was in. Now, for each open ticket:

1. The corporation is found from the corporations the applicant is CEO of
   (the ticket's opener, through their site characters). A director can set
   it in the admin when the applicant leads several.
2. A checklist in the thread shows each rule, done or not, with how to do
   it, and is edited as things change:
   - the CEO is on the site with a Director token;
   - the corporation owns no structures and no customs offices (read with
     the CEO's token);
   - structure transfers are off and the application was sent in game. The
     game doesn't share either, so the applicant confirms them with the
     checklist's button.
3. While the rules aren't all met, the applicant is reminded in the thread
   (`REMINDER_GAPS`), at most `len(REMINDER_GAPS)` times.
4. When they are, the category's assignees are pinged once: the corporation
   is ready to accept in game. Accepting stays a person's job.
5. When the game shows the corporation in BUILD, the bot says so and closes
   the ticket.

Every step is safe to repeat: the checklist is edited only when its content
changes, and each ping is recorded before it is posted.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import requests
from django.db import transaction
from django.utils import timezone

from app.links import site_url
from discord.client import DiscordClient
from discord.models import DiscordUser
from eveonline.client import esi_for
from eveonline.constants import MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EveCharacter, EveCorporation
from eveonline.scopes import TokenType, token_satisfies_type
from help_tickets.helpers.panel import mention_discord_ids
from help_tickets.models import BuildApplication, HelpTicket

logger = logging.getLogger(__name__)

BUILD_CATEGORY_CODE = "build"

# Player corporations; NPC corporations sit in 1000000-2000000.
FIRST_PLAYER_CORPORATION_ID = 98_000_000
# Public corporation data (CEO, alliance) older than this is read again.
CORPORATION_REFRESH_AFTER = timedelta(minutes=30)

# Wait before each reminder, from the ticket (first) or the last reminder.
REMINDER_GAPS = (timedelta(hours=24), timedelta(hours=48))

CONFIRM_CUSTOM_ID_PREFIX = "build_app:confirm:"

GONE_STATUSES = (403, 404)

_ACTION_ROW = 1
_BUTTON = 2
_STYLE_SUCCESS = 3
_EMBED_COLOR = 0x2ECC71

DONE = "✅"
NOT_DONE = "❌"
UNKNOWN = "⏳"


def confirm_custom_id(application_id: int) -> str:
    return f"{CONFIRM_CUSTOM_ID_PREFIX}{int(application_id)}"


@dataclass
class Checks:
    """Where an application stands. None means not known yet."""

    corporation: EveCorporation | None = None
    ceo_name: str = ""
    director_token: bool = False
    structures: int | None = None
    customs_offices: int | None = None
    confirmed: bool = False
    joined: bool = False
    candidates: list[EveCorporation] = field(default_factory=list)

    @property
    def no_assets(self) -> bool | None:
        if self.structures is None or self.customs_offices is None:
            return None
        return self.structures == 0 and self.customs_offices == 0

    @property
    def ready(self) -> bool:
        """Every rule the applicant owns is met: a director can accept."""
        return bool(
            self.corporation
            and self.director_token
            and self.no_assets
            and self.confirmed
        )

    def missing(self) -> list[str]:
        """Short lines for what the applicant still has to do."""
        lines = []
        if not self.corporation and len(self.candidates) > 1:
            lines.append("Say in this thread which corporation is applying.")
        elif not self.corporation or not self.director_token:
            lines.append("Add your CEO on the site with a Director token.")
        if self.no_assets is False:
            lines.append(
                "Transfer or unanchor your structures and customs offices."
            )
        if not self.confirmed:
            lines.append(
                "Turn off structure transfers, apply in game, then press "
                "**I've done these** on the checklist."
            )
        return lines


# --- finding the corporation --------------------------------------------


def opener_user(ticket: HelpTicket):
    """The site user who opened the ticket. Looked up again when they linked
    Discord after opening it."""
    if ticket.opener_id:
        return ticket.opener
    discord_user = (
        DiscordUser.objects.filter(id=ticket.opener_discord_id)
        .select_related("user")
        .first()
    )
    if discord_user is None or discord_user.user_id is None:
        return None
    ticket.opener = discord_user.user
    ticket.save(update_fields=["opener"])
    return ticket.opener


def _fresh(corporation: EveCorporation, now: datetime) -> EveCorporation:
    """Read the public corporation from ESI when ours is stale."""
    refreshed = corporation.esi_refreshed_at
    if refreshed is None or now - refreshed >= CORPORATION_REFRESH_AFTER:
        corporation.populate()
        corporation = (
            EveCorporation.objects.filter(pk=corporation.pk)
            .select_related("ceo", "alliance", "alliance_override_from")
            .first()
        )
    return corporation


def ceo_corporations(user, now: datetime) -> list[EveCorporation]:
    """Player corporations one of the user's characters is CEO of."""
    characters = EveCharacter.objects.filter(owned_by_q(user.id))
    character_ids = set(characters.values_list("character_id", flat=True))
    corporation_ids = sorted(
        {
            corporation_id
            for corporation_id in characters.values_list(
                "corporation_id", flat=True
            )
            if corporation_id
            and corporation_id >= FIRST_PLAYER_CORPORATION_ID
        }
    )
    result = []
    for corporation_id in corporation_ids:
        corporation, _ = EveCorporation.objects.get_or_create(
            corporation_id=corporation_id
        )
        corporation = _fresh(corporation, now)
        if (
            corporation is not None
            and corporation.ceo_id
            and corporation.ceo.character_id in character_ids
        ):
            result.append(corporation)
    return result


def _named_in(text: str, corporation: EveCorporation) -> bool:
    text = (text or "").lower()
    name = (corporation.name or "").strip().lower()
    if name and name in text:
        return True
    ticker = (corporation.ticker or "").strip().lower()
    return bool(
        ticker and re.search(rf"(?<![\w]){re.escape(ticker)}(?![\w])", text)
    )


def pick_corporation(
    candidates: list[EveCorporation], body: str
) -> EveCorporation | None:
    """The corporation the ticket is for: the one the ticket names, else the
    only one not already in BUILD, else the only one."""
    if not candidates:
        return None
    named = [c for c in candidates if _named_in(body, c)]
    if len(named) == 1:
        return named[0]
    if len(candidates) == 1:
        return candidates[0]
    outside = [c for c in candidates if not in_build(c)]
    if len(outside) == 1:
        return outside[0]
    return None


def in_build(corporation: EveCorporation) -> bool:
    """In BUILD in game, including a BUILD corporation the site runs as
    another alliance (an alliance override from BUILD)."""
    if (
        corporation.alliance_id
        and corporation.alliance.alliance_id
        == MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
    ):
        return True
    override_from = corporation.alliance_override_from
    return bool(
        override_from
        and override_from.alliance_id == MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
        and corporation.alliance_override_to_id
    )


# --- checking the rules -------------------------------------------------


def _count(response) -> int | None:
    if not response.success():
        return None
    return len(response.results() or [])


def check(
    application: BuildApplication, now: datetime | None = None
) -> Checks:
    now = now or timezone.now()
    ticket = application.ticket
    checks = Checks(confirmed=bool(application.applicant_confirmed_at))

    corporation = application.corporation
    user = opener_user(ticket)
    if corporation is None and user is not None:
        checks.candidates = ceo_corporations(user, now)
        corporation = pick_corporation(checks.candidates, ticket.body)
        if corporation is not None:
            application.corporation = corporation
            application.save(update_fields=["corporation"])
    elif corporation is not None:
        corporation = _fresh(corporation, now)
    if corporation is None:
        return checks

    checks.corporation = corporation
    if in_build(corporation):
        checks.joined = True
        return checks

    ceo = corporation.ceo
    if ceo is None:
        return checks
    checks.ceo_name = ceo.character_name
    checks.director_token = bool(
        ceo.token_id
        and not ceo.esi_suspended
        and token_satisfies_type(ceo.token, TokenType.DIRECTOR)
    )
    if checks.director_token:
        esi = esi_for(ceo)
        checks.structures = _count(
            esi.get_corp_structures(corporation.corporation_id)
        )
        checks.customs_offices = _count(
            esi.get_corp_customs_offices_page(corporation.corporation_id)
        )
    return checks


# --- the checklist message ----------------------------------------------


def _mark(value: bool | None) -> str:
    if value is None:
        return UNKNOWN
    return DONE if value else NOT_DONE


def checklist_payload(application: BuildApplication, checks: Checks) -> dict:
    account_url = site_url("/account/")
    corporation = checks.corporation
    lines = []

    if corporation is None:
        if len(checks.candidates) > 1:
            names = ", ".join(c.name for c in checks.candidates)
            ceo_line = (
                f"You're CEO of several corporations ({names}). Say in this "
                "thread which one is applying."
            )
        else:
            ceo_line = (
                "Add your corporation's CEO on the site with a **Director** "
                f"token: sign in at {account_url}, then use **Update ESI "
                "access** on the CEO and choose Director. Use the same "
                "Discord account that opened this ticket."
            )
        lines.append(f"{NOT_DONE} **CEO on the site with a Director token**")
        lines.append(ceo_line)
    else:
        lines.append(f"Corporation: **{corporation.name}**")
        lines.append("")
        ceo = checks.ceo_name or "Your CEO"
        lines.append(
            f"{_mark(checks.director_token)} **CEO on the site with a "
            "Director token**"
        )
        if not checks.director_token:
            lines.append(
                f"{ceo} needs a Director token: sign in at {account_url}, "
                "then use **Update ESI access** on them and choose Director."
            )

    lines.append("")
    lines.append(
        f"{_mark(checks.no_assets)} **No structures or customs offices**"
    )
    if checks.no_assets is False:
        lines.append(
            f"The corporation owns {checks.structures} structure(s) and "
            f"{checks.customs_offices} customs office(s). Transfer or "
            "unanchor them first."
        )
    elif checks.no_assets is None:
        lines.append("Checked with the CEO's Director token once it's added.")

    lines.append("")
    lines.append(
        f"{_mark(checks.confirmed)} **Structure transfers off, and the "
        "application sent in game**"
    )
    if not checks.confirmed:
        lines.append(
            "The game doesn't share these, so press **I've done these** "
            "once you've turned off structure transfers and applied to "
            "Minmatar Fleet Associates in game."
        )

    lines.append("")
    if checks.joined:
        lines.append(f"{DONE} **In BUILD**")
    elif checks.ready:
        lines.append(f"{UNKNOWN} **Waiting for a BUILD director**")
        lines.append(
            "A director accepts you in game. CCP takes about 24 hours to "
            "move the corporation, and this ticket closes itself when it's "
            "in."
        )
    else:
        lines.append(
            f"{UNKNOWN} **Accepted in game**: after the steps above, a BUILD "
            "director accepts you. This ticket closes itself once you're in."
        )

    payload = {
        "content": "",
        "embeds": [
            {
                "title": "BUILD application checklist",
                "description": "\n".join(lines),
                "color": _EMBED_COLOR,
                "footer": {"text": "Checked again every hour."},
            }
        ],
        "allowed_mentions": {"parse": []},
        "components": [],
    }
    if not checks.confirmed and not checks.joined:
        payload["components"] = [
            {
                "type": _ACTION_ROW,
                "components": [
                    {
                        "type": _BUTTON,
                        "style": _STYLE_SUCCESS,
                        "label": "I've done these",
                        "custom_id": confirm_custom_id(application.pk),
                    }
                ],
            }
        ]
    return payload


def _hash(payload: dict) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode()
    ).hexdigest()


def sync_checklist(
    application: BuildApplication, checks: Checks, client: DiscordClient
) -> bool:
    """Post the checklist, or edit it when it changed. True when Discord was
    written to."""
    payload = checklist_payload(application, checks)
    digest = _hash(payload)
    if application.checklist_message_id and digest == application.checklist_hash:
        return False
    thread_id = application.ticket.thread_id
    if application.checklist_message_id:
        client.update_message(
            thread_id, application.checklist_message_id, payload=payload
        )
    else:
        message = client.create_message(channel_id=thread_id, payload=payload)
        application.checklist_message_id = int(message.json()["id"])
    application.checklist_hash = digest
    application.save(update_fields=["checklist_message_id", "checklist_hash"])
    return True


# --- reminders, the ready ping and closing ------------------------------


def reminder_due(
    application: BuildApplication, checks: Checks, now: datetime
) -> bool:
    if checks.ready or checks.joined:
        return False
    sent = application.reminders_sent
    if sent >= len(REMINDER_GAPS):
        return False
    since = application.last_reminded_at or application.ticket.opened_at
    return now - since >= REMINDER_GAPS[sent]


def _claim(application: BuildApplication, **changes) -> bool:
    """Record a ping before posting it: a racing run updates nothing and
    posts nothing."""
    unset = {name: None for name in changes if name.endswith("_at")}
    with transaction.atomic():
        updated = BuildApplication.objects.filter(
            pk=application.pk, **unset
        ).update(**changes)
    for name, value in changes.items():
        setattr(application, name, value)
    return updated == 1


def remind(
    application: BuildApplication,
    checks: Checks,
    client: DiscordClient,
    now: datetime,
) -> bool:
    if not reminder_due(application, checks, now):
        return False
    sent = application.reminders_sent
    updated = BuildApplication.objects.filter(
        pk=application.pk, reminders_sent=sent
    ).update(reminders_sent=sent + 1, last_reminded_at=now)
    if updated != 1:
        return False
    application.reminders_sent = sent + 1
    application.last_reminded_at = now
    opener = str(application.ticket.opener_discord_id)
    steps = "\n".join(f"- {line}" for line in checks.missing())
    client.create_message(
        channel_id=application.ticket.thread_id,
        payload={
            "content": (
                f"<@{opener}> Your BUILD application still needs:\n{steps}\n"
                "The checklist above has the details."
            ),
            "allowed_mentions": {"parse": [], "users": [opener]},
        },
    )
    return True


def notify_ready(
    application: BuildApplication,
    checks: Checks,
    client: DiscordClient,
    now: datetime,
) -> bool:
    if not checks.ready or checks.joined:
        return False
    if application.ready_notified_at is not None:
        return False
    if not _claim(application, ready_notified_at=now):
        return False
    ids = [
        str(discord_id)
        for discord_id in mention_discord_ids(application.ticket.category)
    ]
    mentions = " ".join(f"<@{discord_id}>" for discord_id in ids)
    client.create_message(
        channel_id=application.ticket.thread_id,
        payload={
            "content": (
                f"{mentions} **{checks.corporation.name}** meets every BUILD "
                "rule the site can check. Ready to accept in game."
            ).strip(),
            "allowed_mentions": {"parse": [], "users": ids},
        },
    )
    return True


def close_joined(
    application: BuildApplication,
    checks: Checks,
    client: DiscordClient,
    now: datetime,
) -> bool:
    if not checks.joined:
        return False
    ticket = application.ticket
    if application.joined_at is None:
        if _claim(application, joined_at=now):
            opener = str(ticket.opener_discord_id)
            client.create_message(
                channel_id=ticket.thread_id,
                payload={
                    "content": (
                        f"<@{opener}> **{checks.corporation.name}** is in "
                        "BUILD. Welcome to Minmatar Fleet Associates! "
                        "Closing this ticket."
                    ),
                    "allowed_mentions": {"parse": [], "users": [opener]},
                },
            )
    # Archive the thread before the row, as the Close button does: a ticket
    # whose thread can't be closed stays open.
    client.close_thread(channel_id=ticket.thread_id)
    ticket.mark_closed(
        closed_by_discord_id=None,
        closed_by=None,
        close_reason="The corporation joined BUILD (closed automatically).",
    )
    return True


# --- running it ---------------------------------------------------------


def open_build_tickets():
    return HelpTicket.objects.filter(
        status=HelpTicket.STATUS_OPEN,
        category__code=BUILD_CATEGORY_CODE,
    ).order_by("opened_at")


def process_ticket(
    ticket: HelpTicket,
    client: DiscordClient | None = None,
    now: datetime | None = None,
) -> str:
    """Bring one ticket up to date. Returns what happened, for logs."""
    now = now or timezone.now()
    client = client or DiscordClient()
    if ticket.status != HelpTicket.STATUS_OPEN:
        return "closed"
    application, _ = BuildApplication.objects.select_related(
        "ticket",
        "ticket__category",
        "corporation",
    ).get_or_create(ticket=ticket)
    checks = check(application, now)
    try:
        sync_checklist(application, checks, client)
        if close_joined(application, checks, client, now):
            return "joined"
        if notify_ready(application, checks, client, now):
            return "ready"
        if remind(application, checks, client, now):
            return "reminded"
    except requests.HTTPError as error:
        status = getattr(error.response, "status_code", None)
        if status not in GONE_STATUSES:
            raise
        # The thread was deleted by hand, or the bot can't see it.
        logger.warning(
            "BUILD ticket %s: thread %s answered %s",
            ticket.pk,
            ticket.thread_id,
            status,
        )
        return "gone"
    return "checked"


def confirm(application_id: int, discord_user_id: int) -> BuildApplication:
    """The applicant pressed I've done these. Raises PermissionError for
    anyone but the ticket's opener."""
    application = BuildApplication.objects.select_related("ticket").get(
        pk=application_id
    )
    if int(application.ticket.opener_discord_id) != int(discord_user_id):
        raise PermissionError("Only the person who opened the ticket can.")
    if application.applicant_confirmed_at is None:
        application.applicant_confirmed_at = timezone.now()
        application.save(update_fields=["applicant_confirmed_at"])
    return application
