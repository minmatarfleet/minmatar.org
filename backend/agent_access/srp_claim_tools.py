"""Fills in an SRP request for the pilot to approve (#3850).

The loss is read with the site's own check, so what can't be claimed is
refused before anything is filed. The pilot sends it on the site, and the
people who pay SRP decide on it there: no tool does.
"""

from __future__ import annotations

from datetime import datetime

from fleets.models import EveFleet
from groups.helpers.feature_access import can_use_feature
from manage_hub.assistant_requests import THE_PILOT
from srp.claim_window import CLAIM_DAYS
from srp.endpoints.requests.post_request import create_srp_request
from srp.endpoints.requests.schemas import (
    COMMENTS_MAX_LENGTH,
    CreateSrpRequest,
    SrpCategory,
)
from srp.endpoints.resolve.post_resolve_killmail import (
    resolve_killmail_for_srp,
)
from srp.endpoints.resolve.schemas import ResolveKillmailRequest

from . import site_calls
from .arguments import choice_of, misfit, text, whole_id
from .models import AgentArea
from .plans import eve_time
from .rules import Action, ChangeTool, Plan
from .site_calls import NOT_FOUND, SiteRefused
from .wording import said

NOT_CLAIMED = "not claimed"

CLAIM = {
    "claim": Action(
        (
            "Is what happened in the pilot's own words?",
            "Was it on a fleet, and is this that fleet?",
            "Whose ship was it: the pilot's or their corporation's?",
        ),
        approver=THE_PILOT,
    )
}


def _moment(value: str) -> str:
    return eve_time(datetime.fromisoformat(value.replace("Z", "+00:00")))


def _claimable(user, link: str, fleet_id: int | None) -> dict:
    """The loss as the site reads it, or why it can't be claimed."""
    loss = site_calls.call(
        user,
        resolve_killmail_for_srp,
        payload=ResolveKillmailRequest(
            external_killmail_link=link, fleet_id=fleet_id
        ),
    )
    ship = loss["ship_name"]
    if loss["filed"]:
        raise SiteRefused(f"This {ship} has an SRP request already.")
    if loss["expired"]:
        raise SiteRefused(
            f"SRP must be asked for within {CLAIM_DAYS} days of the loss."
        )
    if not loss["amount"]:
        raise SiteRefused(f"SRP doesn't cover a {ship}.")
    if loss["fleet_check"] and loss["fleet_check"]["problem"]:
        raise SiteRefused(
            f"This fleet doesn't cover it: {loss['fleet_check']['problem']}"
        )
    return loss


def _about(loss: dict, fleet_id: int | None) -> dict:
    """What the pilot should know before they send it."""
    about = {
        "effect": "The people who pay SRP see the request once the pilot "
        "approves it on the site. A combat log can be added only there."
    }
    if fleet_id is None:
        flown = [
            {"fleet_id": row["id"], "start_time": row["start_time"]}
            for row in loss["candidate_fleets"]
            if row["in_fleet"] and not site_calls.private_fleet(row["id"])
        ]
        if flown:
            about["was_in_fleets"] = flown
    elif not loss["fleet_check"]["in_fleet"]:
        about["warning"] = (
            "This character wasn't seen in that fleet. The people who pay "
            "SRP are told so."
        )
    return about


def _plan_claim(user, args: dict) -> Plan:
    link = args["killmail_link"].strip()
    words = args["what_happened"].strip()
    if not words:
        raise misfit("what_happened says how the ship was lost.")
    fleet_id = args.get("fleet_id")
    fleet = None
    if fleet_id is not None:
        fleet = EveFleet.objects.filter(pk=fleet_id).first()
        if fleet is None or site_calls.private_fleet(fleet_id):
            raise SiteRefused(NOT_FOUND)
    if not can_use_feature(user, "srp.submit", fleet=fleet):
        raise SiteRefused("The site doesn't let you ask for SRP.")
    loss = _claimable(user, link, fleet_id)
    corporation_ship = args.get("corporation_ship", False)
    category = args.get("category")

    def save():
        site_calls.call(
            user,
            create_srp_request,
            payload=CreateSrpRequest(
                external_killmail_link=link,
                **({"fleet_id": fleet_id} if fleet else {}),
                is_corp_ship=corporation_ship,
                category=category,
                comments=words,
            ),
        )

    return Plan(
        target=f"SRP for {loss['victim_character_name']}'s "
        f"{loss['ship_name']}, killmail {loss['killmail_id']}",
        before=NOT_CLAIMED,
        after=said(
            {
                "asks for": f"{loss['amount']:,} ISK",
                "lost": _moment(loss["killmail_time"]),
                "in": loss["solar_system_name"],
                "fleet": (
                    f"{fleet_id}, {eve_time(fleet.start_time)}"
                    if fleet
                    else "none"
                ),
                "ship of": (
                    "the corporation" if corporation_ship else "the pilot"
                ),
                "role": category or "",
                "what happened": f"“{words}”",
            }
        ),
        save=save,
        # A claim already filed never gets this far.
        now=lambda: NOT_CLAIMED,
        about=_about(loss, fleet_id),
        text=words,
    )


SRP_CLAIM_TOOLS = (
    ChangeTool(
        "claim_srp",
        AgentArea.SRP,
        "Fills in a ship reimbursement (SRP) request for one of the pilot's "
        "own losses. The pilot sends it on the site. list_srp_requests, "
        "section losses, shows what they could claim.",
        {
            "action": choice_of("What to do.", CLAIM),
            "killmail_link": text(
                "The external killmail link, copied from the game.", 500
            ),
            "what_happened": text(
                "How the ship was lost, in the pilot's words.",
                COMMENTS_MAX_LENGTH,
            ),
            "fleet_id": whole_id(
                "The fleet it was lost on. Left out: not on a fleet."
            ),
            "corporation_ship": {
                "type": "boolean",
                "description": "True when the corporation owned the ship.",
            },
            "category": choice_of(
                "The ship's role.", [option.value for option in SrpCategory]
            ),
        },
        ("action", "killmail_link", "what_happened"),
        "action",
        CLAIM,
        _plan_claim,
        ("killmail_link",),
    ),
)
