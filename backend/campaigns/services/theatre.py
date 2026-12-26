"""The Overview's theatre: structures the other side lost, and who flew.

Both read ``CampaignSideKillmail``, the record of every kill in the
campaign's scope (``services/battles.py``), so they count whether or not
one of our pilots.

- ``structure_losses``: the newest structures a Hostile lost, and whether
  our side was on the killmail ("us") or not ("third_party").
- ``active_pilots``: distinct pilots per side and per party over the last
  30 days, the feed's retention. It scans a month of mails, so it is
  precomputed after each kill sweep and only read from the cache.
"""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from app.cache import CachedRollup
from campaigns.models import (
    Campaign,
    CampaignParty,
    CampaignSideKillmail,
    PartyKind,
    PartySide,
    SideOutcome,
)
from campaigns.services.tickers import alliance_tickers
from eveonline.models import EveAlliance
from eveuniverse.models import EveSolarSystem, EveType

ACTIVE_DAYS = 30
KILLED_BY_US = "us"
KILLED_BY_THIRD_PARTY = "third_party"


def structure_losses(
    campaign: Campaign, limit: int = 3, offset: int = 0
) -> list[dict]:
    """The newest structures a Hostile lost in the campaign's scope,
    ``limit`` of them from ``offset``."""
    mails = list(
        CampaignSideKillmail.objects.filter(
            campaign=campaign,
            is_structure=True,
            victim_side=PartySide.ENEMY,
        ).order_by("-killmail_time", "-killmail_id")[offset : offset + limit]
    )
    systems = dict(
        EveSolarSystem.objects.filter(
            id__in={mail.solar_system_id for mail in mails}
        ).values_list("id", "name")
    )
    types = dict(
        EveType.objects.filter(
            id__in={mail.victim_ship_type_id for mail in mails}
        ).values_list("id", "name")
    )
    alliance_ids = {
        mail.victim_alliance_id for mail in mails if mail.victim_alliance_id
    }
    tickers = alliance_tickers(alliance_ids, campaign)
    names = dict(
        EveAlliance.objects.filter(alliance_id__in=alliance_ids).values_list(
            "alliance_id", "name"
        )
    )
    return [
        {
            "killmail_id": mail.killmail_id,
            "killmail_time": mail.killmail_time,
            "solar_system_id": mail.solar_system_id,
            "solar_system_name": systems.get(mail.solar_system_id, ""),
            "type_id": mail.victim_ship_type_id,
            "type_name": types.get(mail.victim_ship_type_id, ""),
            "alliance_id": mail.victim_alliance_id,
            "alliance_name": names.get(mail.victim_alliance_id, ""),
            "alliance_ticker": tickers.get(mail.victim_alliance_id, ""),
            "isk_value": mail.isk_value,
            "killed_by": (
                KILLED_BY_US
                if mail.outcome == SideOutcome.DESTROYED
                else KILLED_BY_THIRD_PARTY
            ),
            "zkillboard_url": (
                f"https://zkillboard.com/kill/{mail.killmail_id}/"
            ),
        }
        for mail in mails
    ]


class _PartyIndex:
    """The campaign's parties by entity, matched most specific first, as
    ``battles.Sides`` scores a mail."""

    ORDER = (
        (PartyKind.CHARACTER, 0),
        (PartyKind.CORPORATION, 1),
        (PartyKind.ALLIANCE, 2),
        (PartyKind.FACTION, 3),
    )

    def __init__(self, campaign: Campaign):
        self.by_kind: dict[str, dict[int, tuple[int, str]]] = {
            kind: {} for kind, _ in self.ORDER
        }
        for party in CampaignParty.objects.filter(campaign=campaign):
            if party.entity_id:
                self.by_kind[party.kind][int(party.entity_id)] = (
                    party.id,
                    party.side,
                )

    def match(self, pilot: list[int]) -> tuple[int, str] | None:
        for kind, column in self.ORDER:
            value = pilot[column] if column < len(pilot) else 0
            if value and value in self.by_kind[kind]:
                return self.by_kind[kind][value]
        return None


def compute_active_pilots(campaign: Campaign) -> dict:
    """Distinct pilots on a mail in the last 30 days, killer or victim,
    per side and per party. A pilot counts for the party they flew for
    on that mail; a side counts each pilot once."""
    since = timezone.now() - timedelta(days=ACTIVE_DAYS)
    parties = _PartyIndex(campaign)
    by_party: dict[int, set[int]] = {}
    by_side: dict[str, set[int]] = {side: set() for side in PartySide.values}
    rows = (
        CampaignSideKillmail.objects.filter(
            campaign=campaign, killmail_time__gte=since
        )
        .values_list("pilots", flat=True)
        .iterator(chunk_size=2000)
    )
    for pilots in rows:
        for pilot in pilots or []:
            found = parties.match(pilot)
            if found is None:
                continue
            party_id, side = found
            by_party.setdefault(party_id, set()).add(pilot[0])
            by_side[side].add(pilot[0])
    return {
        "days": ACTIVE_DAYS,
        "sides": {side: len(ids) for side, ids in by_side.items()},
        "parties": [
            {"party_id": party_id, "pilots": len(ids)}
            for party_id, ids in sorted(by_party.items())
        ],
    }


def _queue_refresh(campaign_id: int) -> None:
    # Imported here: the task module imports this service.
    from campaigns.tasks import (  # pylint: disable=import-outside-toplevel
        refresh_campaign_active_pilots,
    )

    refresh_campaign_active_pilots.apply_async(args=[campaign_id])


ACTIVE_PILOTS = CachedRollup(
    key="campaign_active_pilots:v1:{campaign_id}",
    ttl=3 * 60 * 60,
    lock_key="campaign_active_pilots:refreshing:{campaign_id}",
    lock_ttl=10 * 60,
    enqueue=_queue_refresh,
)


def active_pilots(campaign: Campaign) -> dict | None:
    """The cached counts, or None while the first refresh runs."""
    return ACTIVE_PILOTS.get_or_queue(campaign_id=campaign.id)


def refresh_active_pilots(campaign: Campaign) -> dict:
    counts = compute_active_pilots(campaign)
    ACTIVE_PILOTS.store(counts, campaign_id=campaign.id)
    return counts
