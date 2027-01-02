"""The pilot MCP's reading tools for every area of the site (#3850, step 1).

Each tool is one area's pages, and `section` picks the page. A section is
one of the website's own endpoint functions (`site_calls.call`), so an
assistant sees what the pilot sees there, less what `site_calls.clean`
takes out. Nothing here writes.

A tool belongs to an area with its own switch (`AgentPilotArea`), off at
launch. `pilot.authorize` checks it with the tool's gate.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Callable, get_args

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from pydantic import ValidationError

from alliance.endpoints.trial.get_my_trial import get_my_trial
from applications.endpoints.get_my_application import get_my_application
from applications.requirements_router import (
    get_corporation_requirements,
    get_my_corporation_requirements,
)
from battlereports.endpoints.get_report import get_battle_report
from battlereports.endpoints.get_reports import get_battle_reports
from buyback.endpoints.get_contracts import get_contracts as buyback_contracts
from buyback.endpoints.get_settings import get_settings as buyback_settings
from buyback.endpoints.get_stock import get_stock as buyback_stock
from buyback.endpoints.post_appraise import post_appraise
from buyback.endpoints.schemas import MAX_PASTE_CHARS, BuybackAppraiseRequest
from campaigns.endpoints import public as campaigns
from campaigns.endpoints.get_content import get_content as get_campaign_posts
from campaigns.endpoints.get_roles import get_roles as get_campaign_roles
from campaigns.endpoints.get_settings import (
    get_settings as get_campaign_settings,
)
from capabilities.endpoints.get_overview import get_overview
from capabilities.endpoints.get_plan import get_plan
from capabilities.endpoints.get_ships import get_ships
from eveonline.endpoints.characters.get_assets_for_character import (
    get_assets_for_character_by_id,
)
from eveonline.endpoints.characters.get_character_tokens import (
    get_character_tokens,
)
from eveonline.endpoints.characters.get_characters import get_characters
from eveonline.endpoints.characters.get_skillsets_for_character import (
    get_skillsets_for_character_by_id,
)
from eveonline.endpoints.characters.tags.get_character_tags import (
    get_character_tags,
)
from eveonline.endpoints.corporations.get_corporation_discord import (
    get_corporation_discord,
)
from eveonline.endpoints.corporations.get_corporation_discord_invites import (
    get_corporation_discord_invites,
)
from eveonline.endpoints.corporations.get_corporation_info import (
    get_corporation_info,
)
from eveonline.endpoints.corporations.get_corporations import get_corporations
from fittings.endpoints.doctrines.get_doctrine_board import get_doctrine_board
from fittings.endpoints.doctrines.get_doctrine_readiness import (
    get_doctrine_readiness,
)
from fleets.endpoints.catalog.get_v3_fleets import get_v3_fleets
from fleets.endpoints.fleet.get_fleet import get_fleet
from fleets.endpoints.fleet.get_fleet_aar import get_fleet_aar
from fleets.endpoints.fleet.get_fleet_aar_draft import get_fleet_aar_draft
from fleets.endpoints.fleet.get_fleet_composition import get_fleet_composition
from fleets.endpoints.fleet.get_fleet_fights import get_fleet_fights
from fleets.endpoints.fleet.get_fleet_kills import get_fleet_kills
from fleets.endpoints.fleet.get_fleet_participants import (
    get_fleet_participants,
)
from fleets.endpoints.fleet.get_fleet_refits import get_fleet_refits
from fleets.endpoints.fleet.get_fleet_role_volunteers import (
    get_fleet_role_volunteers,
)
from fleets.endpoints.fleet.get_fleet_scouting import get_fleet_scouting
from fleets.endpoints.fleet.get_fleet_ship_volunteers import (
    get_fleet_ship_volunteers,
)
from fleets.endpoints.private.targets import get_fleet_targets
from freight.endpoints.get_contracts import get_contracts as freight_contracts
from freight.endpoints.get_freight_destinations import (
    get_freight_destinations,
)
from freight.endpoints.get_freight_quote import get_freight_quote
from freight.endpoints.get_freight_quote_options import (
    get_freight_quote_options,
)
from freight.endpoints.get_freight_standard_routes import (
    get_freight_standard_routes,
)
from freight.endpoints.get_freight_systems import get_freight_systems
from industry.endpoints.breakdown.get_order_breakdown import (
    get_order_breakdown,
)
from industry.endpoints.loyalty.get_buy_options import get_buy_options
from industry.endpoints.loyalty.get_currencies import get_currencies
from industry.endpoints.loyalty.get_my_lp import get_my_lp
from industry.endpoints.loyalty.get_my_orders import get_my_orders
from industry.endpoints.loyalty.get_my_purchases import get_my_purchases
from industry.endpoints.loyalty.get_offers import get_offers
from industry.endpoints.orders.get_order import get_order
from industry.endpoints.orders.get_order_supply import get_order_supply
from industry.endpoints.orders.get_orders import get_orders
from industry.endpoints.orders.get_orders_profit_summary import (
    get_orders_profit_summary,
)
from industry.endpoints.planner.get_saved_plan import get_saved_plan
from industry.endpoints.planner.get_saved_plans import get_saved_plans
from industry.endpoints.planner.get_stock import get_stock
from industry.endpoints.products.get_product import get_product
from industry.endpoints.products.get_product_breakdown import (
    get_product_breakdown,
)
from industry.endpoints.products.get_product_insights import (
    get_product_insights,
)
from industry.endpoints.products.get_products import get_products
from industry.models import IndustryLoyaltyPoint
from intel import router as intel
from intel.endpoints.affiliations.get_bloc import get_bloc
from intel.endpoints.affiliations.get_blocs import get_blocs
from intel.endpoints.affiliations.get_entity import get_entity
from intel.endpoints.affiliations.get_review import get_affiliation_review
from intel.endpoints.capitals.get_targets import get_targets
from intel.endpoints.standings.get_agreements import (
    get_standing_agreements,
)
from intel.endpoints.standings.get_group import get_standing_group
from intel.endpoints.standings.get_search import get_standing_search
from intel.endpoints.standings.get_standings import get_standings
from learning.endpoints.get_certificate import get_certificate
from learning.endpoints.get_certificates import get_certificates
from learning.endpoints.get_me import get_me as learning_progress
from learning.endpoints.mentors.get_class import get_class
from learning.endpoints.mentors.get_home import get_home
from learning.endpoints.mentors.get_me import get_me as my_mentoring
from learning.endpoints.mentors.get_mentoring import get_mentoring
from learning.endpoints.mentors.get_request_slots import get_request_slots
from learning.endpoints.mentors.get_settings import (
    get_settings as get_mentor_settings,
)
from manage_hub.router import get_search
from manage_hub.search import PUBLIC_KINDS
from market.endpoints.fitting_buy_orders.get_order import (
    get_fitting_buy_order,
)
from market.endpoints.fitting_buy_orders.get_orders import (
    get_fitting_buy_orders,
)
from market.endpoints.get_market_health import get_market_health_endpoint
from market.endpoints.get_sell_orders import get_sell_orders
from market.endpoints.hubs.get_hub_expectations import get_hub_expectations
from market.endpoints.hubs.list_hubs import list_hubs
from market.endpoints.seeding.get_fits import get_seeding_fits
from market.endpoints.seeding.get_items import get_seeding_items
from market.helpers.seeding.markets import MarketKey
from srp.endpoints.losses.get_losses import get_srp_losses
from srp.endpoints.programs.get_programs import get_srp_programs
from srp.endpoints.requests.get_request import get_srp_request
from srp.endpoints.requests.get_requests_list import list_srp_requests
from srp.endpoints.resolve.post_resolve_killmail import (
    resolve_killmail_for_srp,
)
from srp.endpoints.resolve.schemas import ResolveKillmailRequest
from structures import location_router as places
from structures import router as structures
from structures.endpoints.get_stagings import get_stagings
from surveys.endpoints import manage as surveys
from notifications import router as notifications
from taskboard.endpoints.get_my_tasks import get_my_tasks
from taskboard.endpoints.get_preferences import (
    get_preferences as get_task_preferences,
)
from taskboard.endpoints.get_project import get_project
from taskboard.endpoints.get_projects import get_projects
from taskboard.endpoints.get_task import get_task
from taskboard.endpoints.get_team import get_team
from taskboard.endpoints.get_teams import get_teams
from tribes.endpoints.events.get_group_events import get_group_events
from tribes.endpoints.groups.get_tribe_group import get_tribe_group
from tribes.endpoints.groups.get_tribe_group_about import (
    get_tribe_group_about,
)
from tribes.endpoints.groups.get_tribe_groups import get_tribe_groups
from tribes.endpoints.memberships.get_membership_queue import (
    get_membership_queue,
)
from tribes.endpoints.memberships.get_membership_review import (
    get_membership_review,
)
from tribes.endpoints.requirements.get_group_requirements import (
    get_group_requirements,
)
from tribes.endpoints.tribes.get_tribe import get_tribe
from tribes.endpoints.tribes.get_tribe_about import get_tribe_about
from tribes.endpoints.tribes.get_tribes import get_tribes
from universe import router as universe
from users import router as users
from voice.endpoints.get_fleet_voice import get_fleet_voice

from . import site_calls
from .models import AgentArea
from .site_calls import SURVEYS, SiteRefused

MAX_ID = 2**53


def simple_settings(data: dict) -> dict:
    """The app's switches, numbers and words. A list or object is the app's
    own: fleet reminders, for one, name private fleets."""
    return {
        "values": {
            key: value
            for key, value in data["values"].items()
            if isinstance(value, (bool, int, float, str))
        }
    }


# A fleet that is late to start still counts as upcoming, as on the site's
# board of active fleets.
LATE_FLEET = timedelta(hours=1)


def still_upcoming(rows: list) -> list:
    """Planned fleets, without the old ones that nobody ever started."""
    since = timezone.now() - LATE_FLEET
    return [row for row in rows if parse_datetime(row["start_time"]) >= since]


def one_market(rows: list) -> dict:
    """The hub asked for, so that `contains` and `skip` reach its items."""
    if not rows:
        raise SiteRefused("No market there, or not one you may see.")
    return rows[0]


def most_ordered(data: dict) -> dict:
    """What puts an item in demand, three of each: every kind of ore repeats
    the same long list, and all of them don't fit in one answer."""
    return {
        **data,
        "accepted_items": [
            {**item, "demand_products": item["demand_products"][:3]}
            for item in data["accepted_items"]
        ],
    }


def lp_store(loyalty_point_id: int) -> int:
    """The LP store of a currency: the store's offers go by corporation."""
    corporation_id = (
        IndustryLoyaltyPoint.objects.filter(
            pk=loyalty_point_id, is_active=True
        )
        .values_list("corporation_id", flat=True)
        .first()
    )
    if corporation_id is None:
        raise SiteRefused("No such LP currency. Take the id from prices.")
    return corporation_id


def _discord_connection(data: dict) -> dict:
    """Whether the Discord is connected. Its links, roles and member rules
    stay on the site."""
    bot = data["bot"]
    return {
        "connected": bot["connected"],
        "status": bot["status"],
        "server_name": bot["guild_name"],
        "page_shows": data["page_source"],
        "checked_at": bot["checked_at"],
    }


def _stock(data: dict, tracked: bool) -> dict:
    """A hub's fits by list, under the names change_market_tracking takes.
    A tracked contract says how many to keep (`quantity`)."""
    amount = ("quantity",) if tracked else ()
    return {
        name: [
            {key: row[key] for key in ("fitting_id", "fitting_name", *more)}
            for row in data[rows]
            if row["tracked"] is tracked
        ]
        for name, rows, more in (
            ("contracts", "contracts", ("current", *amount)),
            ("market", "fittings", ()),
        )
    }


def tracked_stock(data: dict) -> dict:
    return {**_stock(data, True), "items": data["items"]}


def stock_not_tracked(data: dict) -> dict:
    return _stock(data, False)


@dataclass(frozen=True)
class Section:
    """One page of a tool: the endpoint function that answers it."""

    function: Callable
    # Values the endpoint always gets.
    fixed: dict = field(default_factory=dict)
    # The endpoint's name for one of the tool's arguments.
    names: dict = field(default_factory=dict)
    # Turns one of the tool's arguments into what the endpoint takes.
    convert: dict = field(default_factory=dict)
    # The request body, for a check the site sends with POST.
    body: Callable | None = None
    # Arguments this section can't do without, beyond the endpoint's own.
    needs: tuple = ()
    # Arguments the endpoint takes as text (its comma-separated lists).
    text: tuple = ()
    # Fields left out: counts that include private fleets.
    without: tuple = ()
    # Fields people fill in, beyond `site_calls.WRITTEN_FIELDS`.
    written: tuple = ()
    # What the rows are, when their field names don't say ("fleets").
    rows: str = ""
    # Trims the answer first: data the site keeps without a schema, or rows
    # that would mislead or hide the ones asked for.
    trim: Callable | None = None


@dataclass(frozen=True)
class ReadTool:
    name: str
    area: str
    description: str
    sections: dict[str, Section]
    properties: dict = field(default_factory=dict)
    required: tuple = ()


def _id(description: str) -> dict:
    return {
        "type": "integer",
        "minimum": 1,
        "maximum": MAX_ID,
        "description": description,
    }


def _text(description: str, limit: int = 100) -> dict:
    return {"type": "string", "maxLength": limit, "description": description}


def _choice(description: str, *values: str) -> dict:
    return {
        "type": "string",
        "enum": list(values),
        "description": description,
    }


def _flag(description: str) -> dict:
    return {"type": "boolean", "description": description}


# A tribe's fleet numbers, which count private fleets too.
ABOUT_FLEETS = (
    "fleets_year",
    "median_turnout",
    "hours",
    "fleet_count",
    "highlights",
    "top_pilots",
)
# What editors type about another group.
ABOUT_GROUPS = (
    "agreed_with",
    "discord_name",
    "place",
    "role",
    "talking_about",
)
CHARACTER = _id("One of your own characters, from the characters section.")
LOCATION = _id("A station or structure, from the hubs section.")

# A pasted fit has the name its owner gave it.
FIT_NAMES = ("fitting_name", "eft", "original_eft")

READ_TOOLS = (
    # Fleets -------------------------------------------------------------
    ReadTool(
        "list_fleets",
        AgentArea.FLEETS,
        "Fleets the pilot may see: upcoming (default), active, or the last "
        "30 days. Private fleets are never listed.",
        {
            when: Section(
                get_v3_fleets,
                {"fleet_filter": when},
                rows="fleets",
                trim=trim,
            )
            for when, trim in (
                ("upcoming", still_upcoming),
                ("active", None),
                ("recent", None),
            )
        },
    ),
    ReadTool(
        "get_fleet",
        AgentArea.FLEETS,
        "One fleet. Sections: summary (default), ships (the fits wanted), "
        "refits, wanted (how many of each ship), sign_ups (ships pilots "
        "bring), roles (cyno, logi and other volunteers), pilots (who flew "
        "what), kills, fights (when each fight was, for pilots), voice (its "
        "co-FCs, for its FC), report (the after action report), report_draft "
        "(what its FC has written so far).",
        {
            "summary": Section(get_fleet, rows="fleet"),
            "ships": Section(get_fleet_composition),
            "refits": Section(get_fleet_refits),
            "wanted": Section(get_fleet_targets, written=("name",)),
            "sign_ups": Section(get_fleet_ship_volunteers),
            "roles": Section(get_fleet_role_volunteers),
            "pilots": Section(get_fleet_participants),
            "kills": Section(get_fleet_kills),
            "fights": Section(get_fleet_fights),
            "voice": Section(get_fleet_voice),
            "report": Section(get_fleet_aar),
            "report_draft": Section(get_fleet_aar_draft),
        },
        {"fleet_id": _id("The fleet, from list_fleets.")},
        ("fleet_id",),
    ),
    ReadTool(
        "list_battle_reports",
        AgentArea.FLEETS,
        "Battle reports. Sections: list (default, newest first) and report "
        "(one in full, by slug).",
        {
            "list": Section(get_battle_reports, names={"search": "q"}),
            "report": Section(get_battle_report),
        },
        {
            "search": _text("Only reports with this text."),
            "mine": _flag("Only the pilot's own reports."),
            "offset": {
                "type": "integer",
                "minimum": 0,
                "maximum": 10_000,
                "description": "Start after this many reports.",
            },
            "slug": _text("The report, from the list."),
        },
    ),
    # Ships, doctrines and skills ----------------------------------------
    ReadTool(
        "get_my_characters",
        AgentArea.SHIPS,
        "The pilot's own characters. Sections: characters (default), "
        "sign_ins (EVE access and whether it is broken), tags, skillsets "
        "and assets (ships). All but the first need a character_id.",
        {
            "characters": Section(get_characters),
            "sign_ins": Section(get_character_tokens),
            "tags": Section(get_character_tags),
            "skillsets": Section(get_skillsets_for_character_by_id),
            "assets": Section(get_assets_for_character_by_id),
        },
        {"character_id": CHARACTER},
    ),
    ReadTool(
        "check_readiness",
        AgentArea.SHIPS,
        "Which doctrine ships the pilot can fly and what is missing. "
        "Sections: overview (default, every character), ships (one "
        "character's ships), plan (the skills one character needs for one "
        "fitting), doctrines (which doctrines they are ready for), doctrine "
        "(one doctrine: the ship and the gap).",
        {
            "overview": Section(get_overview),
            "ships": Section(get_ships),
            "plan": Section(get_plan),
            "doctrines": Section(get_doctrine_board),
            "doctrine": Section(get_doctrine_readiness),
        },
        {
            "character_id": _id("One of your own characters."),
            "fitting_id": _id("The fitting, from the ships section."),
            "doctrine_id": _id("The doctrine, from list_doctrines."),
        },
    ),
    # SRP ----------------------------------------------------------------
    ReadTool(
        "check_srp",
        AgentArea.SRP,
        "What a loss would pay under ship reimbursement (SRP) and whether "
        "it qualifies. Files nothing.",
        {
            "check": Section(
                resolve_killmail_for_srp,
                body=lambda args: ResolveKillmailRequest(
                    external_killmail_link=args["killmail_link"],
                    fleet_id=args.get("fleet_id"),
                ),
            )
        },
        {
            "killmail_link": _text(
                "The external killmail link, copied from the game.", 500
            ),
            "fleet_id": _id("Also check the loss against this fleet."),
        },
        ("killmail_link",),
    ),
    ReadTool(
        "list_srp_requests",
        AgentArea.SRP,
        "Ship reimbursement. Sections: requests (default: the pilot's own, "
        "or everyone's for those who pay them), request (one in full), "
        "losses (recent losses the pilot could claim), amounts (what each "
        "ship pays).",
        {
            "requests": Section(list_srp_requests, without=("total",)),
            "request": Section(get_srp_request),
            "losses": Section(get_srp_losses),
            "amounts": Section(get_srp_programs),
        },
        {
            "status": _choice(
                "Only requests in this state.",
                "pending",
                "approved",
                "rejected",
                "withdrawn",
            ),
            "fleet_id": _id("Only requests from this fleet."),
            "request_id": _id("The request, from the requests section."),
            "offset": {
                "type": "integer",
                "minimum": 0,
                "maximum": 100_000,
                "description": "Start after this many requests.",
            },
        },
    ),
    # Tribes -------------------------------------------------------------
    ReadTool(
        "get_tribe",
        AgentArea.TRIBES,
        "Tribes and their groups. Sections: tribes (default), tribe, about "
        "(a tribe in numbers), groups (a tribe's groups), group, "
        "group_about (a group in numbers), requirements (skills and ships "
        "to join a group), events (a group's events).",
        {
            "tribes": Section(get_tribes),
            "tribe": Section(get_tribe),
            "about": Section(get_tribe_about, without=ABOUT_FLEETS),
            "groups": Section(get_tribe_groups),
            "group": Section(get_tribe_group),
            "group_about": Section(
                get_tribe_group_about, without=ABOUT_FLEETS
            ),
            "requirements": Section(get_group_requirements),
            "events": Section(get_group_events),
        },
        {
            "tribe_id": _id("The tribe, from the tribes section."),
            "group_id": _id("The group, from the groups section."),
        },
    ),
    ReadTool(
        "list_group_applicants",
        AgentArea.TRIBES,
        "For a group's chiefs. Sections: requests (default, who applied), "
        "members, inactive (former members), review (one applicant or "
        "member: how each character meets the requirements).",
        {
            "requests": Section(get_membership_queue, {"view": "requests"}),
            "members": Section(get_membership_queue, {"view": "members"}),
            "inactive": Section(get_membership_queue, {"view": "inactive"}),
            "review": Section(
                get_membership_review,
                without=(
                    "weekly_fleets",
                    "doctrine_fleets",
                    "helpful_fleets",
                    "fleets",
                    "fleets_tier",
                    "last_fleet_at",
                    "last_fleet_ship",
                ),
            ),
        },
        {
            "tribe_id": _id("The group's tribe."),
            "group_id": _id("A group the pilot leads."),
            "membership_id": _id("The applicant, from the requests section."),
        },
        ("tribe_id", "group_id"),
    ),
    # Corporations -------------------------------------------------------
    ReadTool(
        "get_corporation",
        AgentArea.CORPORATIONS,
        "Corporations. Sections: list (default, FL33T's), associates "
        "(BUILD's), corporation (its page), requirements, my_match (the pilot's characters against "
        "those requirements), my_application (where the pilot's application "
        "stands).",
        {
            "list": Section(
                get_corporations, {"corporation_type": "alliance"}
            ),
            "associates": Section(
                get_corporations, {"corporation_type": "associate"}
            ),
            "corporation": Section(get_corporation_info),
            "requirements": Section(get_corporation_requirements),
            "my_match": Section(get_my_corporation_requirements),
            "my_application": Section(get_my_application),
        },
        {"corporation_id": _id("The corporation, from the list.")},
    ),
    ReadTool(
        "get_corporation_discord",
        AgentArea.CORPORATIONS,
        "For its CEO and directors: the corporation's Discord server. "
        "Sections: connection (default), missing (members who aren't on it, "
        "and the invites they got).",
        {
            "connection": Section(
                get_corporation_discord, trim=_discord_connection
            ),
            "missing": Section(get_corporation_discord_invites),
        },
        {"corporation_id": _id("The corporation, from get_corporation.")},
        ("corporation_id",),
    ),
    # Freight and buyback ------------------------------------------------
    ReadTool(
        "quote_freight",
        AgentArea.FREIGHT,
        "Freight. Sections: quote (default: needs both locations and m3), "
        "routes (standard routes and rates), systems (served systems), "
        "stations (where to pick up or deliver in a system, for the "
        "location ids), options (fees and corporations), contracts (the "
        "pilot's open contracts, or all for freighters).",
        {
            "quote": Section(get_freight_quote, needs=("m3",)),
            "routes": Section(get_freight_standard_routes),
            "systems": Section(get_freight_systems),
            "stations": Section(get_freight_destinations),
            "options": Section(get_freight_quote_options),
            "contracts": Section(freight_contracts),
        },
        {
            "origin_location_id": _id("Pick-up, from the stations section."),
            "destination_location_id": _id(
                "Drop-off, from the stations section."
            ),
            "m3": {
                "type": "integer",
                "minimum": 1,
                "maximum": 10_000_000,
                "description": "Volume to haul.",
            },
            "collateral": {
                "type": "integer",
                "minimum": 0,
                "maximum": 10**13,
                "description": "Collateral in ISK. 0 by default.",
            },
            "express": _flag("Price it as an express haul."),
            "corporation_id": _id(
                "Price it as this corporation, from the options section."
            ),
            "system_id": _id("The system, for the stations section."),
        },
    ),
    ReadTool(
        "appraise_buyback",
        AgentArea.FREIGHT,
        "The alliance buyback. Sections: appraise (default: what it pays "
        "for a pasted item list), settings (what it takes, where and at "
        "what rates), stock (what it has to sell), contracts (open buyback "
        "contracts).",
        {
            "appraise": Section(
                post_appraise,
                body=lambda args: BuybackAppraiseRequest(paste=args["paste"]),
                needs=("paste",),
            ),
            "settings": Section(buyback_settings, trim=most_ordered),
            "stock": Section(buyback_stock),
            "contracts": Section(buyback_contracts),
        },
        {
            "paste": _text(
                "Items copied from the game, one per line with amounts.",
                MAX_PASTE_CHARS,
            )
        },
    ),
    # Industry -----------------------------------------------------------
    ReadTool(
        "list_industry_orders",
        AgentArea.INDUSTRY,
        "The alliance's industry orders: what is wanted, by when, where, "
        "and who is on it.",
        {"orders": Section(get_orders)},
    ),
    ReadTool(
        "get_industry_order",
        AgentArea.INDUSTRY,
        "One industry order. Sections: order (default: items, jobs taken "
        "and what is left), materials (the full breakdown), supply "
        "(minerals and planetary goods, and what buyback has), profit.",
        {
            "order": Section(get_order),
            "materials": Section(get_order_breakdown),
            "supply": Section(get_order_supply),
            "profit": Section(
                get_orders_profit_summary,
                {"open_only": False},
                names={"order_id": "order_ids"},
                text=("order_id",),
            ),
        },
        {"order_id": _id("The order, from list_industry_orders.")},
        ("order_id",),
    ),
    ReadTool(
        "get_product",
        AgentArea.INDUSTRY,
        "What the alliance builds. Sections: list (default), product, "
        "materials (the breakdown for a quantity), insights (the ISK it "
        "moves a month and how, who builds it, what is for sale and what "
        "open orders still need), my_plans and my_plan (the pilot's build "
        "plans and their steps), my_stock (the stock they pasted).",
        {
            "list": Section(get_products),
            "product": Section(get_product),
            "materials": Section(get_product_breakdown),
            "insights": Section(get_product_insights),
            "my_plans": Section(get_saved_plans),
            "my_plan": Section(get_saved_plan),
            "my_stock": Section(get_stock),
        },
        {
            "product_id": _id("The product, from the list."),
            "quantity": {
                "type": "integer",
                "minimum": 1,
                "maximum": 100_000,
                "description": "Units, for the materials section.",
            },
            "plan_id": _id("A build plan, from my_plans."),
            "stage": {
                "type": "integer",
                "minimum": 0,
                "maximum": 100,
                "description": "For my_plan: another of its steps, the "
                "first is 0.",
            },
        },
    ),
    # Market and LP ------------------------------------------------------
    ReadTool(
        "get_market",
        AgentArea.MARKET,
        "The alliance's markets. Sections: hubs (default, for the Market "
        "group), tracked (what a hub keeps in stock) and not_tracked (the "
        "fits it could), both for the Market group too, for_sale (stock "
        "and prices at a hub), health (how well a hub is stocked), to_bring "
        "(items worth bringing), fits_to_bring (fitted ships worth "
        "bringing), fitting_orders (fitting buy orders), fitting_order (one, "
        "with its shopping list).",
        {
            "hubs": Section(list_hubs),
            "tracked": Section(get_hub_expectations, trim=tracked_stock),
            "not_tracked": Section(
                get_hub_expectations, trim=stock_not_tracked
            ),
            "for_sale": Section(
                get_sell_orders, needs=("location_id",), trim=one_market
            ),
            "health": Section(get_market_health_endpoint),
            "to_bring": Section(get_seeding_items),
            "fits_to_bring": Section(get_seeding_fits),
            "fitting_orders": Section(get_fitting_buy_orders),
            "fitting_order": Section(
                get_fitting_buy_order,
                without=("fits_eft", "stock_paste"),
                written=FIT_NAMES,
            ),
        },
        {
            "location_id": LOCATION,
            "market": _choice(
                "Which market to bring to: staging (default) or deployment.",
                *get_args(MarketKey),
            ),
            "mine": _flag("Only the pilot's own fitting orders."),
            "order_id": _id("A fitting order, from fitting_orders."),
        },
    ),
    ReadTool(
        "get_lp",
        AgentArea.MARKET,
        "Loyalty points (LP). Sections: prices (default: currencies and "
        "what we pay), offers (LP store offers and what they earn), ships "
        "(what LP buys), my_lp (the pilot's LP), my_orders, my_purchases.",
        {
            "prices": Section(get_currencies),
            "offers": Section(
                get_offers,
                names={"loyalty_point_id": "currency"},
                convert={"loyalty_point_id": lp_store},
                needs=("loyalty_point_id",),
            ),
            "ships": Section(get_buy_options),
            "my_lp": Section(get_my_lp),
            "my_orders": Section(get_my_orders),
            "my_purchases": Section(get_my_purchases),
        },
        {"loyalty_point_id": _id("The LP currency, from the prices.")},
    ),
    # Structures and intel -----------------------------------------------
    ReadTool(
        "list_structures",
        AgentArea.STRUCTURES,
        "Structures. Sections: places (default: where the alliance docks "
        "and what each place is good for), place (one, with rigs and "
        "taxes), stagings (home and deployments), known (structures in "
        "space, ours and others'), our_fuel (our structures and when fuel "
        "runs out), moons, suggestions (structures and fees that wait for a "
        "Freighters chief, for those chiefs).",
        {
            "places": Section(places.list_locations),
            "place": Section(places.get_location),
            "stagings": Section(get_stagings),
            "known": Section(universe.list_structures),
            "our_fuel": Section(structures.get_structures),
            "moons": Section(universe.list_moons, names={"search": "q"}),
            "suggestions": Section(
                places.get_manage, without=("attention", "locations")
            ),
        },
        {
            "location_id": _id("The place, from the places section."),
            "search": _text("Only moons in a system with this name."),
            "page": {
                "type": "integer",
                "minimum": 1,
                "maximum": 1000,
                "description": "Page of moons, 50 on each.",
            },
        },
    ),
    ReadTool(
        "list_timers",
        AgentArea.STRUCTURES,
        "Structure timers. Sections: active (default) and all.",
        {
            "active": Section(
                structures.get_structure_timers, {"active": True}
            ),
            "all": Section(structures.get_structure_timers, {"active": False}),
        },
    ),
    ReadTool(
        "get_intel",
        AgentArea.STRUCTURES,
        "Intel. Sections: recent (default: reports and pings of the last "
        "hours), report (one scan or Local list), who (a character, "
        "corporation or alliance: side, bloc and who they fly with), "
        "capitals (alliances whose capitals we track), scouting (what a "
        "fleet's FC asked Recon to watch), and for the intel team blocs, bloc "
        "(one, with its groups) and review (links to decide on).",
        {
            "recent": Section(intel.get_recent),
            "report": Section(intel.get_report),
            "who": Section(get_entity),
            "capitals": Section(get_targets),
            "scouting": Section(get_fleet_scouting),
            "blocs": Section(get_blocs),
            "bloc": Section(get_bloc),
            "review": Section(get_affiliation_review),
        },
        {
            "report_id": _text("The report, from the recent section.", 64),
            "kind": _choice(
                "What eve_id is.", "character", "corporation", "alliance"
            ),
            "eve_id": _id("Their EVE id."),
            "fleet_id": _id("For scouting: the fleet."),
            "bloc_id": _id("For bloc: from the blocs section."),
        },
    ),
    ReadTool(
        "get_affiliations",
        AgentArea.STRUCTURES,
        "Where the alliance stands with other alliances, corporations and "
        "coalitions. A coalition is many alliances with one standing and one "
        "set of agreements. "
        "Sections: groups (default: every group with a standing or "
        "something saved about it, what we promised them and stagings), group (one, with what we know: "
        "structures, stagings, agreements, contacts, notes, who it flies "
        "with, where it fights, and recommendations for who may decide on "
        "them), agreements (every one that holds and the pilot may see, the "
        "one that ends first on top), search (find a group and its id by "
        "name).",
        {
            # Whose sides to start from is for the site: it adds them all.
            "groups": Section(
                get_standings, without=("campaign",), written=ABOUT_GROUPS
            ),
            "group": Section(get_standing_group, written=ABOUT_GROUPS),
            "agreements": Section(get_standing_agreements),
            "search": Section(
                get_standing_search,
                names={"search": "q"},
                needs=("search",),
            ),
        },
        {
            "kind": _choice(
                "What eve_id is.", "alliance", "corporation", "coalition"
            ),
            "eve_id": _id("The group's id, from groups or search."),
            "search": _text("At least 3 letters of the group's name."),
        },
    ),
    # Campaigns ----------------------------------------------------------
    ReadTool(
        "get_campaign",
        AgentArea.CAMPAIGNS,
        "Campaigns. Sections: list (default), campaign (goals and phases), "
        "week (this week's targets), now (what is happening), systems, "
        "fleets, kills, people (the roster), orders (the pilot's orders), "
        "leaderboard, timeline. For its managers: settings (with the ids of "
        "its parts and drafts), posts and roles. Undisclosed campaigns are "
        "never returned.",
        {
            "list": Section(campaigns.list_campaigns),
            "campaign": Section(campaigns.get_campaign),
            "week": Section(campaigns.get_week),
            "now": Section(campaigns.get_right_now),
            "systems": Section(campaigns.get_systems),
            "fleets": Section(campaigns.get_fleets, rows="fleets"),
            "kills": Section(campaigns.get_killmails),
            "people": Section(
                campaigns.get_roster, without=("fleets_attended",)
            ),
            "orders": Section(campaigns.get_orders),
            "leaderboard": Section(campaigns.get_leaderboard),
            "timeline": Section(campaigns.get_timeline),
            "settings": Section(get_campaign_settings),
            "posts": Section(get_campaign_posts),
            "roles": Section(
                get_campaign_roles,
                without=(
                    "discord_roles",
                    "discord_role_id",
                    "discord_user_id",
                ),
            ),
        },
        {
            "slug": _text("The campaign, from the list."),
            "offset": {
                "type": "integer",
                "minimum": 0,
                "maximum": 100_000,
                "description": "Start after this many kills.",
            },
        },
    ),
    # Learning -----------------------------------------------------------
    ReadTool(
        "get_learning",
        AgentArea.LEARNING,
        "The Learning Center. Sections: certificates (default, each with "
        "its guides), certificate (one), progress (the pilot's own).",
        {
            "certificates": Section(get_certificates),
            "certificate": Section(get_certificate),
            "progress": Section(learning_progress),
        },
        {"slug": _text("The certificate, from the list.")},
    ),
    ReadTool(
        "find_a_mentor",
        AgentArea.LEARNING,
        "Classes and mentors. Sections: classes (default), class (one, with "
        "its mentors and open times), mine (whether the pilot is a mentor). "
        "For mentors: requests (who asks, and booked classes), times (one "
        "request: when both pilots play), teaching (their times and "
        "classes).",
        {
            "classes": Section(get_home),
            "class": Section(get_class),
            "mine": Section(my_mentoring),
            "requests": Section(get_mentoring),
            "times": Section(get_request_slots),
            "teaching": Section(get_mentor_settings),
        },
        {
            "slug": _text("The class, from the classes section."),
            "request_id": _id("The request, from the requests section."),
        },
    ),
    # Tasks, help and your settings --------------------------------------
    ReadTool(
        "get_my_tasks",
        AgentArea.TASKS,
        "What waits on the pilot. Sections: tasks (default), task (one, "
        "with its comments), trial (how their trial is going), settings "
        "(their task switches and quiet hours), notifications, nickname "
        "(the character Discord shows) and app_settings (the desktop app).",
        {
            "tasks": Section(get_my_tasks),
            "task": Section(get_task),
            "trial": Section(
                get_my_trial,
                without=("doctrine_fleets", "helpful_fleets", "hulls"),
            ),
            "settings": Section(get_task_preferences),
            "notifications": Section(notifications.get_preferences),
            "nickname": Section(users.get_discord_nickname),
            "app_settings": Section(
                users.get_desktop_settings, trim=simple_settings
            ),
        },
        {"task_id": _id("The task, from the tasks section.")},
    ),
    ReadTool(
        "list_team_tasks",
        AgentArea.TASKS,
        "For leaders. Sections: teams (default: the teams the pilot leads), "
        "team (one team's tasks), projects, project (one).",
        {
            "teams": Section(get_teams),
            "team": Section(get_team),
            "projects": Section(get_projects),
            "project": Section(get_project),
        },
        {
            "kind": _choice(
                "The team's kind, from the teams section.",
                "corporation",
                "tribe",
                "tribe_group",
            ),
            "team_id": _id("The team, from the teams section."),
            "project_id": _id("The project, from the projects section."),
        },
    ),
    ReadTool(
        "search_site",
        AgentArea.TASKS,
        "Finds the id of a system, corporation, alliance, item type, ship "
        "or known location by name.",
        {"search": Section(get_search, names={"search": "q"})},
        {
            "kind": _choice("What to look for.", *PUBLIC_KINDS),
            "search": _text("At least two letters of the name."),
        },
        ("kind", "search"),
    ),
    # Content and site settings ------------------------------------------
    ReadTool(
        "get_survey_results",
        AgentArea.CONTENT,
        "Survey results, for survey managers. Sections: surveys (default) "
        "and results (one survey).",
        {
            "surveys": Section(surveys.list_campaigns, rows=SURVEYS),
            "results": Section(surveys.get_results, rows=SURVEYS),
        },
        {"campaign_id": _id("The survey, from the surveys section.")},
    ),
)


# Running one ----------------------------------------------------------------

COMMON = {
    "contains": _text("Only rows with this text, in any field."),
    "skip": {
        "type": "integer",
        "minimum": 0,
        "maximum": 100_000,
        "description": "Leave out this many rows first, to read on after an "
        "answer that was cut.",
    },
}


def properties(tool: ReadTool) -> dict:
    found = dict(tool.properties)
    if len(tool.sections) > 1:
        names = list(tool.sections)
        found["section"] = {
            **_choice("What to read.", *names),
            "default": names[0],
        }
    return {**found, **COMMON}


def _values(name: str, section: Section, args: dict) -> dict:
    """The endpoint's arguments, from the tool's."""
    accepted = {}
    missing = [need for need in section.needs if need not in args]
    parameters = list(inspect.signature(section.function).parameters.values())
    by_endpoint_name = {section.names.get(arg, arg): arg for arg in args}
    for parameter in parameters[1:]:
        if parameter.name in section.fixed or section.body:
            continue
        arg = by_endpoint_name.get(parameter.name)
        if arg is not None:
            value = args[arg]
            if arg in section.convert:
                value = section.convert[arg](value)
            accepted[parameter.name] = (
                str(value) if arg in section.text else value
            )
        elif parameter.default is inspect.Parameter.empty:
            missing.append(parameter.name)
    if missing:
        raise SiteRefused(
            f"The {name} section needs {', '.join(dict.fromkeys(missing))}."
        )
    if section.body:
        accepted["payload"] = section.body(args)
    return {**accepted, **section.fixed}


def _refuse_hidden(args: dict) -> None:
    """A private fleet or undisclosed campaign asked for by name answers
    like one that doesn't exist, whoever asks."""
    if "fleet_id" in args and site_calls.private_fleet(args["fleet_id"]):
        raise SiteRefused(site_calls.NOT_FOUND)
    if "slug" in args and site_calls.undisclosed_campaign(args["slug"]):
        raise SiteRefused(site_calls.NOT_FOUND)


def run(tool: ReadTool, user, args: dict):
    """(output, error) for one call."""
    name = args.get("section") or next(iter(tool.sections))
    section = tool.sections[name]
    try:
        _refuse_hidden(args)
        data = site_calls.call(
            user, section.function, **_values(name, section, args)
        )
        if section.trim:
            data = section.trim(data)
        data = site_calls.clean(
            data, section.rows, section.without, section.written
        )
    except SiteRefused as e:
        return None, str(e)
    except ValidationError as e:
        return None, "; ".join(problem["msg"] for problem in e.errors())
    data = site_calls.only_containing(
        data, args.get("contains", ""), args.get("skip", 0)
    )
    try:
        data, cut = site_calls.cut_to_fit(data, site_calls.MAX_ANSWER_CHARS)
    except SiteRefused as e:
        return None, str(e)
    output = {"section": name, "data": data}
    if cut:
        output["cut"] = [
            *cut,
            "Use contains to narrow it, or skip to read on.",
        ]
    return output, ""
