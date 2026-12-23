"""Freight posts in the freight group's Discord channel.

Two posts, each switched on in the group's Settings tab (Discord section):

- ``freight_contract_alerts``: an embed for each new courier contract,
  sent after the 5-minute contract sync (``announce_new_contracts``).
- ``freight_daily_summary``: a bulleted list of outstanding and in-progress
  contracts with totals at the bottom, once a day
  (``post_daily_summary``).

Both go to the group's channel, or its tribe's when it has none. They
mention nobody (``allowed_mentions`` is empty), except an Urgent contract
from a Fleet Commander or an Express contract, which ping the Freighters
role. URGENT in the description of anyone else's contract is ignored
(``contract_kind``).

Contracts on alliance-only (shadow) routes stay off Discord, except that an
Urgent or Express one still pings the role, in a post that gives nothing
away about the contract (``hidden_contract_payload``).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from django.contrib.auth.models import AnonymousUser
from django.utils import timezone

from app.links import site_url
from discord.client import DiscordClient
from notifications.discord_format import escape_markdown
from tribes.helpers.publishing import group_role_mention
from freight.helpers.contract_display import (
    display_character,
    resolve_characters,
    resolve_location_names,
)
from freight.helpers.contract_kind import (
    CORPORATION,
    EXPRESS,
    STANDARD,
    URGENT,
    contract_kind,
    kind_context,
)
from freight.models import (
    freight_corporation_id,
    FREIGHT_TRIBE_GROUP_CODE,
    FreightContract,
    FreightContractAnnouncement,
    visible_freight_contracts,
)

logger = logging.getLogger(__name__)

# Only contracts issued this recently are announced, so turning alerts on
# (or a deploy) never posts a backlog. Syncs run every 5 minutes.
ANNOUNCE_WINDOW = timedelta(hours=2)
# Amber, for cargo; distinct from the fleet red and tribe blue embeds.
FREIGHT_COLOR = 0xE8A33D
CONTRACTS_PATH = "/market/freight/contracts"
PORTRAIT_URL = "https://images.evetech.net/characters/{id}/portrait?size=128"
# Discord rejects message content over 2000 characters.
MESSAGE_LIMIT = 2000
MAX_LINES_PER_LIST = 10
SILENT_FLAG = 4096
NO_MENTIONS = {"parse": []}


def is_freight_group(group) -> bool:
    return group.code == FREIGHT_TRIBE_GROUP_CODE


def _groups_with(flag: str) -> list:
    # pylint: disable-next=import-outside-toplevel
    from tribes.models import TribeGroup

    return [
        group
        for group in TribeGroup.objects.filter(
            code=FREIGHT_TRIBE_GROUP_CODE, is_active=True, **{flag: True}
        ).select_related("tribe")
        if group.effective_discord_channel_id
    ]


# Formatting ----------------------------------------------------------------


def format_isk(value) -> str:
    """45M, 1.25B, 850K: ISK the way haulers say it."""
    amount = int(value or 0)
    for divisor, suffix in ((10**12, "T"), (10**9, "B"), (10**6, "M")):
        if amount >= divisor:
            text = f"{amount / divisor:.2f}".rstrip("0").rstrip(".")
            return f"{text}{suffix}"
    if amount >= 10**3:
        return f"{amount / 10**3:.0f}K"
    return str(amount)


def format_m3(value) -> str:
    return f"{int(value or 0):,} m³"


def discord_time(moment: datetime | None, style: str = "R") -> str:
    """A Discord timestamp: each reader sees it in their own time zone."""
    if moment is None:
        return "—"
    return f"<t:{int(moment.timestamp())}:{style}>"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def _age(delta: timedelta) -> str:
    hours = int(delta.total_seconds() // 3600)
    if hours < 1:
        return "under an hour"
    if hours < 48:
        return _plural(hours, "hour")
    return _plural(hours // 24, "day")


def due_at(contract) -> datetime | None:
    if not contract.date_accepted or not contract.days_to_complete:
        return None
    return contract.date_accepted + timedelta(days=contract.days_to_complete)


class _Lookups:
    """Location names and pilots for a batch of contracts, in two queries."""

    def __init__(self, contracts):
        self.locations = resolve_location_names(
            {
                int(location_id)
                for c in contracts
                for location_id in (c.start_location_id, c.end_location_id)
                if location_id
            }
        )
        self.characters = resolve_characters(
            {
                character_id
                for c in contracts
                for character_id in (c.issuer_id, c.acceptor_id)
                if character_id
            }
        )

    def place(self, location_id) -> str:
        if not location_id:
            return "Unknown"
        return self.locations.get(int(location_id), "Unknown")

    def route(self, contract) -> str:
        start = self.place(contract.start_location_id)
        end = self.place(contract.end_location_id)
        return f"{start} → {end}"

    def pilot(self, character_id):
        """(name, character_id) of the pilot's main, or (None, id)."""
        if character_id == freight_corporation_id():
            return "the freight corp", None
        shown = display_character(self.characters.get(character_id))
        if shown is None:
            return None, character_id
        return shown.character_name, shown.character_id


# New contract embed ----------------------------------------------------------


KIND_LABELS = {
    URGENT: "Urgent courier contract",
    EXPRESS: "Express courier contract",
    CORPORATION: "Corporation courier contract",
    STANDARD: "New courier contract",
}
# Kinds that mention the Freighters role, and what follows the mention.
PING_TEXT = {
    URGENT: " urgent haul for content",
    EXPRESS: " express haul",
}
PINGED_KINDS = frozenset(PING_TEXT)

# Urgent red; the other kinds keep the cargo amber.
URGENT_COLOR = 0xD0342C


def new_contract_payload(
    contract, lookups: _Lookups | None = None, kind: str = STANDARD
) -> dict:
    """The embed for one new courier contract."""
    lookups = lookups or _Lookups([contract])
    issuer_name, issuer_id = lookups.pilot(contract.issuer_id)
    volume = int(contract.volume or 0)
    reward = int(contract.reward or 0)

    who = f"**{issuer_name}**" if issuer_name else "A pilot"
    description = f"{who} needs **{format_m3(volume)}** hauled."
    note = (contract.title or "").strip()
    if note:
        description += f"\n> {escape_markdown(note[:200])}"

    fields = [
        {"name": "💰 Reward", "value": f"{format_isk(reward)} ISK"},
        {
            "name": "🛡️ Collateral",
            "value": f"{format_isk(contract.collateral)} ISK",
        },
        {"name": "📦 Volume", "value": format_m3(volume)},
        {
            "name": "⏳ Expires",
            "value": discord_time(contract.date_expired),
        },
        {
            "name": "🕒 To complete",
            "value": (
                _plural(contract.days_to_complete, "day")
                if contract.days_to_complete
                else "—"
            ),
        },
        {
            "name": "📈 ISK per m³",
            "value": f"{reward / volume:,.0f}" if volume else "—",
        },
    ]
    for field in fields:
        field["inline"] = True

    embed = {
        "author": {
            "name": f"Freight · {KIND_LABELS.get(kind, KIND_LABELS[STANDARD])}"
        },
        "title": lookups.route(contract),
        "url": site_url(CONTRACTS_PATH),
        "description": description,
        "color": URGENT_COLOR if kind == URGENT else FREIGHT_COLOR,
        "fields": fields,
        "footer": {"text": f"Contract {contract.contract_id}"},
    }
    if contract.date_issued:
        embed["timestamp"] = contract.date_issued.isoformat()
    if issuer_id:
        embed["thumbnail"] = {"url": PORTRAIT_URL.format(id=issuer_id)}
    return {"embeds": [embed], "allowed_mentions": NO_MENTIONS}


def hidden_contract_payload(kind: str) -> dict:
    """The embed for a pinged haul on an alliance-only route.

    The channel may be read by pilots outside the alliance, so it says only
    that a haul is waiting: no route, pilot, amounts or description. The
    freight board shows the rest to those who may see it.
    """
    embed = {
        "author": {"name": f"Freight · {KIND_LABELS[kind]}"},
        "title": "Alliance route",
        "url": site_url(CONTRACTS_PATH),
        "description": "Alliance members can see it on the freight board.",
        "color": URGENT_COLOR if kind == URGENT else FREIGHT_COLOR,
    }
    return {"embeds": [embed], "allowed_mentions": NO_MENTIONS}


# Daily summary -----------------------------------------------------------------


def _outstanding_line(contract, lookups: _Lookups) -> str:
    issuer_name, _ = lookups.pilot(contract.issuer_id)
    parts = [
        f"**{lookups.route(contract)}**",
        format_m3(contract.volume),
        f"{format_isk(contract.reward)} reward",
        f"{format_isk(contract.collateral)} collateral",
        f"issued {discord_time(contract.date_issued)}",
    ]
    if issuer_name:
        parts.append(f"by {issuer_name}")
    return "- " + " · ".join(parts)


def _in_progress_line(contract, lookups: _Lookups, now: datetime) -> str:
    hauler, _ = lookups.pilot(contract.acceptor_id)
    due = due_at(contract)
    parts = [
        f"**{lookups.route(contract)}**",
        format_m3(contract.volume),
        f"{format_isk(contract.reward)} reward",
        hauler or "unknown hauler",
    ]
    if due is not None:
        overdue = " ⚠️ **overdue**" if due < now else ""
        parts.append(f"due {discord_time(due)}{overdue}")
    return "- " + " · ".join(parts)


def _capped(lines: list[str], cap: int) -> list[str]:
    if len(lines) <= cap:
        return lines
    return lines[:cap] + [f"- …and {len(lines) - cap} more"]


def _public(contracts):
    """Without the contracts on alliance-only (shadow) routes: the channel
    may be read by pilots outside the alliance."""
    return visible_freight_contracts(contracts, AnonymousUser())


def daily_summary_message(now: datetime | None = None) -> str:
    """Outstanding and in-progress contracts as bullets, totals last."""
    now = now or timezone.now()
    active = list(
        _public(FreightContract.objects.active()).order_by("date_issued", "pk")
    )
    outstanding = [c for c in active if c.status == "outstanding"]
    in_progress = [c for c in active if c.status == "in_progress"]
    delivered = list(
        _public(FreightContract.objects.finished()).filter(
            date_completed__gte=now - timedelta(days=1)
        )
    )
    lookups = _Lookups(active)

    outstanding_lines = [_outstanding_line(c, lookups) for c in outstanding]
    in_progress_lines = [
        _in_progress_line(c, lookups, now) for c in in_progress
    ]
    totals = _summary_lines(outstanding, in_progress, delivered, now)
    heading = f"## 📦 Freight board · {now:%a %d %b}"

    # Fewer lines per list until the message fits Discord's limit.
    for cap in range(MAX_LINES_PER_LIST, -1, -1):
        sections = [heading]
        if not active:
            sections.append("No outstanding or in-progress contracts. 🎉")
        if outstanding:
            sections.append(
                f"**Outstanding ({len(outstanding)})**\n"
                + "\n".join(_capped(outstanding_lines, cap))
            )
        if in_progress:
            sections.append(
                f"**In progress ({len(in_progress)})**\n"
                + "\n".join(_capped(in_progress_lines, cap))
            )
        sections.append("**Summary**\n" + "\n".join(totals))
        sections.append(
            f"[Open the freight board]({site_url(CONTRACTS_PATH)})"
        )
        message = "\n\n".join(sections)
        if len(message) <= MESSAGE_LIMIT:
            return message
    return message[:MESSAGE_LIMIT]


def _sum(contracts, field: str) -> int:
    return sum(int(getattr(c, field) or 0) for c in contracts)


def _summary_lines(outstanding, in_progress, delivered, now) -> list[str]:
    lines = [
        (
            f"- Outstanding: {_plural(len(outstanding), 'contract')} · "
            f"{format_m3(_sum(outstanding, 'volume'))} · "
            f"{format_isk(_sum(outstanding, 'reward'))} ISK in rewards"
        ),
        (
            f"- In progress: {_plural(len(in_progress), 'contract')} · "
            f"{format_isk(_sum(in_progress, 'collateral'))} ISK "
            "collateral in transit"
        ),
    ]
    issued = [c.date_issued for c in outstanding if c.date_issued]
    if issued:
        lines.append(f"- Oldest waiting: {_age(now - min(issued))}")
    overdue = [c for c in in_progress if (due_at(c) or now) < now]
    if overdue:
        lines.append(f"- Overdue: ⚠️ {_plural(len(overdue), 'contract')}")
    lines.append(
        f"- Delivered in the last 24 hours: "
        f"{_plural(len(delivered), 'contract')} · "
        f"{format_isk(_sum(delivered, 'reward'))} ISK earned"
    )
    return lines


# Sending -----------------------------------------------------------------------


def _post(channel_id: int, payload: dict, context: str) -> bool:
    try:
        DiscordClient().create_message(channel_id=channel_id, payload=payload)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Could not post %s to Discord channel %s",
            context,
            channel_id,
            exc_info=True,
        )
        return False
    return True


def announce_new_contracts(now: datetime | None = None) -> int:
    """Post each new outstanding courier contract once. Returns the count.

    A contract is claimed before it is posted, so overlapping syncs can't
    both send it; a post that fails everywhere is released for the next
    sync to try again.
    """
    groups = _groups_with("freight_contract_alerts")
    if not groups:
        return 0
    now = now or timezone.now()
    contracts = list(
        FreightContract.objects.filter(
            status="outstanding", date_issued__gte=now - ANNOUNCE_WINDOW
        )
        .exclude(
            contract_id__in=FreightContractAnnouncement.objects.values(
                "contract_id"
            )
        )
        .order_by("date_issued", "pk")
    )
    if not contracts:
        return 0
    lookups = _Lookups(contracts)
    channels = {group.effective_discord_channel_id for group in groups}
    context = kind_context(contracts)
    public_ids = set(
        _public(
            FreightContract.objects.filter(
                contract_id__in=[c.contract_id for c in contracts]
            )
        ).values_list("contract_id", flat=True)
    )
    announced = 0
    for contract in contracts:
        kind = contract_kind(contract, context)
        hidden = contract.contract_id not in public_ids
        if hidden and kind not in PINGED_KINDS:
            continue
        _, claimed = FreightContractAnnouncement.objects.get_or_create(
            contract_id=contract.contract_id
        )
        if not claimed:
            continue
        payload = (
            hidden_contract_payload(kind)
            if hidden
            else new_contract_payload(contract, lookups, kind)
        )
        if kind in PINGED_KINDS:
            payload = _with_freighters_ping(payload, groups, kind)
        label = f"freight contract {contract.contract_id}"
        sent = [_post(channel, payload, label) for channel in channels]
        if any(sent):
            announced += 1
        else:
            FreightContractAnnouncement.objects.filter(
                contract_id=contract.contract_id
            ).delete()
    return announced


def _with_freighters_ping(payload: dict, groups, kind: str) -> dict:
    """Mention the Freighters role: an Urgent contract (only a Fleet
    Commander's is, ``contract_kind``) or an Express one."""
    mentions = [group_role_mention(group) for group in groups]
    mentions = [mention for mention in mentions if mention]
    if not mentions:
        return payload
    role_ids = [mention[3:-1] for mention in mentions]
    return {
        **payload,
        "content": " ".join(mentions) + PING_TEXT[kind],
        "allowed_mentions": {"parse": [], "roles": role_ids},
    }


def post_daily_summary(now: datetime | None = None) -> int:
    """Post the daily freight board. Returns how many channels got it."""
    groups = _groups_with("freight_daily_summary")
    if not groups:
        return 0
    payload = {
        "content": daily_summary_message(now),
        "allowed_mentions": NO_MENTIONS,
        # A digest, not an alert: nobody's phone buzzes.
        "flags": SILENT_FLAG,
    }
    channels = {group.effective_discord_channel_id for group in groups}
    return sum(
        _post(channel, payload, "freight daily summary")
        for channel in channels
    )
