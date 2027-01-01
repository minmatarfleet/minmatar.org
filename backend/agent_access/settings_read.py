"""`find_settings` and `get_settings` (#3850, step 6): what the settings
screens say now, for whoever manages one.

Both show only screens the pilot can open on the site (each section calls
the screen's own endpoint, which checks) and only areas that are switched
on for assistants. Payout codes stay on the site.
"""

from __future__ import annotations

from buyback.endpoints.manage.get_manage_settings import (
    get_manage_settings as get_buyback,
)
from campaigns.models import Campaign
from creators.moderation import list_accounts, list_items
from esi_health.router import get_corporations as get_esi_corporations
from esi_health.router import get_pilots as get_esi_pilots
from freight.endpoints.manage.get_manage_pricing import get_manage_pricing
from freight.endpoints.manage.get_manage_routes import get_manage_routes
from freight.endpoints.manage.get_manage_settings import (
    get_manage_settings as get_freight_settings,
)
from help_tickets.settings_router import get_settings as get_help_topics
from industry.endpoints.loyalty.get_settings import get_settings as get_lp
from industry.endpoints.manage.get_pricing import get_pricing
from learning import manage as learning
from learning.endpoints.mentors.get_admin import get_admin as get_mentors
from learning.endpoints.mentors.get_class_edit import get_class_edit
from learning.endpoints.mentors.get_class_options import get_class_options
from manage_hub.assistant_actions import ACTIONS, needs_approval
from manage_hub.router import get_settings as search_settings
from manage_hub.screens import reachable_screens
from market.endpoints.hubs.list_hubs import list_hubs
from posts.router import get_tag_counts
from srp.endpoints.programs.get_programs import get_srp_programs
from surveys.endpoints.manage import list_campaigns as list_surveys
from taskboard.endpoints.get_digest import get_digest
from taskboard.endpoints.get_rules import get_rules

from . import read_tools, site_calls
from .arguments import text, whole_id
from .models import AgentArea
from .read_tools import ReadTool, Section
from .site_calls import SURVEYS, SiteRefused

AREAS = "areas"

# The area whose switch covers each settings screen.
SCREEN_AREAS = {
    "affiliation_types": AgentArea.CORPORATIONS,
    "tribes": AgentArea.TRIBES,
    "campaigns": AgentArea.CAMPAIGNS,
    "payout_codes": AgentArea.CAMPAIGNS,
    "npsi_feeds": AgentArea.FLEETS,
    "structure_timers": AgentArea.STRUCTURES,
    "doctrines": AgentArea.SHIPS,
    "srp_amounts": AgentArea.SRP,
    "freight_routes": AgentArea.FREIGHT,
    "buyback": AgentArea.FREIGHT,
    "lp_desk": AgentArea.MARKET,
    "market_hubs": AgentArea.MARKET,
    "industry_settings": AgentArea.INDUSTRY,
    "guides": AgentArea.LEARNING,
    "certificates": AgentArea.LEARNING,
    "onboarding": AgentArea.LEARNING,
    "skillsets": AgentArea.SHIPS,
    "mentors": AgentArea.LEARNING,
    "help_tickets": AgentArea.CONTENT,
    "post_tags": AgentArea.CONTENT,
    "reddit": AgentArea.CONTENT,
    "creators": AgentArea.CONTENT,
    "media": AgentArea.CONTENT,
    "surveys": AgentArea.CONTENT,
    "task_rules": AgentArea.CONTENT,
    "weekly_dm": AgentArea.CONTENT,
    "esi_health": AgentArea.CONTENT,
    "assistants": AgentArea.CONTENT,
    "discord_servers": AgentArea.CONTENT,
}
# Codes that move money are only on the site.
SITE_ONLY = frozenset({"payout_codes"})

# Section -> (the screen it is on, what answers it).
SECTIONS: dict[str, tuple[str, Section]] = {
    "freight_routes": ("freight_routes", Section(get_manage_routes)),
    "freight_prices": ("freight_routes", Section(get_manage_pricing)),
    "freight_limits": ("freight_routes", Section(get_freight_settings)),
    "buyback": ("buyback", Section(get_buyback)),
    "lp": ("lp_desk", Section(get_lp)),
    "market_hubs": ("market_hubs", Section(list_hubs)),
    "industry_prices": (
        "industry_settings",
        Section(get_pricing, names={"search": "q"}),
    ),
    "srp_amounts": ("srp_amounts", Section(get_srp_programs)),
    "guides": ("guides", Section(learning.list_guides)),
    "certificates": ("certificates", Section(learning.list_certificates)),
    "onboarding": ("onboarding", Section(learning.list_onboarding)),
    "skillsets": ("skillsets", Section(learning.list_skillsets)),
    # What pilots and mentors said about each other stays on the site.
    "mentors": ("mentors", Section(get_mentors, without=("reports",))),
    "class": ("mentors", Section(get_class_edit)),
    "class_options": ("mentors", Section(get_class_options)),
    "help_topics": ("help_tickets", Section(get_help_topics)),
    "post_tags": ("post_tags", Section(get_tag_counts)),
    "creators": ("creators", Section(list_accounts)),
    "creator_items": (
        "creators",
        Section(list_items, names={"search": "q"}, written=("title",)),
    ),
    "surveys": ("surveys", Section(list_surveys, rows=SURVEYS)),
    "automatic_tasks": ("task_rules", Section(get_rules)),
    "weekly_message": ("weekly_dm", Section(get_digest)),
    "esi_corporations": ("esi_health", Section(get_esi_corporations)),
    "esi_pilots": ("esi_health", Section(get_esi_pilots)),
}

GET_SETTINGS = ReadTool(
    "get_settings",
    AgentArea.CONTENT,
    "Settings as they are now, for whoever manages them on the site. "
    "Section areas (default) lists the screens this pilot manages, their "
    "sections, and which changes wait for approval. class needs class_id, "
    "creator_items needs account_id.",
    {
        # Answered by _areas(), not by an endpoint.
        AREAS: Section(search_settings),
        **{name: section for name, (_, section) in SECTIONS.items()},
    },
    {
        "class_id": whole_id("The class, from the mentors section."),
        "account_id": whole_id("The creator, from the creators section."),
        "search": text("For industry_prices and creator_items: a name.", 100),
    },
)
FIND_SETTINGS = ReadTool(
    "find_settings",
    AgentArea.CONTENT,
    "Finds a setting by name on the screens this pilot manages, with its "
    "value now.",
    {"settings": Section(search_settings, names={"search": "q"})},
    {"search": text("Part of the setting's name, or whose it is.", 80)},
    ("search",),
)


def screens_shown(user, areas_on: frozenset[str]) -> list:
    """The screens this pilot opens on the site, in areas that are on."""
    return [
        screen
        for screen in reachable_screens(user)
        if screen.key not in SITE_ONLY and SCREEN_AREAS[screen.key] in areas_on
    ]


def _areas(screens) -> dict:
    return {
        "section": AREAS,
        "data": [
            {
                "screen": screen.key,
                "area": SCREEN_AREAS[screen.key],
                "sections": [
                    name
                    for name, (key, _) in SECTIONS.items()
                    if key == screen.key
                ],
                "changes": [
                    {
                        "what": action.label,
                        "needs_approval": needs_approval(action.key),
                        "fields": action.fields,
                    }
                    for action in ACTIONS.values()
                    if action.screen == screen.key
                ],
            }
            for screen in screens
        ],
        "limits": "get_rules says how each change is checked.",
    }


def get_settings(principal, args: dict):
    """(output, error)"""
    screens = screens_shown(principal.user, principal.areas_on)
    name = args.get("section", AREAS)
    if name == AREAS:
        return _areas(screens), ""
    if SECTIONS[name][0] not in {screen.key for screen in screens}:
        return None, site_calls.NOT_FOUND
    return read_tools.run(GET_SETTINGS, principal.user, args)


def find_settings(principal, args: dict):
    """(output, error)"""
    shown = {
        screen.key
        for screen in screens_shown(principal.user, principal.areas_on)
    }
    try:
        rows = site_calls.call(
            principal.user, search_settings, q=args["search"]
        )
    except SiteRefused as e:
        return None, str(e)
    hidden = [
        name.casefold()
        for name in Campaign.objects.filter(undisclosed=True).values_list(
            "name", flat=True
        )
    ]
    # An undisclosed campaign is left out, not renamed: a row without a name
    # would tell whoever guessed it that it exists.
    rows = [
        row
        for row in rows
        if row["screen"] in shown
        and not any(
            name in f"{row['label']} {row['value']}".casefold()
            for name in hidden
        )
    ]
    rows = site_calls.only_containing(
        site_calls.clean(rows), args.get("contains", ""), args.get("skip", 0)
    )
    return {"data": rows}, ""
