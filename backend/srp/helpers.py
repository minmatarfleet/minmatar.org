import logging
import re
from datetime import datetime, timedelta
from random import randint
from typing import Optional

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from eveuniverse.models import EveSolarSystem, EveType
from pydantic import BaseModel, Field

from app.cache import cache_get, cache_set
from app.errors import ErrorResponse
from eveonline.client import EsiClient
from eveonline.models import EveCharacter, EveCharacterKillmail
from eveonline.helpers.characters import user_primary_character
from feed.models import FeedKillmail
from fleets.models import EveFleet, EveFleetInstance, EveFleetInstanceMember
from groups.helpers.feature_access import can_use_feature
from reminders.messages.rat_quotes import rat_quotes

from .models import (
    EveFleetShipReimbursement,
    ReimbursementAmountChange,
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)

logger = logging.getLogger(__name__)


class KillmailDetails(BaseModel):
    timestamp: datetime
    killmail_id: int
    victim_character: EveCharacter
    victim_primary_character: EveCharacter
    ship: EveType
    # The ESI link, also when the pilot pasted a zKillboard one.
    link: str = ""
    solar_system_id: Optional[int] = None
    items: list[dict] = Field(default_factory=list)

    class Config:
        arbitrary_types_allowed = True


class CharacterDoesNotExist(Exception):
    pass


class PrimaryCharacterDoesNotExist(Exception):
    pass


class UserCharacterMismatch(Exception):
    pass


class InvalidKillmailLink(Exception):
    pass


class KillmailNotStored(Exception):
    """A zKillboard link to a killmail we have not seen."""


class KillmailServiceUnavailable(Exception):
    """ESI didn't answer (an outage, error limit or network failure)."""


KILLMAIL_UNAVAILABLE = (
    "EVE's killmail service didn't answer. Try again in a few minutes."
)
KILLMAIL_NOT_STORED = (
    "We don't have this killmail yet. Paste the ESI link from its "
    "zKillboard page."
)
# ESI's answers for a killmail id and hash that don't match a killmail.
BAD_KILLMAIL_CODES = (400, 404, 422)


KILLMAIL_REGEX = re.compile(
    r"https:\/\/esi.evetech.net\/(?:(?:v\d+|latest)\/)?killmails\/(?P<id>\d+)\/(?P<hash>[a-f0-9]+)"
)


ZKILL_REGEX = re.compile(r"https?:\/\/(?:www\.)?zkillboard\.com\/kill\/(\d+)")


def esi_killmail_link(external_link: str) -> str:
    """The ESI link of a pasted killmail link; a zKillboard one is looked up.

    zKillboard's address has the killmail id but not its hash. We have both
    for what the feed saw and for what a pilot's own killmail sync read.
    zKillboard's API is never asked from a request
    (docs/architecture/external-limits.md).
    """
    external_link = external_link.strip()
    zkill = ZKILL_REGEX.match(external_link)
    if not zkill:
        return external_link
    killmail_id = int(zkill.group(1))
    killmail_hash = (
        FeedKillmail.objects.filter(killmail_id=killmail_id)
        .values_list("hash", flat=True)
        .first()
        or EveCharacterKillmail.objects.filter(id=killmail_id)
        .values_list("killmail_hash", flat=True)
        .first()
    )
    if not killmail_hash:
        raise KillmailNotStored()
    return f"https://esi.evetech.net/killmails/{killmail_id}/{killmail_hash}"


def _killmail(killmail_id: int, killmail_hash: str) -> dict:
    """The killmail as ESI returns it: from our feed, which keeps ESI's body,
    or from ESI when the feed doesn't have it."""
    stored = (
        FeedKillmail.objects.filter(
            killmail_id=killmail_id, hash=killmail_hash
        )
        .values("raw_killmail", "killmail_time", "solar_system_id")
        .first()
    )
    if stored and (stored["raw_killmail"] or {}).get("victim"):
        return {
            "victim": stored["raw_killmail"]["victim"],
            "killmail_time": stored["killmail_time"],
            "solar_system_id": stored["solar_system_id"],
        }
    try:
        response = EsiClient(None).get_character_killmail(
            killmail_id, killmail_hash
        )
    except OSError as error:
        raise KillmailServiceUnavailable(str(error)) from error
    if response.response_code in BAD_KILLMAIL_CODES:
        raise InvalidKillmailLink()
    if not response.success():
        raise KillmailServiceUnavailable(response.error_text())
    return response.data


def get_killmail_details(external_link: str, user: User):
    """
    Get details of a killmail
    """
    external_link = esi_killmail_link(external_link)
    # https://esi.evetech.net/killmails/133322837/02b813342e1bdb00e68a78e375b7b1547d7a9096
    killmail = KILLMAIL_REGEX.match(external_link)
    if not killmail:
        raise InvalidKillmailLink()
    killmail_id = int(killmail.group("id"))
    killmail_hash = killmail.group("hash")
    result = _killmail(killmail_id, killmail_hash)
    character_id = result["victim"]["character_id"]
    ship_type_id = result["victim"]["ship_type_id"]
    try:
        ship_type = EveType.objects.filter(
            id=ship_type_id
        ).first() or EsiClient(None).get_eve_type(ship_type_id)
    except OSError as error:
        # bravado's HTTPError and requests' errors are both OSErrors.
        raise KillmailServiceUnavailable(str(error)) from error

    primary_character = user_primary_character(user)
    if not primary_character:
        raise PrimaryCharacterDoesNotExist("Primary character does not exist")
    if not EveCharacter.objects.filter(character_id=character_id).exists():
        raise CharacterDoesNotExist(f"Character {character_id} does not exist")
    if not EveCharacter.objects.filter(
        character_id=character_id, user=user
    ).exists():
        raise UserCharacterMismatch("Character does not belong to user")

    character = EveCharacter.objects.get(character_id=character_id)
    return KillmailDetails(
        killmail_id=killmail_id,
        victim_character=character,
        victim_primary_character=primary_character,
        ship=ship_type,
        timestamp=result["killmail_time"],
        link=external_link,
        solar_system_id=result.get("solar_system_id"),
        items=result["victim"].get("items") or [],
    )


def killmail_system_name(details: KillmailDetails) -> str:
    return (
        EveSolarSystem.objects.filter(id=details.solar_system_id)
        .values_list("name", flat=True)
        .first()
        or ""
    )


def killmail_details_or_error(external_link: str, user: User):
    """``get_killmail_details``, or the Ninja error response for why not.

    Shared by resolve-killmail and the SRP submit so both explain an ESI
    outage the same way (503, try again) instead of "Unexpected error".
    """
    # pylint: disable=too-many-return-statements
    try:
        return get_killmail_details(external_link, user)
    except PrimaryCharacterDoesNotExist:
        return 404, {"detail": "Primary character does not exist"}
    except CharacterDoesNotExist as e:
        return 404, {"detail": str(e)}
    except UserCharacterMismatch:
        return 403, {"detail": "Character does not belong to user"}
    except InvalidKillmailLink:
        return 400, ErrorResponse.warn(
            "Killmail link not valid",
            f"Bad killmail link: '{external_link}'",
        )
    except KillmailNotStored:
        return 404, {"detail": KILLMAIL_NOT_STORED}
    except KillmailServiceUnavailable as e:
        return 503, ErrorResponse.warn(
            KILLMAIL_UNAVAILABLE,
            f"ESI killmail lookup failed: killmail={external_link} error={e}",
        )
    except Exception as e:  # pylint: disable=broad-exception-caught
        return 400, ErrorResponse.warn(
            "Unexpected error processing killmail",
            f"Error parsing killmail: user={user} killmail={external_link} error={e}",
        )


def get_latest_program_amount(
    ship: EveType,
) -> ShipReimbursementProgramAmount | None:
    """
    Latest program amount row for this exact ship type, or None if there is
    no program or no amount history.
    """
    program = ShipReimbursementProgram.objects.filter(
        eve_type_id=ship.id
    ).first()
    if not program:
        return None
    return program.amounts.order_by("-created_at", "-id").first()


def srp_program_amounts(type_ids) -> dict[int, int]:
    """
    {type_id: latest srp_value} for the hulls SRP pays for, in one query.
    Hulls without a program, or whose latest amount is 0, are left out.
    """
    amounts: dict[int, int] = {}
    for program in ShipReimbursementProgram.objects.filter(
        eve_type_id__in=set(type_ids)
    ).prefetch_related("amounts"):
        latest = max(
            program.amounts.all(),
            key=lambda row: (row.created_at, row.id),
            default=None,
        )
        if latest and latest.srp_value > 0:
            amounts[program.eve_type_id] = latest.srp_value
    return amounts


def visible_srp_amounts(user, type_ids) -> dict[int, int]:
    """The same, for what a page shows this viewer: empty without SRP access."""
    if not can_use_feature(user, "srp.view"):
        return {}
    return srp_program_amounts(type_ids)


def average_payout_seconds_approved_last_days(days: int = 90):
    """
    Mean seconds from created_at to approved_at for approved reimbursements
    in the rolling window. Rows without approved_at are excluded.
    """
    cutoff = timezone.now() - timedelta(days=days)
    pairs = list(
        EveFleetShipReimbursement.objects.filter(
            status="approved",
            created_at__gte=cutoff,
            approved_at__isnull=False,
        ).values_list("created_at", "approved_at")
    )
    if not pairs:
        return None, 0
    deltas = [
        (approved - created).total_seconds() for created, approved in pairs
    ]
    return sum(deltas) / len(deltas), len(deltas)


def select_fleet_instance_for_killmail(
    fleet: EveFleet, kill_time: datetime
) -> EveFleetInstance | None:
    """
    When multiple EveFleetInstance rows exist for a fleet, pick the instance
    whose time window best matches the killmail time. None when the fleet has
    no instance, or none that was running near the killmail.
    """
    qs = EveFleetInstance.objects.filter(eve_fleet=fleet).order_by(
        "-start_time"
    )
    if not qs.exists():
        return None
    instances = list(qs)

    def temporally_plausible(fi: EveFleetInstance) -> bool:
        if fi.start_time - timedelta(hours=1) > kill_time:
            return False
        if fi.end_time and fi.end_time + timedelta(hours=2) < kill_time:
            return False
        return True

    plausible = [fi for fi in instances if temporally_plausible(fi)]
    if plausible:
        return min(
            plausible,
            key=lambda fi: abs((fi.start_time - kill_time).total_seconds()),
        )
    return None


UNTRACKED_IN_FLEET = "Character not tracked in fleet"


def account_tracked_in_fleet(
    victim: EveCharacter, fleet_instance: EveFleetInstance
) -> bool:
    """
    True when another character on the victim's account was tracked in the
    fleet. A boxed alt (often a capital) is sometimes never in the FC's
    fleet while the pilot's main is.
    """
    if not victim.user_id:
        return False
    return EveFleetInstanceMember.objects.filter(
        eve_fleet_instance=fleet_instance,
        character_id__in=EveCharacter.objects.filter(
            user_id=victim.user_id
        ).values("character_id"),
    ).exists()


def is_valid_for_reimbursement(
    killmail: KillmailDetails, fleet: Optional[EveFleet]
):
    """
    Check if a character is valid for reimbursement.

    Returns (valid, reason). A valid request whose victim was not tracked
    in the fleet, while another character on the same account was, returns
    (True, UNTRACKED_IN_FLEET) so reviewers can be warned.
    """

    if fleet is None:
        return True, "Non-fleet SRP"

    fleet_instance = select_fleet_instance_for_killmail(
        fleet, killmail.timestamp
    )
    if fleet_instance is None:
        if EveFleetInstance.objects.filter(eve_fleet=fleet).exists():
            # The fleet was tracked, but not when this ship was lost.
            return False, "Lost outside the fleet's time"
        # A fleet that was never tracked: nothing to check the loss against,
        # so reviewers get the untracked warning.
        return True, UNTRACKED_IN_FLEET

    untracked = not EveFleetInstanceMember.objects.filter(
        eve_fleet_instance=fleet_instance,
        character_id=killmail.victim_character.character_id,
    ).exists()
    if untracked and not account_tracked_in_fleet(
        killmail.victim_character, fleet_instance
    ):
        logger.info(
            "Killmail %d not eligible for SRP, character %d not in fleet %d",
            killmail.killmail_id,
            killmail.victim_character.character_id,
            fleet.id,
        )
        return False, "Character not in fleet"

    if fleet_instance.end_time and (
        fleet_instance.end_time + timedelta(hours=2) < killmail.timestamp
    ):
        logger.info(
            "Killmail %d not eligible for SRP, lost after fleet %d ended (%s)",
            killmail.killmail_id,
            fleet.id,
            killmail.victim_character.character_id,
        )
        return False, "Lost after fleet ended"

    if fleet_instance.start_time - timedelta(hours=1) > killmail.timestamp:
        logger.info(
            "Killmail%d not eligible for SRP, lost before fleet %d started (%d)",
            killmail.killmail_id,
            fleet.id,
            killmail.victim_character.character_id,
        )
        return False, "Lost before fleet started"

    if untracked:
        return True, UNTRACKED_IN_FLEET
    return True, None


# ESI's name for EVE refusing a sender who mails too much, too fast.
MAIL_SPAM_ERROR = "MailStopSpamming"
ESI_RATE_LIMITED = (420, 429)
# When a claim's decision mail last went out, so a blocked mail waiting to be
# sent again is dropped if the pilot has been mailed since it was queued.
DECISION_MAILED_KEY = "srp:decision_mailed:v1:{reimbursement_id}"
DECISION_MAILED_TTL = 24 * 60 * 60


class DecisionMailFailed(Exception):
    """ESI refused the SRP decision mail. The message is ESI's error text.

    ``held_back``: EVE's limit on mails per sender, or ESI's rate limit,
    refused it, so nothing was sent and the same mail goes through later.
    """

    def __init__(self, message: str, *, held_back: bool = False):
        super().__init__(message)
        self.held_back = held_back


def decision_mailed_since(reimbursement_id: int, moment: float) -> bool:
    """True when a decision mail for this claim went out after ``moment``."""
    mailed_at = cache_get(
        DECISION_MAILED_KEY.format(reimbursement_id=reimbursement_id)
    )
    return mailed_at is not None and mailed_at >= moment


def send_decision_notification(
    reimbursement: EveFleetShipReimbursement, *, reason: str = ""
):
    # Future: route via notifications app + NOTIFICATIONS_EVE_MAIL_CHARACTER_ID
    # (BearThatCares) instead of this hardcoded sender.
    mail_character_id = 2116116149
    evemail = make_reimbursement_evemail(reimbursement, reason=reason)

    response = EsiClient(mail_character_id).send_evemail(evemail)
    if not response.success():
        # results() would raise "Cannot return data for failed ESI call
        # (906)", which hides what ESI said (MINMATAR-REST-API-P5).
        error = response.error_text()
        raise DecisionMailFailed(
            error,
            held_back=MAIL_SPAM_ERROR in error
            or response.response_code in ESI_RATE_LIMITED,
        )
    result = response.data
    cache_set(
        DECISION_MAILED_KEY.format(reimbursement_id=reimbursement.pk),
        timezone.now().timestamp(),
        DECISION_MAILED_TTL,
    )

    logger.info(
        f"Mail sent to {reimbursement.primary_character_id} for reimbursement"
    )
    return result


def make_reimbursement_evemail(reimbursement, *, reason: str = ""):
    mail_subject = "SRP Reimbursement Decision"
    if reimbursement.fleet:
        mail_body = f"Your SRP request for fleet {reimbursement.fleet.id} ({reimbursement.ship_name}) has been {reimbursement.status}."
    else:
        mail_body = f"Your non-fleet SRP request ({reimbursement.ship_name}) has been {reimbursement.status}."
    if reimbursement.status == "approved":
        mail_body += f" You have been reimbursed {reimbursement.amount:,} ISK."
    if reimbursement.status == "rejected" and reason:
        mail_body += f"\n\nReason: {reason}"

    # get random rat quote
    rat_quote_index = randint(0, len(rat_quotes) - 1)
    rat_quote = rat_quotes[rat_quote_index]

    mail_body += f"\n\n\n{rat_quote}\n\n\n"

    mail_body += "Best,\nMr. ThatCares"

    evemail = {
        "subject": mail_subject,
        "body": mail_body,
        "recipients": [
            {
                "recipient_id": reimbursement.primary_character_id,
                "recipient_type": "character",
            }
        ],
    }

    return evemail


# The claims whose amount may still change. An approved claim is paid, or about
# to be: its amount is a record of what the pilot got (issue #4221).
OUTSTANDING_STATUS = "pending"


def latest_program_amounts() -> dict[int, ShipReimbursementProgramAmount]:
    """The latest program amount row per hull type id."""
    latest = {}
    for program in ShipReimbursementProgram.objects.prefetch_related(
        "amounts"
    ):
        row = max(
            program.amounts.all(),
            key=lambda amount: (amount.created_at, amount.id),
            default=None,
        )
        if row:
            latest[program.eve_type_id] = row
    return latest


def is_filed_at_old_amount(
    reimbursement: EveFleetShipReimbursement,
    latest: Optional[ShipReimbursementProgramAmount],
) -> bool:
    """
    An outstanding request filed at an amount the hull no longer pays, that
    a manager has not chosen to keep (keep_filed_amounts points the request
    at the current amount row and leaves its amount alone).
    """
    if latest is None:
        return False
    if reimbursement.amount == latest.srp_value:
        return False
    return reimbursement.reimbursement_program_amount_id != latest.id


def outstanding_counts_by_hull() -> dict[int, dict]:
    """Open (pending) and filed-at-an-old-amount counts per hull."""
    latest = latest_program_amounts()
    counts: dict[int, dict] = {}
    for reimbursement in EveFleetShipReimbursement.objects.filter(
        status=OUTSTANDING_STATUS
    ).only(
        "id",
        "ship_type_id",
        "amount",
        "reimbursement_program_amount_id",
    ):
        row = counts.setdefault(
            reimbursement.ship_type_id, {"open": 0, "stale": 0}
        )
        row["open"] += 1
        if is_filed_at_old_amount(
            reimbursement, latest.get(reimbursement.ship_type_id)
        ):
            row["stale"] += 1
    return counts


def _hull_stale_requests(ship_type_id: int, *, lock: bool = False):
    latest = latest_program_amounts().get(ship_type_id)
    rows = EveFleetShipReimbursement.objects.filter(
        status=OUTSTANDING_STATUS, ship_type_id=ship_type_id
    )
    if lock:
        rows = rows.select_for_update()
    requests = [
        reimbursement
        for reimbursement in rows.order_by("created_at", "id")
        if is_filed_at_old_amount(reimbursement, latest)
    ]
    return latest, requests


def outstanding_recalculation_preview(
    limit: int = 50, ship_type_id: Optional[int] = None
) -> dict:
    """
    What recalculating every outstanding (pending) request would
    change, without saving anything. Amounts follow the latest program amount
    per hull; a hull with no program or amount history pays 0.

    With ``ship_type_id``, only that hull's requests filed at an old amount
    that a manager has not kept (is_filed_at_old_amount).
    """
    if ship_type_id is not None:
        row, outstanding = _hull_stale_requests(ship_type_id)
        latest = {ship_type_id: row} if row else {}
    else:
        outstanding = list(
            EveFleetShipReimbursement.objects.filter(
                status=OUTSTANDING_STATUS
            ).order_by("id")
        )
        latest = latest_program_amounts()
    changes = []
    current_total = 0
    new_total = 0
    for reimbursement in outstanding:
        row = latest.get(reimbursement.ship_type_id)
        new_amount = row.srp_value if row else 0
        current_total += reimbursement.amount
        new_total += new_amount
        if new_amount != reimbursement.amount:
            changes.append(
                {
                    "id": reimbursement.id,
                    "ship_name": reimbursement.ship_name,
                    "character_name": reimbursement.character_name,
                    "character_id": reimbursement.character_id,
                    "status": reimbursement.status,
                    "current_amount": reimbursement.amount,
                    "new_amount": new_amount,
                    "created_at": (
                        reimbursement.created_at.isoformat()
                        if reimbursement.created_at
                        else None
                    ),
                }
            )
    changes.sort(
        key=lambda change: abs(
            change["new_amount"] - change["current_amount"]
        ),
        reverse=True,
    )
    return {
        "outstanding_count": len(outstanding),
        "changed_count": len(changes),
        "current_total": current_total,
        "new_total": new_total,
        "changes": changes[:limit],
    }


def _set_amounts(requests, latest: dict, user) -> int:
    """
    Pay these locked requests the hull's latest amount, and log each amount
    that changed with who changed it.
    """
    for reimbursement in requests:
        row = latest.get(reimbursement.ship_type_id)
        old_amount = reimbursement.amount
        reimbursement.reimbursement_program_amount = row
        reimbursement.amount = row.srp_value if row else 0
        reimbursement.save(
            update_fields=[
                "reimbursement_program_amount",
                "amount",
                "updated_at",
            ]
        )
        if reimbursement.amount != old_amount:
            ReimbursementAmountChange.objects.create(
                reimbursement=reimbursement,
                old_amount=old_amount,
                new_amount=reimbursement.amount,
                changed_by=user,
            )
    return len(requests)


@transaction.atomic
def recalculate_outstanding(
    user, ship_type_id: Optional[int] = None, ids=None
) -> dict:
    """
    Apply the preview: rewrite every outstanding request's amount. With
    ``ship_type_id``, only the hull's requests filed at an old amount; with
    ``ids``, only those that are outstanding. The rows are locked, so a
    request approved at the same moment keeps the amount it was approved at.
    """
    if ship_type_id is not None:
        row, requests = _hull_stale_requests(ship_type_id, lock=True)
        latest = {ship_type_id: row}
    else:
        rows = EveFleetShipReimbursement.objects.select_for_update().filter(
            status=OUTSTANDING_STATUS
        )
        if ids is not None:
            rows = rows.filter(id__in=ids)
        requests = list(rows.order_by("id"))
        latest = latest_program_amounts()
    return {"updated": _set_amounts(requests, latest, user), "errors": 0}


def keep_filed_amounts(ship_type_id: int) -> dict:
    """
    Keep what a hull's outstanding requests were filed at: point them at
    the current amount row (so they stop showing as filed at an old
    amount) without changing their amount.
    """
    row, requests = _hull_stale_requests(ship_type_id)
    for reimbursement in requests:
        reimbursement.reimbursement_program_amount = row
        reimbursement.save(update_fields=["reimbursement_program_amount"])
    return {"updated": len(requests), "errors": 0}


def notify_fleet_denial(reimbursement: EveFleetShipReimbursement) -> None:
    """Tell the pilot their FC rejected the request (FLT-61).

    Goes through the notifications app: website on, Discord DM only if the
    pilot turned it on. The reason is never logged. A failure here never
    undoes the rejection.
    """
    # pylint: disable=import-outside-toplevel
    from app.links import site_url
    from notifications.service import notify_user

    if not reimbursement.user_id:
        return
    try:
        notify_user(
            reimbursement.user,
            "srp.fleet_denied",
            {
                "fleet_id": reimbursement.fleet_id,
                "ship_name": reimbursement.ship_name,
                "reason": reimbursement.denial_reason,
                "url": site_url("/ships/srp/losses/"),
            },
            idempotency_key=(
                f"srp.fleet_denied:{reimbursement.pk}:"
                f"{int(reimbursement.denied_at.timestamp())}"
            ),
        )
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception(
            "SRP denial notice failed for reimbursement %s", reimbursement.pk
        )
