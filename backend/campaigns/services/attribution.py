"""Attribute killmails to campaigns.

The zKill stream is the fast path but never the only one: a 48-hour sweep,
pilots' own synced killmails and the LP kill-payout cross-check each
recover a mail the stream missed. Every campaign mail records which sources
saw it and which saw it first.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from feed.helpers.capital_ships import is_capital_ship_type
from feed.models import FeedKillmail

from campaigns.helpers import CampaignPilots, counting_campaigns
from campaigns.models import (
    COUNTING_STATUSES,
    Campaign,
    CampaignKillmail,
    CampaignKillmailParticipant,
    CampaignSystem,
    KillmailOutcome,
)
from campaigns.services import structures as structure_service
from campaigns.services.kill_scope import (
    kill_scope_system_ids,
    monitor_kill_scope,
)
from eveonline.killmail_classes import CAPSULE_TYPE_IDS
from eveonline.models import EveCharacter

logger = logging.getLogger(__name__)

POD_GROUP_TYPE_IDS = CAPSULE_TYPE_IDS


def attribute_feed_killmail(
    feed_killmail, source: str = "stream", rosters: dict | None = None
) -> int:
    """Attribute one FeedKillmail row to every campaign that wants it.

    ``rosters`` lets a caller processing many mails load the pilots who
    count once instead of once per mail. Returns how many campaigns the mail
    landed in.
    """
    raw = feed_killmail.raw_killmail or {}
    zkb = feed_killmail.zkb_meta or {}
    moment = feed_killmail.killmail_time
    count = 0
    pilots = None

    for campaign in counting_campaigns(
        feed_killmail.solar_system_id, moment, kill_scope=True
    ):
        _record_sides(campaign, feed_killmail, rosters)
        if pilots is None:
            pilots = _pilots_for(raw, rosters)
        if _attribute_one(campaign, feed_killmail, raw, zkb, source, pilots):
            count += 1
    return count


def _record_sides(campaign: Campaign, feed_killmail, cache: dict | None):
    """Score the mail by side for the war totals and battles
    (``services/battles.py``). Every mail in scope counts there, one of our
    pilots on it or not. A failure here never stops attribution."""
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services import battles

    try:
        sides = None
        if cache is not None:
            key = ("sides", campaign.id)
            if key not in cache:
                cache[key] = battles.Sides(campaign)
            sides = cache[key]
        battles.record_feed_killmail(campaign, feed_killmail, sides=sides)
    except Exception:  # pylint: disable=broad-except
        logger.exception(
            "Side scoring failed for killmail %s in campaign %s",
            feed_killmail.killmail_id,
            campaign.id,
        )


def _character_ids(raw: dict) -> list:
    """Everyone on the mail, victim first."""
    return [(raw.get("victim") or {}).get("character_id")] + [
        attacker.get("character_id") for attacker in raw.get("attackers") or []
    ]


def _pilots_for(raw: dict, cache: dict | None) -> CampaignPilots:
    if cache is None:
        return CampaignPilots(_character_ids(raw))
    if "pilots" not in cache:
        cache["pilots"] = CampaignPilots()
    return cache["pilots"]


def _attribute_one(
    campaign: Campaign,
    feed_killmail,
    raw: dict,
    zkb: dict,
    source: str,
    pilots: CampaignPilots,
) -> bool:
    moment = feed_killmail.killmail_time
    if not pilots:
        return False

    victim = raw.get("victim") or {}
    attackers = raw.get("attackers") or []

    included = pilots.resolve(_character_ids(raw))
    if not included:
        return False

    victim_character_id = victim.get("character_id")
    if victim_character_id in included and _counted_as_kill(
        campaign, feed_killmail
    ):
        # An enemy who has joined us since: the kill stays a kill.
        del included[victim_character_id]
    our_attackers = [
        a
        for a in attackers
        if a.get("character_id") and a.get("character_id") in included
    ]

    outcome = _outcome(victim_character_id in included, our_attackers)

    campaign_system = CampaignSystem.objects.filter(
        campaign=campaign,
        solar_system_id=feed_killmail.solar_system_id,
        retired_at__isnull=True,
    ).first()
    has_structure = campaign.structures.filter(
        solar_system_id=feed_killmail.solar_system_id
    ).exists()
    # Ops theaters (is_fw_objective=False) do not score ship kills unless a
    # campaign structure sits in the system (citadel bash path). A campaign
    # with the Destruction feature counts its whole area: counting_campaigns
    # only hands it mails from inside (services/kill_scope.py).
    fw_objective = bool(campaign_system and campaign_system.is_fw_objective)
    if (
        not fw_objective
        and not has_structure
        and not campaign.destruction_enabled
    ):
        return False

    ship_type_id = victim.get("ship_type_id")
    is_pod = ship_type_id in POD_GROUP_TYPE_IDS
    is_structure = structure_service.is_structure_type(ship_type_id)
    is_capital = (not is_structure) and is_capital_ship_type(ship_type_id)
    matched_structure = structure_service.match_structure_for_killmail(
        campaign,
        solar_system_id=feed_killmail.solar_system_id,
        ship_type_id=ship_type_id,
    )
    killer = final_blow(attackers)
    known_names = _known_character_names(
        victim_character_id, killer.get("character_id")
    )

    with transaction.atomic():
        mail, created = CampaignKillmail.objects.get_or_create(
            campaign=campaign,
            killmail_id=feed_killmail.killmail_id,
            defaults={
                "killmail_hash": feed_killmail.hash or "",
                "killmail_time": moment,
                "solar_system_id": feed_killmail.solar_system_id,
                "victim_character_id": victim_character_id,
                "victim_character_name": known_names.get(
                    victim_character_id, ""
                ),
                "victim_corporation_id": victim.get("corporation_id"),
                "victim_alliance_id": victim.get("alliance_id"),
                "victim_faction_id": victim.get("faction_id"),
                "victim_ship_type_id": ship_type_id,
                "killer_character_id": killer.get("character_id"),
                "killer_character_name": known_names.get(
                    killer.get("character_id"), ""
                ),
                "killer_faction_id": killer.get("faction_id"),
                "isk_value": int(zkb.get("totalValue") or 0),
                "is_pod": is_pod,
                "is_solo": bool(zkb.get("solo")),
                "is_structure": is_structure,
                "is_capital": is_capital,
                "structure": matched_structure,
                "attacker_count": len(attackers),
                "enlisted_attacker_count": len(our_attackers),
                "outcome": outcome,
                "sources": [source],
                "first_seen_via": source,
                "on_zkillboard": source == "stream",
            },
        )

        if not created:
            changed = False
            update_fields = []
            if source not in (mail.sources or []):
                mail.sources = list(mail.sources or []) + [source]
                update_fields.append("sources")
                changed = True
            changed = (
                _mark_seen_on_zkillboard(mail, source, update_fields)
                or changed
            )
            # Re-resolve: characters move between users and pilots join
            # mid-campaign, so a sweep can legitimately change the outcome.
            if mail.outcome != outcome or (
                mail.enlisted_attacker_count != len(our_attackers)
            ):
                mail.outcome = outcome
                mail.enlisted_attacker_count = len(our_attackers)
                update_fields.extend(["outcome", "enlisted_attacker_count"])
                changed = True
            if (
                mail.is_structure != is_structure
                or mail.is_capital != is_capital
            ):
                mail.is_structure = is_structure
                mail.is_capital = is_capital
                update_fields.extend(["is_structure", "is_capital"])
                changed = True
            if matched_structure and mail.structure_id != matched_structure.id:
                mail.structure = matched_structure
                update_fields.append("structure")
                changed = True
            changed = (
                _fill_blank_names(
                    mail,
                    known_names,
                    victim_character_id,
                    killer.get("character_id"),
                    update_fields,
                )
                or changed
            )
            if changed:
                mail.save(update_fields=update_fields)

        _write_participants(mail, victim, attackers, included)

        if (
            created
            and matched_structure
            and outcome == KillmailOutcome.KILL
            and is_structure
        ):
            structure_service.mark_destroyed(matched_structure, mail)

    return created


def _outcome(victim_is_ours: bool, our_attackers: list) -> str:
    if not victim_is_ours:
        return KillmailOutcome.KILL
    return KillmailOutcome.AWOX if our_attackers else KillmailOutcome.LOSS


def _counted_as_kill(campaign: Campaign, feed_killmail) -> bool:
    return CampaignKillmail.objects.filter(
        campaign=campaign,
        killmail_id=feed_killmail.killmail_id,
        outcome=KillmailOutcome.KILL,
    ).exists()


def _mark_seen_on_zkillboard(mail, source: str, update_fields: list) -> bool:
    """A later stream sighting means zKill has the mail ESI found first."""
    if source != "stream" or mail.on_zkillboard:
        return False
    mail.on_zkillboard = True
    update_fields.append("on_zkillboard")
    return True


def _fill_blank_names(
    mail,
    known_names: dict[int, str],
    victim_character_id: int | None,
    killer_id: int | None,
    update_fields: list,
) -> bool:
    """Copy a name we already hold onto a mail that arrived without one."""
    changed = False
    victim_name = known_names.get(victim_character_id, "")
    if victim_name and not mail.victim_character_name:
        mail.victim_character_name = victim_name
        update_fields.append("victim_character_name")
        changed = True
    killer_name = known_names.get(killer_id, "")
    if killer_name and not mail.killer_character_name:
        mail.killer_character_name = killer_name
        update_fields.append("killer_character_name")
        changed = True
    return changed


def _known_character_names(*character_ids: int | None) -> dict[int, str]:
    """Names we already hold, so the killfeed does not wait on ESI."""
    ids = [character_id for character_id in character_ids if character_id]
    if not ids:
        return {}
    return dict(
        EveCharacter.objects.filter(character_id__in=ids)
        .exclude(character_name="")
        .values_list("character_id", "character_name")
    )


def final_blow(attackers: list) -> dict:
    """The attacker who landed the final blow, else the top damage dealer."""
    for attacker in attackers:
        if attacker.get("final_blow"):
            return attacker
    if attackers:
        return max(attackers, key=lambda row: int(row.get("damage_done") or 0))
    return {}


def _write_participants(mail, victim: dict, attackers: list, included: dict):
    """Store one row per character on the mail that belongs to us."""
    rows = []
    victim_character_id = victim.get("character_id")
    if victim_character_id and victim_character_id in included:
        rows.append(
            {
                "character_id": victim_character_id,
                "user_id": included[victim_character_id],
                "enlisted": True,
                "role": "victim",
                "ship_type_id": victim.get("ship_type_id"),
                "damage_done": 0,
                "final_blow": False,
            }
        )
    for attacker in attackers:
        character_id = attacker.get("character_id")
        if not character_id or character_id not in included:
            continue
        rows.append(
            {
                "character_id": character_id,
                "user_id": included[character_id],
                "enlisted": True,
                "role": "attacker",
                "ship_type_id": attacker.get("ship_type_id"),
                "damage_done": int(attacker.get("damage_done") or 0),
                "final_blow": bool(attacker.get("final_blow")),
            }
        )

    for row in rows:
        CampaignKillmailParticipant.objects.update_or_create(
            killmail=mail,
            character_id=row["character_id"],
            defaults=row,
        )


def sweep_campaign(campaign: Campaign, hours: int = 48) -> dict:
    """Re-attribute recent feed killmails in one campaign's systems."""
    since = timezone.now() - timedelta(hours=hours)
    system_ids = (
        kill_scope_system_ids(campaign)
        if campaign.destruction_enabled
        else set(campaign.system_ids())
    )
    if not system_ids:
        return {"scanned": 0, "attributed": 0}

    scanned = 0
    attributed = 0
    rosters: dict = {}
    queryset = FeedKillmail.objects.filter(
        solar_system_id__in=system_ids, killmail_time__gte=since
    ).iterator()
    for feed_killmail in queryset:
        scanned += 1
        attributed += attribute_feed_killmail(
            feed_killmail, source="sweep", rosters=rosters
        )
    return {"scanned": scanned, "attributed": attributed}


def sweep_recent(hours: int = 48) -> dict:
    """Re-attribute every feed killmail in campaign systems for a window.

    Cheap insurance against a mail that arrived while a campaign was being
    created, a character that changed hands, or a pilot who joined after the
    fight.
    """
    since = timezone.now() - timedelta(hours=hours)
    campaigns = Campaign.objects.filter(status__in=COUNTING_STATUSES)
    system_ids = set()
    for campaign in campaigns:
        if campaign.destruction_enabled:
            monitor_kill_scope(campaign)
            system_ids.update(kill_scope_system_ids(campaign))
        else:
            system_ids.update(campaign.system_ids())
    if not system_ids:
        return {"scanned": 0, "attributed": 0}

    scanned = 0
    attributed = 0
    rosters: dict = {}
    queryset = FeedKillmail.objects.filter(
        solar_system_id__in=system_ids, killmail_time__gte=since
    ).iterator()
    for feed_killmail in queryset:
        scanned += 1
        attributed += attribute_feed_killmail(
            feed_killmail, source="sweep", rosters=rosters
        )
    return {"scanned": scanned, "attributed": attributed}
