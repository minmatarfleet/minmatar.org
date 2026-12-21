"""Timer API tokens: a party outside the alliance adds timers to a campaign.

A manager mints a token for one of the campaign's allies or third parties
and hands it over. Their tool sends timers with it
(``POST /api/campaigns/{slug}/timers``) and may read the whole board
(``GET``); each timer remembers the token, so
the board shows which party sent it. A token stops working when it is
revoked, when its party is removed from the campaign, or when the campaign
stops taking timers. See ``docs/campaigns/timer-api.md``.
"""

from __future__ import annotations

import hashlib
import secrets

from django.db.models import Count, F
from django.utils import timezone

from notifications.rate_limit import acquire

from campaigns.models import (
    Campaign,
    CampaignParty,
    CampaignTimerToken,
    PartySide,
)
from campaigns.services.discord_reports import REPORTING_STATUSES

# Tokens start with this, so they are easy to recognise in a leaked paste.
TOKEN_PREFIX = "mtt_"
# Characters of the token shown in Settings to tell tokens apart.
SHOWN_CHARACTERS = 8

# Sides a token may be minted for. Enemies never get one.
TOKEN_SIDES = (PartySide.ALLY, PartySide.THIRD_PARTY)

# Requests one token may make per window; every request counts, accepted
# or not, so a broken client can't flood the board or the intel channels.
RATE_LIMIT = 30
RATE_WINDOW_SECONDS = 60 * 60
# Reading the board (GET .../timers) has its own, larger bucket, so a tool
# polling the board never uses up the allowance for sending timers.
READ_RATE_LIMIT = 120


class TokenError(ValueError):
    """Why a token can't be minted."""


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def mint(
    campaign: Campaign, party: CampaignParty, user, label: str = ""
) -> tuple[CampaignTimerToken, str]:
    """A new token for ``party``: the row, and the token, shown only now."""
    if party.campaign_id != campaign.id:
        raise TokenError("That party is not on this campaign.")
    if party.side not in TOKEN_SIDES:
        raise TokenError("Only allies and third parties get a timer token.")
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    row = CampaignTimerToken.objects.create(
        campaign=campaign,
        party=party,
        party_name=party.name,
        party_ticker=party.ticker or "",
        label=(label or "").strip()[:64],
        token_hash=hash_token(token),
        prefix=token[: len(TOKEN_PREFIX) + SHOWN_CHARACTERS],
        created_by=user,
    )
    return row, token


def revoke(row: CampaignTimerToken, user) -> CampaignTimerToken:
    if row.revoked_at is None:
        row.revoked_at = timezone.now()
        row.revoked_by = user
        row.save(update_fields=["revoked_at", "revoked_by"])
    return row


def find(token: str) -> CampaignTimerToken | None:
    """The live token this string is, or None. A revoked token, or one
    whose party has left the campaign or is now an enemy, is no token at all.
    """
    if not token or not token.startswith(TOKEN_PREFIX):
        return None
    return (
        CampaignTimerToken.objects.select_related("campaign", "party")
        .filter(
            token_hash=hash_token(token),
            revoked_at__isnull=True,
            party__side__in=TOKEN_SIDES,
        )
        .first()
    )


def rate_limited(row: CampaignTimerToken, read: bool = False) -> bool:
    """Take this request from the token's bucket (``RATE_LIMIT`` an hour,
    or ``READ_RATE_LIMIT`` for reads, bursting to all of them); True once it
    is empty. The shared token bucket is Redis-safe: it refuses when Redis
    can't answer."""
    limit = READ_RATE_LIMIT if read else RATE_LIMIT
    bucket = "timer-token-read" if read else "timer-token"
    allowed = acquire(
        f"campaigns:{bucket}:{row.id}",
        rate_per_second=limit / RATE_WINDOW_SECONDS,
        capacity=limit,
    )[0]
    return not allowed


def refusal(
    row: CampaignTimerToken, slug: str, read: bool = False
) -> tuple[int, str] | None:
    """Why this request with ``row`` is refused, as (status, detail), or
    None. Sending and reading share these rules: the token's own campaign
    only, within its hourly allowance, while the campaign takes timers. A
    request that gets as far as the allowance marks the token as used."""
    campaign = row.campaign
    if campaign.slug != slug:
        return 403, "This token is for a different campaign."
    if rate_limited(row, read=read):
        limit = READ_RATE_LIMIT if read else RATE_LIMIT
        what = "reads" if read else "requests"
        return 429, (
            f"Too many requests: {limit} {what} an hour per token. "
            "Try again later."
        )
    touch(row)
    if campaign.status not in REPORTING_STATUSES or not campaign.features.get(
        "timers"
    ):
        return 403, "This campaign isn't taking timers right now."
    return None


def touch(row: CampaignTimerToken) -> None:
    CampaignTimerToken.objects.filter(id=row.id).update(
        last_used_at=timezone.now()
    )


def token_rows(campaign: Campaign) -> list[dict]:
    """Every token on the campaign, live ones first, newest first."""
    # pylint: disable-next=import-outside-toplevel
    from eveonline.helpers.characters.characters import (
        user_primary_character,
    )

    rows = (
        CampaignTimerToken.objects.filter(campaign=campaign)
        .select_related("created_by", "party")
        .annotate(timer_count=Count("timers"))
        .order_by(F("revoked_at").asc(nulls_first=True), "-created_at")
    )
    names: dict[int, str] = {}

    def name_of(user) -> str:
        if user is None:
            return ""
        if user.id not in names:
            character = user_primary_character(user)
            names[user.id] = (
                character.character_name if character else user.username
            )
        return names[user.id]

    return [
        {
            "id": row.id,
            "party_id": row.party_id,
            "party_name": row.party_name,
            "party_ticker": row.party_ticker,
            "label": row.label,
            "prefix": row.prefix,
            "created_at": row.created_at,
            "created_by": name_of(row.created_by),
            "last_used_at": row.last_used_at,
            "revoked_at": row.revoked_at,
            "timers": row.timer_count,
            # Removing the party, or making it an enemy, ends the token too.
            "active": row.revoked_at is None
            and row.party is not None
            and row.party.side in TOKEN_SIDES,
        }
        for row in rows
    ]
