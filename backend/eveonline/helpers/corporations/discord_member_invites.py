"""Invite corporation members who aren't on its Discord server (#3639).

Recruiting starts in the alliance Discord, so new members have to be moved
to their corporation's own server. The Settings tab lists the people with a
character in the corporation who aren't on the server, and the CEO,
directors and superusers have the Minmatar Fleet bot DM them a link.

- Who is on the server comes from the stored member list
  (discord.guild_members); a page view never calls Discord. When that list
  can't be trusted, nothing is listed as missing and nothing is sent.
- One invite per pilot per corporation every INVITE_EVERY, enforced here
  under a lock on the corporation row.
- The DM is the ``corporations.discord_invite`` notification: pilots can
  switch it off, and its delivery record gives the status.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from discord.guild_members import usable_member_ids
from discord.models import DiscordUser
from eveonline.helpers.corporations.discord_bot import is_connected
from eveonline.helpers.corporations.permissions import (
    user_is_ceo,
    user_is_director,
)
from eveonline.models import (
    CorporationDiscordInvite,
    EveCharacter,
    EveCorporation,
    EvePlayer,
)
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationDeliveryStatus,
    NotificationPreference,
)
from notifications.service import notify_users
from notifications.types.corporations import (
    DISCORD_INVITE_KEY,
    corporation_page_url,
)

logger = logging.getLogger(__name__)

INVITE_EVERY = timedelta(days=7)
MAX_PER_SEND = 200
NOTE_MAX_LENGTH = CorporationDiscordInvite.NOTE_MAX_LENGTH
# A Discord DM goes out about once a second, with headroom for retries.
PILOTS_PER_MINUTE = 40

STATE_NOT_CONNECTED = "not_connected"
STATE_UNAVAILABLE = "unavailable"
STATE_READY = "ready"

STATUS_WAITING = "waiting"
STATUS_SENDING = "sending"
STATUS_DELIVERED = "delivered"
STATUS_FAILED = "failed"
STATUS_SKIPPED = "skipped"
STATUS_JOINED = "joined"

SKIP_NO_DISCORD = "no_discord"
SKIP_ON_SERVER = "on_server"
SKIP_SWITCHED_OFF = "switched_off"
SKIP_INVITED = "invited_recently"
SKIP_NOT_MEMBER = "not_member"

# @everyone, @here, <@123>, <@&123>, <#123>: a note mentions nobody.
_MENTION = re.compile(r"@(everyone|here)\b|<[@#][!&]?\d+>")


class InviteError(ValueError):
    """A send that can't go ahead. ``code`` names it for the page."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class Person:
    user_id: int
    name: str
    discord_id: int | None = None
    on_server: bool = False
    switched_off: bool = False
    last_invited_at: datetime | None = None
    last_status: str | None = None

    @property
    def can_resend_at(self) -> datetime | None:
        if self.last_invited_at is None:
            return None
        return self.last_invited_at + INVITE_EVERY

    def skip_reason(self, now: datetime) -> str | None:
        if self.discord_id is None:
            return SKIP_NO_DISCORD
        if self.on_server:
            return SKIP_ON_SERVER
        if self.switched_off:
            return SKIP_SWITCHED_OFF
        resend_at = self.can_resend_at
        if resend_at is not None and resend_at > now:
            return SKIP_INVITED
        return None


@dataclass
class Roster:
    state: str
    people: list[Person] = field(default_factory=list)
    unregistered: int = 0

    @property
    def on_server(self) -> list[Person]:
        return [p for p in self.people if p.on_server]

    @property
    def missing(self) -> list[Person]:
        """Missing with Discord linked: the people who can be invited."""
        return [
            p
            for p in self.people
            if p.discord_id is not None and not p.on_server
        ]

    @property
    def without_discord(self) -> list[Person]:
        return [p for p in self.people if p.discord_id is None]


def _names(user_ids) -> dict[int, str]:
    names = dict(
        EvePlayer.objects.filter(
            user_id__in=user_ids, primary_character__isnull=False
        ).values_list("user_id", "primary_character__character_name")
    )
    return {user_id: name for user_id, name in names.items() if name}


def _switched_off(user_ids) -> set[int]:
    return set(
        NotificationPreference.objects.filter(
            user_id__in=user_ids,
            notification_type=DISCORD_INVITE_KEY,
            channel=NotificationChannel.DISCORD,
            enabled=False,
        ).values_list("user_id", flat=True)
    )


def _delivery_lookup(invite: CorporationDiscordInvite) -> str:
    return f"{invite.delivery_key}:u{invite.user_id}"


def _delivery_status(delivery: NotificationDelivery | None) -> str:
    if delivery is None:
        return STATUS_WAITING
    if delivery.status in (
        NotificationDeliveryStatus.SENT,
        NotificationDeliveryStatus.READ,
    ):
        return STATUS_DELIVERED
    if delivery.status == NotificationDeliveryStatus.FAILED:
        return STATUS_FAILED
    if delivery.status == NotificationDeliveryStatus.SKIPPED:
        return STATUS_SKIPPED
    return STATUS_SENDING if delivery.attempts else STATUS_WAITING


def invite_statuses(
    invites: list[CorporationDiscordInvite], on_server: set[int] | None
) -> dict[int, str]:
    """Each invite's status, by invite id. Joined once the pilot is on the
    server (when the member list can be trusted)."""
    keys = {_delivery_lookup(i): i for i in invites}
    deliveries = {
        d.idempotency_key: d
        for d in NotificationDelivery.objects.filter(
            idempotency_key__in=keys, channel=NotificationChannel.DISCORD
        )
    }
    joined = set()
    if on_server:
        joined = set(
            DiscordUser.objects.filter(
                user_id__in=[i.user_id for i in invites], id__in=on_server
            ).values_list("user_id", flat=True)
        )
    statuses = {}
    for key, invite in keys.items():
        if invite.user_id in joined:
            statuses[invite.pk] = STATUS_JOINED
        else:
            statuses[invite.pk] = _delivery_status(deliveries.get(key))
    return statuses


def roster(corporation: EveCorporation) -> Roster:
    """Everyone with a character in the corporation, one row per person,
    and whether they are on its Discord server."""
    guild = corporation.discord_guild
    if not is_connected(corporation) or guild is None or not guild.is_active:
        return Roster(state=STATE_NOT_CONNECTED)
    on_server = usable_member_ids(corporation.discord_guild)
    if on_server is None:
        return Roster(state=STATE_UNAVAILABLE)

    characters = EveCharacter.objects.filter(
        corporation_id=corporation.corporation_id
    ).values_list("user_id", "character_name")
    first_name: dict[int, str] = {}
    unregistered = 0
    for user_id, character_name in characters:
        if user_id is None:
            unregistered += 1
        elif user_id not in first_name or (
            character_name and character_name < first_name[user_id]
        ):
            first_name[user_id] = character_name or ""
    user_ids = list(first_name)
    names = _names(user_ids)
    discord_ids = dict(
        DiscordUser.objects.filter(user_id__in=user_ids).values_list(
            "user_id", "id"
        )
    )
    switched_off = _switched_off(user_ids)
    last = {}
    for invite in CorporationDiscordInvite.objects.filter(
        corporation=corporation, user_id__in=user_ids
    ).order_by("user_id", "-created_at"):
        last.setdefault(invite.user_id, invite)
    statuses = invite_statuses(list(last.values()), on_server)

    people = []
    for user_id in user_ids:
        discord_id = discord_ids.get(user_id)
        invite = last.get(user_id)
        people.append(
            Person(
                user_id=user_id,
                name=names.get(user_id) or first_name[user_id],
                discord_id=discord_id,
                on_server=discord_id is not None and discord_id in on_server,
                switched_off=user_id in switched_off,
                last_invited_at=invite.created_at if invite else None,
                last_status=statuses.get(invite.pk) if invite else None,
            )
        )
    people.sort(key=lambda p: p.name.lower())
    return Roster(state=STATE_READY, people=people, unregistered=unregistered)


def clean_note(note: str | None) -> str:
    note = (note or "").strip()
    if len(note) > NOTE_MAX_LENGTH:
        raise InviteError("note_too_long")
    if _MENTION.search(note):
        raise InviteError("note_mentions")
    return note


def sender_label(user, corporation: EveCorporation) -> str:
    """How the DM names who asked: "Name, CEO" or "Name, director"."""
    name = (
        _names([user.pk]).get(user.pk)
        or EveCharacter.objects.filter(user=user)
        .order_by("character_name")
        .values_list("character_name", flat=True)
        .first()
        or user.username
    )
    if user_is_ceo(user, corporation):
        return f"{name}, CEO"
    if user_is_director(user, corporation):
        return f"{name}, director"
    return name


@dataclass
class SendResult:
    sent: list[CorporationDiscordInvite]
    skipped: dict[int, str]

    @property
    def minutes(self) -> int:
        """About how long the DMs take to go out."""
        return max(1, -(-len(self.sent) // PILOTS_PER_MINUTE))


def send_invites(
    corporation: EveCorporation, sender, user_ids: list[int], note: str = ""
) -> SendResult:
    """Invite the picked people, skipping (with the reason) anyone who
    can't be. Raises InviteError when nobody can be checked."""
    note = clean_note(note)
    picked = list(dict.fromkeys(int(user_id) for user_id in user_ids))
    if not picked:
        raise InviteError("nobody_picked")
    if len(picked) > MAX_PER_SEND:
        raise InviteError("too_many")
    label = sender_label(sender, corporation)

    with transaction.atomic():
        # One send at a time per corporation, so the 7-day check holds.
        EveCorporation.objects.select_for_update().filter(
            pk=corporation.pk
        ).first()
        current = roster(corporation)
        if current.state != STATE_READY:
            raise InviteError(current.state)
        people = {person.user_id: person for person in current.people}
        now = timezone.now()
        skipped: dict[int, str] = {}
        invites = []
        for user_id in picked:
            person = people.get(user_id)
            reason = (
                SKIP_NOT_MEMBER if person is None else person.skip_reason(now)
            )
            if reason:
                skipped[user_id] = reason
                continue
            invites.append(
                CorporationDiscordInvite.objects.create(
                    corporation=corporation,
                    user_id=user_id,
                    sent_by=sender,
                    note=note,
                )
            )
        if invites:
            key = f"{DISCORD_INVITE_KEY}:{invites[0].pk}"
            CorporationDiscordInvite.objects.filter(
                pk__in=[invite.pk for invite in invites]
            ).update(delivery_key=key)
            for invite in invites:
                invite.delivery_key = key
            transaction.on_commit(
                lambda: _notify(corporation, invites, label, note, key)
            )
    return SendResult(sent=invites, skipped=skipped)


def _notify(corporation, invites, label: str, note: str, key: str) -> None:
    """One paced fan-out for the whole send. Runs after commit: a failure
    is logged, never raised into the request that already saved the
    invites (their status then reads as waiting)."""
    try:
        _queue(corporation, invites, label, note, key)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception(
            "Couldn't queue Discord invites %s for corporation %s",
            key,
            corporation.corporation_id,
        )


def _queue(corporation, invites, label: str, note: str, key: str) -> None:
    notify_users(
        User.objects.filter(pk__in=[invite.user_id for invite in invites]),
        DISCORD_INVITE_KEY,
        {
            "corporation": corporation.name,
            "sender": label,
            "note": note,
            "url": corporation_page_url(corporation),
        },
        idempotency_key=key,
        stagger_rate_limited_channels=True,
    )
