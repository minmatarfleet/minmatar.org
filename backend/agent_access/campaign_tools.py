"""What a pilot does in a campaign through their assistant (#3850).

Every one saves with the website's own endpoint function. An undisclosed
campaign, or a draft, answers like one that doesn't exist.

Left to the site: the voice channel of a gang.
"""

from __future__ import annotations

from campaigns.endpoints.member import (
    form_gang,
    report_advantage,
)
from campaigns.endpoints.schemas import (
    AdvantageRequest,
    GangRequest,
)
from campaigns.models import (
    Campaign,
    CampaignStatus,
    CampaignSystem,
)
from manage_hub.assistant_requests import THE_PILOT

from . import site_calls
from .arguments import choice_of, need, text
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import SiteRefused
from .trial import adding, tried
from .wording import amount, one_line, said

SLUG = text("The campaign's slug, from the list section of get_campaign.", 64)
PERCENT = {
    "type": "number",
    "description": "In percent, as the game shows it in the system.",
    "minimum": 0,
    "maximum": 100,
}


def _campaign(args: dict) -> Campaign:
    campaign = (
        Campaign.objects.filter(slug=args["slug"], undisclosed=False)
        .exclude(status=CampaignStatus.DRAFT)
        .first()
    )
    if campaign is None:
        raise SiteRefused(site_calls.NOT_FOUND)
    return campaign


# Reporting a system -------------------------------------------------------


def _system(campaign: Campaign, wanted: str) -> CampaignSystem:
    return one_match(
        "system",
        wanted,
        {
            str(system.solar_system_id): (system.name, system)
            for system in campaign.systems.filter(retired_at__isnull=True)
        },
    )


def _reading_words(ours: float, theirs: float) -> str:
    return f"ours {amount(ours)}%, theirs {amount(theirs)}%"


def _plan_report(user, args: dict) -> Plan:
    campaign = _campaign(args)
    system = _system(campaign, args["system"])
    reading = _reading_words(args["ours"], args["theirs"])

    def words(answer: dict) -> str:
        if not answer["accepted"]:
            return (
                f"held back: {reading}. It is far from what other pilots "
                "report"
            )
        return f"reported: {reading}"

    save, now, after = adding(
        lambda: site_calls.call(
            user,
            report_advantage,
            slug=campaign.slug,
            system_id=system.id,
            payload=AdvantageRequest(
                our_pct=args["ours"], enemy_pct=args["theirs"]
            ),
        ),
        words,
        "not reported",
    )
    state = getattr(system, "advantage_state", None)
    known = state is not None and state.basis != "unknown"
    return Plan(
        target=f"The advantage in {system.name}, for {campaign.name}",
        before=now(),
        after=after,
        save=save,
        now=now,
        about={
            "shown_now": (
                _reading_words(
                    round(state.our_pct, 1), round(state.enemy_pct, 1)
                )
                if known
                else "nobody reported it yet"
            )
        },
    )


REPORT = {
    "advantage": Action(
        ("Where did the pilot read these numbers, and when?",), RIGHT_AWAY
    )
}


# Gangs --------------------------------------------------------------------


def _plan_gang(user, args: dict) -> Plan:
    campaign = _campaign(args)
    ships, note = one_line(args["ships"]), one_line(args.get("note", ""))
    need({"ships": ships}, "ships", "start")
    system = _system(campaign, args["system"]) if args.get("system") else None
    words = said(
        {
            "gang": ships,
            "system": system.name if system else "",
            "note": note,
        }
    )
    save, now, after = adding(
        lambda: site_calls.call(
            user,
            form_gang,
            slug=campaign.slug,
            payload=GangRequest(
                ships=ships,
                note=note,
                solar_system_id=system.solar_system_id if system else None,
            ),
        ),
        lambda answer: words,
        "not started",
    )
    return Plan(
        target=f"A gang in {campaign.name}",
        before=now(),
        after=after,
        save=save,
        now=now,
        about={
            "effect": "The campaign's page tells everyone in it that this "
            "pilot is forming a gang now."
        },
        text=f"{ships}\n{note}",
    )


GANG = {
    "start": Action(
        (
            "Is the pilot in space and ready to lead it now?",
            "Did the pilot say which ships?",
        ),
        approver=THE_PILOT,
    )
}


CAMPAIGN_TOOLS = (
    ChangeTool(
        "report_campaign_system",
        AgentArea.CAMPAIGNS,
        "Reports what a pilot of the campaign reads in space: each side's "
        "advantage in a system. A report far from the other pilots' is held "
        "back.",
        {
            "slug": SLUG,
            "report": choice_of("What is reported.", REPORT),
            "system": text("The system, by name.", 100),
            "ours": {
                **PERCENT,
                "description": "Our advantage. " + PERCENT["description"],
            },
            "theirs": {
                **PERCENT,
                "description": "The enemy's advantage. "
                + PERCENT["description"],
            },
        },
        ("slug", "report", "system", "ours", "theirs"),
        "report",
        REPORT,
        _plan_report,
        ("slug", "system"),
    ),
    ChangeTool(
        "start_gang",
        AgentArea.CAMPAIGNS,
        "Starts a small gang in a campaign the pilot is in, and tells the "
        "campaign. A voice channel is picked on the site.",
        {
            "slug": SLUG,
            "action": choice_of("What to do.", GANG),
            "ships": text("What to bring, such as “Rifters and logi”.", 120),
            "system": text(
                "Where, if it is one of the campaign's systems.", 100
            ),
            "note": text("One line for the pilots who read it.", 280),
        },
        ("slug", "action", "ships"),
        "action",
        GANG,
        _plan_gang,
        ("slug",),
    ),
)
