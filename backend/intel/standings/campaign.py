"""The first day: a campaign's sides become the first standings."""

from __future__ import annotations

from campaigns.models import (
    Campaign,
    CampaignParty,
    CampaignStatus,
    PartyKind,
    PartySide,
)
from intel.models import IntelEntity, IntelStanding
from intel.standings.groups import is_us
from intel.standings.members import coalition_of

SIDES = {
    PartySide.ALLY: IntelStanding.Standing.FRIEND,
    PartySide.ENEMY: IntelStanding.Standing.ENEMY,
}
# Under way first, then planned. A finished one's sides may have changed.
STATUSES = (
    CampaignStatus.ACTIVE,
    CampaignStatus.PAUSED,
    CampaignStatus.SCHEDULED,
)


def _groups(campaign: Campaign) -> list[dict]:
    found = []
    for party in CampaignParty.objects.filter(
        campaign=campaign,
        side__in=SIDES,
        kind__in=[PartyKind.ALLIANCE, PartyKind.CORPORATION],
    ):
        kind = str(party.kind)
        eve_id = (
            party.alliance_id
            if party.kind == PartyKind.ALLIANCE
            else party.corporation_id
        )
        if eve_id and not is_us(kind, eve_id):
            found.append(
                {
                    "kind": kind,
                    "id": eve_id,
                    "name": party.name,
                    "standing": SIDES[party.side],
                }
            )
    return found


def starting_campaign() -> dict | None:
    """The campaign to start from. One that is undisclosed is never named."""
    campaigns = Campaign.objects.filter(
        status__in=STATUSES, undisclosed=False
    ).order_by("-start_at")
    for campaign in sorted(campaigns, key=lambda c: STATUSES.index(c.status)):
        if groups := _groups(campaign):
            return {
                "id": campaign.id,
                "name": campaign.name,
                "groups": groups,
            }
    return None


def add_standings(groups: list[dict], user) -> int:
    """Save the sides as standings; a group that has one keeps it."""
    added = 0
    for group in groups:
        entity, _ = IntelEntity.objects.get_or_create(
            kind=group["kind"],
            eve_id=group["id"],
            defaults={"name": group["name"]},
        )
        if not entity.name:
            entity.name = group["name"]
            entity.save(update_fields=["name", "updated_at"])
        if coalition_of(entity):
            continue
        _, created = IntelStanding.objects.get_or_create(
            entity=entity,
            defaults={"standing": group["standing"], "set_by": user},
        )
        added += created
    return added
