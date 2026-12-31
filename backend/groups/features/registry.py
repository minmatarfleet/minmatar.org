"""Code-defined pilot feature catalog."""

from dataclasses import dataclass, field

from groups.features.types import FeatureScope


@dataclass(frozen=True)
class FeatureDefinition:
    code: str
    label: str
    scope: str
    description: str = ""
    legacy_permission: str = ""
    staff_permission: str = ""
    default_affiliation_names: tuple[str, ...] = field(default_factory=tuple)
    default_tribe_group_codes: tuple[str, ...] = field(default_factory=tuple)
    default_auth_group_names: tuple[str, ...] = field(default_factory=tuple)
    deny_community_statuses: tuple[str, ...] = ("on_leave", "alumni")
    # CHARACTERS scope: holders of this feature add and remove characters.
    # Empty: superusers only.
    managed_by: str = ""


def _aff(*names: str) -> tuple[str, ...]:
    return names


def _tribe_codes(*codes: str) -> tuple[str, ...]:
    return codes


_INDUSTRY_TRIBE_CODES = (
    "supply.production",
    "supply.mining",
    "supply.planetary-interaction",
)


FEATURE_DEFINITIONS: dict[str, FeatureDefinition] = {
    "tribes.apply": FeatureDefinition(
        code="tribes.apply",
        label="Apply to tribe groups",
        scope=FeatureScope.TRIBE_GROUP_TARGET,
        description="Submit applications to join tribe groups.",
        legacy_permission="tribes.add_tribegroupmembership",
        default_affiliation_names=_aff("Alliance", "Associate"),
    ),
    "tribes.manage_memberships": FeatureDefinition(
        code="tribes.manage_memberships",
        label="Manage tribe memberships",
        scope=FeatureScope.TRIBE_CHIEF,
        description="Approve, deny, and manage tribe group memberships.",
        legacy_permission="tribes.change_tribegroupmembership",
    ),
    "fleets.view": FeatureDefinition(
        code="fleets.view",
        label="View fleets",
        scope=FeatureScope.RESOURCE_MATCH,
        description="View fleet catalog and participate in fleet roles.",
        legacy_permission="fleets.view_evefleet",
        default_affiliation_names=_aff("Alliance", "Militia", "Associate"),
    ),
    "fleets.view_alliance": FeatureDefinition(
        code="fleets.view_alliance",
        label="View alliance fleets",
        scope=FeatureScope.AFFILIATION,
        description=(
            "See fleets beyond your own tribe groups. Without it, only "
            "their fleets, your own and ones you're invited to."
        ),
        # On leave and alumni keep what their affiliation sees.
        deny_community_statuses=(),
        default_affiliation_names=_aff("Alliance"),
    ),
    "fleets.create": FeatureDefinition(
        code="fleets.create",
        label="Create fleets",
        scope=FeatureScope.AFFILIATION,
        description="Create and schedule fleets.",
        legacy_permission="fleets.add_evefleet",
        default_affiliation_names=_aff("Alliance"),
    ),
    "fleets.delete": FeatureDefinition(
        code="fleets.delete",
        label="Delete fleets",
        scope=FeatureScope.STAFF,
        description="Delete fleets created by others.",
        legacy_permission="fleets.delete_evefleet",
        staff_permission="fleets.delete_evefleet",
    ),
    # FC mail: the fleet's FC mails its pilots from their own character
    # (docs/fleets/fc-mail.md). The feature opens the page; the endpoints
    # still check that the user is this fleet's FC or its group's manager.
    "fleets.mail": FeatureDefinition(
        code="fleets.mail",
        label="Mail fleet pilots",
        scope=FeatureScope.AFFILIATION,
        description=(
            "Mail the pilots of a fleet you command, in game, from your "
            "own character."
        ),
        default_affiliation_names=_aff("Alliance"),
    ),
    "srp.view": FeatureDefinition(
        code="srp.view",
        label="View SRP",
        scope=FeatureScope.AFFILIATION,
        description="View SRP requests, programs, and stats.",
        legacy_permission="srp.view_evefleetshipreimbursement",
        default_affiliation_names=_aff("Alliance", "Militia"),
    ),
    "srp.submit": FeatureDefinition(
        code="srp.submit",
        label="Submit SRP requests",
        scope=FeatureScope.RESOURCE_MATCH,
        description="Submit killmail reimbursement requests.",
        default_affiliation_names=_aff("Alliance"),
    ),
    "srp.resolve": FeatureDefinition(
        code="srp.resolve",
        label="Resolve SRP killmails",
        scope=FeatureScope.STAFF,
        description="Resolve killmail details for SRP.",
        legacy_permission="srp.add_evefleetshipreimbursement",
        staff_permission="srp.add_evefleetshipreimbursement",
    ),
    "srp.process": FeatureDefinition(
        code="srp.process",
        label="Process SRP requests",
        scope=FeatureScope.STAFF,
        description="Approve, deny, and manage SRP reimbursements.",
        legacy_permission="srp.change_evefleetshipreimbursement",
        staff_permission="srp.change_evefleetshipreimbursement",
    ),
    "srp.fleet_deny": FeatureDefinition(
        code="srp.fleet_deny",
        label="Deny SRP on your fleets",
        scope=FeatureScope.AFFILIATION,
        description=(
            "See the SRP requests filed against fleets you created and "
            "reject pending ones with a reason. Never approve."
        ),
        default_affiliation_names=_aff("Alliance"),
    ),
    "srp.programs.manage": FeatureDefinition(
        code="srp.programs.manage",
        label="Manage SRP program amounts",
        scope=FeatureScope.STAFF,
        description=(
            "Edit the SRP payout per hull and recalculate outstanding "
            "requests."
        ),
        legacy_permission="srp.change_shipreimbursementprogram",
        staff_permission="srp.change_shipreimbursementprogram",
    ),
    "structures.view": FeatureDefinition(
        code="structures.view",
        label="View structures",
        scope=FeatureScope.AFFILIATION,
        description="View alliance structures.",
        legacy_permission="structures.view_evestructure",
        default_affiliation_names=_aff("Alliance", "Associate"),
    ),
    "jumps.ask_cynos": FeatureDefinition(
        code="jumps.ask_cynos",
        label="Ask for cynos",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Ask the pilots who light cynos for others to light the ones of "
            "a planned jump."
        ),
        default_tribe_group_codes=_tribe_codes(
            "capitals.dreads", "capitals.faxes", "pulse.fleet-commanders"
        ),
    ),
    "structures.locations.manage": FeatureDefinition(
        code="structures.locations.manage",
        label="Manage alliance locations",
        scope=FeatureScope.TRIBE_CHIEF,
        description=(
            "Approve structures pilots add to the structure browser and "
            "edit a location's audience, tags and site settings; market "
            "hubs and campaign links need their own access. Held by the "
            "Freighters chiefs and that tribe's chief."
        ),
        legacy_permission="eveonline.change_evelocation",
        staff_permission="eveonline.change_evelocation",
        default_tribe_group_codes=_tribe_codes("supply.freighters"),
    ),
    "structures.timers.view": FeatureDefinition(
        code="structures.timers.view",
        label="View structure timers",
        scope=FeatureScope.AFFILIATION,
        description="View structure timer schedules.",
        legacy_permission="structures.view_evestructuretimer",
        default_affiliation_names=_aff("Alliance", "Associate"),
    ),
    "structures.timers.manage": FeatureDefinition(
        code="structures.timers.manage",
        label="Manage structure timers",
        scope=FeatureScope.AFFILIATION,
        description="Create and update structure timers.",
        legacy_permission="structures.add_evestructuretimer",
        default_affiliation_names=_aff("Alliance"),
    ),
    "structures.timers.correct": FeatureDefinition(
        code="structures.timers.correct",
        label="Correct structure timers",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Edit or delete a wrong structure timer and review the "
            "structure pings sent to Discord."
        ),
        legacy_permission="structures.change_evestructuretimer",
        default_tribe_group_codes=_tribe_codes("pulse.fleet-commanders"),
    ),
    "fleets.npsi_sources.manage": FeatureDefinition(
        code="fleets.npsi_sources.manage",
        label="Manage NPSI event sources",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Add, edit and disable the external calendars imported into the "
            "fleet schedule, and preview what they imported."
        ),
        legacy_permission="fleets.change_npsieventsource",
        default_tribe_group_codes=_tribe_codes("pulse.fleet-commanders"),
    ),
    "battlereports.manage": FeatureDefinition(
        code="battlereports.manage",
        label="Manage any battle report",
        scope=FeatureScope.STAFF,
        description=(
            "Edit, rebuild, delete and open any battle report at /brs, "
            "members-only ones included, not only your own."
        ),
        staff_permission="battlereports.change_battlereport",
    ),
    "help_tickets.manage": FeatureDefinition(
        code="help_tickets.manage",
        label="Manage help ticket categories",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Add and rename help ticket categories, set who owns them and "
            "where they are routed, and order the panel options."
        ),
        legacy_permission="help_tickets.change_helprequestcategory",
        default_tribe_group_codes=_tribe_codes("pulse.technology"),
    ),
    "moons.view": FeatureDefinition(
        code="moons.view",
        label="View moons",
        scope=FeatureScope.AFFILIATION,
        description="View moon extraction data.",
        legacy_permission="moons.view_evemoon",
        default_affiliation_names=_aff("Alliance"),
    ),
    "moons.manage": FeatureDefinition(
        code="moons.manage",
        label="Manage moons",
        scope=FeatureScope.STAFF,
        description="Add and manage moon records.",
        legacy_permission="moons.add_evemoon",
        staff_permission="moons.add_evemoon",
    ),
    "recruitment.scout": FeatureDefinition(
        code="recruitment.scout",
        label="Run the recruitment scout",
        scope=FeatureScope.STAFF,
        description="Register scout replies for click tracking and read "
        "their click stats.",
        legacy_permission="recruitment.add_scoutoutreach",
        staff_permission="recruitment.add_scoutoutreach",
    ),
    "posts.create": FeatureDefinition(
        code="posts.create",
        label="Create posts",
        scope=FeatureScope.AFFILIATION,
        description="Create blog posts.",
        legacy_permission="posts.add_evepost",
        default_affiliation_names=_aff("Alliance"),
    ),
    "posts.edit": FeatureDefinition(
        code="posts.edit",
        label="Edit posts",
        scope=FeatureScope.AFFILIATION,
        description="Edit own blog posts.",
        legacy_permission="posts.change_evepost",
        default_affiliation_names=_aff("Alliance"),
    ),
    "posts.delete": FeatureDefinition(
        code="posts.delete",
        label="Delete posts",
        scope=FeatureScope.AFFILIATION,
        description="Delete own blog posts.",
        legacy_permission="posts.delete_evepost",
        default_affiliation_names=_aff("Alliance"),
    ),
    "creators.connect": FeatureDefinition(
        code="creators.connect",
        label="Connect creator accounts",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Link Twitch, YouTube, and Reddit accounts for Our content."
        ),
        default_tribe_group_codes=_tribe_codes("pulse.thinkspeak"),
    ),
    "campaigns.content": FeatureDefinition(
        code="campaigns.content",
        label="Curate campaign news",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Attach posts to a campaign, take them off and pin one to the "
            "top of its Overview."
        ),
        default_tribe_group_codes=_tribe_codes("pulse.thinkspeak"),
    ),
    "industry.order.submit": FeatureDefinition(
        code="industry.order.submit",
        label="Submit industry orders",
        scope=FeatureScope.TRIBE_CHIEF,
        description="Submit industry orders as an industry tribe chief.",
        default_tribe_group_codes=_tribe_codes(*_INDUSTRY_TRIBE_CODES),
    ),
    "industry.order.manage": FeatureDefinition(
        code="industry.order.manage",
        label="Manage industry orders",
        scope=FeatureScope.TRIBE_CHIEF,
        description=(
            "Edit any industry order's deadline, location, contract "
            "recipient, campaign and fulfilled state on the order page, "
            "cancel any order with a reason, and maintain delivery "
            "locations and catalog sourcing."
        ),
        legacy_permission="industry.change_industryorder",
        default_tribe_group_codes=_tribe_codes(*_INDUSTRY_TRIBE_CODES),
    ),
    "industry.order.submit.produced": FeatureDefinition(
        code="industry.order.submit.produced",
        label="Submit produced industry orders",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Submit manufacturing orders limited to produced catalog items "
            "(Supply Market members)."
        ),
        default_tribe_group_codes=_tribe_codes("supply.market"),
    ),
    "industry.loyalty.trade": FeatureDefinition(
        code="industry.loyalty.trade",
        label="Post LP sell orders",
        scope=FeatureScope.AFFILIATION,
        description="Post loyalty-point sell orders on the buyback board.",
        default_affiliation_names=_aff("Alliance", "Militia", "Associate"),
    ),
    "industry.loyalty.buy": FeatureDefinition(
        code="industry.loyalty.buy",
        label="Buy LP without a help ticket",
        scope=FeatureScope.AFFILIATION,
        description=(
            "Order LP or blueprints on the site and pay straight away. "
            "Everyone else's order opens a help ticket."
        ),
        default_affiliation_names=_aff("Alliance", "Associate"),
    ),
    "industry.loyalty.manage": FeatureDefinition(
        code="industry.loyalty.manage",
        label="Manage LP buyback",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Post buy orders and claim/settle loyalty-point buyback orders."
        ),
        default_tribe_group_codes=_tribe_codes("supply.loyalty-points"),
    ),
    "industry.loyalty.settings": FeatureDefinition(
        code="industry.loyalty.settings",
        label="Configure LP buyback",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Set what we buy and sell LP for, the volume discounts and the "
            "blueprint fee."
        ),
        legacy_permission="industry.change_industryloyaltypoint",
        default_tribe_group_codes=_tribe_codes("supply.loyalty-points"),
    ),
    "market.manage": FeatureDefinition(
        code="market.manage",
        label="Manage market hubs",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Add or remove market hubs, switch order-book sync, and edit "
            "stocking expectations on Market ops."
        ),
        legacy_permission="eveonline.change_evelocation",
        default_tribe_group_codes=_tribe_codes("supply.market"),
    ),
    "market.contracts.view": FeatureDefinition(
        code="market.contracts.view",
        label="See market contracts",
        scope=FeatureScope.AFFILIATION,
        description=(
            "See the Contracts tab on Market seeding: which fits are on "
            "contract, what sold and who sells them. Alliance and associate "
            "members only, also on leave."
        ),
        default_affiliation_names=_aff("Alliance", "Associate"),
        deny_community_statuses=("alumni",),
    ),
    "market.fitting_buy_orders.create": FeatureDefinition(
        code="market.fitting_buy_orders.create",
        label="Create fitting buy orders",
        scope=FeatureScope.AFFILIATION,
        description=(
            "Create a fitting buy order on Market > Fitting orders. Alliance "
            "and associate members only."
        ),
        default_affiliation_names=_aff("Alliance", "Associate"),
    ),
    "buyback.manage": FeatureDefinition(
        code="buyback.manage",
        label="Manage buyback settings",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Edit the buyback rates, location and accepted-items list."
        ),
        legacy_permission="buyback.change_evebuybacksettings",
        default_tribe_group_codes=_tribe_codes("supply.mining"),
    ),
    "freight.manage": FeatureDefinition(
        code="freight.manage",
        label="Manage freight routes",
        scope=FeatureScope.TRIBE_CHIEF,
        description=(
            "Add, edit and retire freight routes and their pricing. "
            "Held by the Freighters chief and that tribe's chief."
        ),
        legacy_permission="freight.change_evefreightroute",
        default_tribe_group_codes=_tribe_codes("supply.freighters"),
    ),
    "freight.contracts.view_all": FeatureDefinition(
        code="freight.contracts.view_all",
        label="See every freight contract",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "See every open freight contract, not only your own, so you "
            "can take them from the top of the queue. Held by the "
            "Freighters tribe group."
        ),
        default_tribe_group_codes=_tribe_codes("supply.freighters"),
    ),
    "applications.manage": FeatureDefinition(
        code="applications.manage",
        label="Manage corp applications",
        scope=FeatureScope.STAFF,
        description="Accept and reject corporation applications, and make and read quiz links.",
        legacy_permission="applications.change_evecorporationapplication",
        staff_permission="applications.change_evecorporationapplication",
    ),
    "applications.view": FeatureDefinition(
        code="applications.view",
        label="View corp applications",
        scope=FeatureScope.STAFF,
        description="View corporation applications.",
        legacy_permission="applications.view_evecorporationapplication",
        staff_permission="applications.view_evecorporationapplication",
    ),
    "characters.view_staff": FeatureDefinition(
        code="characters.view_staff",
        label="View characters (staff)",
        scope=FeatureScope.STAFF,
        description="View other users' characters as staff.",
        legacy_permission="eveonline.view_evecharacter",
        staff_permission="eveonline.view_evecharacter",
    ),
    "characters.delete_staff": FeatureDefinition(
        code="characters.delete_staff",
        label="Delete characters (staff)",
        scope=FeatureScope.STAFF,
        description="Delete other users' characters as staff.",
        legacy_permission="eveonline.delete_evecharacter",
        staff_permission="eveonline.delete_evecharacter",
    ),
    "tech.ops": FeatureDefinition(
        code="tech.ops",
        label="Technology operations",
        scope=FeatureScope.AUTH_GROUP,
        description="Access technology team operations endpoints.",
        default_auth_group_names=_aff("Technology Team"),
        deny_community_statuses=(),
    ),
    "agent.mcp.use": FeatureDefinition(
        code="agent.mcp.use",
        label="Sign in to the agent MCP",
        scope=FeatureScope.AFFILIATION,
        description=(
            "Connect an AI assistant (Claude, ChatGPT, Gemini) to the pilot's "
            "account. What it "
            "can do is still each tool's own check "
            "(docs/auth/agent-pilot-sign-in.md)."
        ),
        default_affiliation_names=_aff("Alliance", "Associate"),
    ),
    "agent.mcp.admin": FeatureDefinition(
        code="agent.mcp.admin",
        label="Admin tools in the agent MCP",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "Sign in with the admin scope: every Discord, ESI and Reddit "
            "tool. Superusers only: wire no group."
        ),
        deny_community_statuses=(),
    ),
    "freight.ships": FeatureDefinition(
        code="freight.ships",
        label="Ships",
        scope=FeatureScope.CHARACTERS,
        description=(
            "See Freight's Ships tab: moving fitted ships by capital. In "
            "testing, so only pilots whose character is added on Freight "
            "settings; wire Alliance to open it to everyone "
            "(docs/freight/ships.md)."
        ),
        managed_by="freight.manage",
    ),
    "idle_assets.view": FeatureDefinition(
        code="idle_assets.view",
        label="Idle assets",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "Open the Assets pages: idle ships, and items our fitting orders "
            "need. Hidden for now, so only superusers; to try it out, wire "
            "a group of pilots (docs/idle-assets.md)."
        ),
    ),
    "idle_assets.export": FeatureDefinition(
        code="idle_assets.export",
        label="Idle assets: Exports",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "See what stations hold in total, and offer to buy it to sell in "
            "Jita. For freighter pilots, who need Idle assets too. Nobody "
            "has it at first (docs/idle-assets.md)."
        ),
    ),
    "market.ship_orders": FeatureDefinition(
        code="market.ship_orders",
        label="Ship orders",
        scope=FeatureScope.CHARACTERS,
        description=(
            "Order fitted ships to a place, and supply such orders. In "
            "testing, so only pilots whose character a superuser adds on "
            "the Ship orders page; wire Alliance to open it to everyone "
            "(docs/ship-orders.md)."
        ),
    ),
    "publishing.submit": FeatureDefinition(
        code="publishing.submit",
        label="Submit media for the alliance's socials",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "Send finished videos (YouTube) and screenshots (Instagram) for "
            "review. Wire the Thinkspeak Media submitter rank's group "
            "(docs/media/README.md)."
        ),
        default_auth_group_names=_aff("Media Submitters"),
    ),
    "publishing.approve": FeatureDefinition(
        code="publishing.approve",
        label="Approve and publish media",
        scope=FeatureScope.STAFF,
        description=(
            "Approve, schedule, send back and publish stories. Superusers "
            "and the Media Editors group, which holds the permission."
        ),
        staff_permission="publishing.approve_submission",
        legacy_permission="publishing.approve_submission",
        deny_community_statuses=(),
    ),
    "publishing.setup": FeatureDefinition(
        code="publishing.setup",
        label="Set up publishing",
        scope=FeatureScope.STAFF,
        description=(
            "The publishing setup page: sign-ins to YouTube, Instagram and "
            "TikTok, storage, Discord channels. Superusers; nobody else gets "
            "the permission."
        ),
        staff_permission="publishing.manage_setup",
        legacy_permission="publishing.manage_setup",
        deny_community_statuses=(),
    ),
    "alliance.health": FeatureDefinition(
        code="alliance.health",
        label="View alliance health",
        scope=FeatureScope.STAFF,
        description=(
            "View alliance health dashboard (MAP, quiet pilots, corps, cohorts)."
        ),
        staff_permission="alliance.view_alliancehealth",
        legacy_permission="alliance.view_alliancehealth",
        deny_community_statuses=(),
    ),
    "alliance.health.executor": FeatureDefinition(
        code="alliance.health.executor",
        label="Act on alliance health alliance-wide",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "See every corporation on the alliance health board and change "
            "any member's community status, except promoting from trial."
        ),
        default_auth_group_names=_aff("People Team"),
    ),
    "tribes.structure.manage": FeatureDefinition(
        code="tribes.structure.manage",
        label="Create and archive tribes and groups",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "Create, rename and archive tribes and tribe groups, and change "
            "any chief. The linked Discord role is made automatically."
        ),
        default_auth_group_names=_aff("People Team"),
        legacy_permission="tribes.change_tribe",
    ),
    "tribes.configure": FeatureDefinition(
        code="tribes.configure",
        label="Configure tribes and groups",
        scope=FeatureScope.STAFF,
        description=(
            "Change a group's join rules and feature switches, lock its "
            "requirements and ranks, bind its Discord server, and read the "
            "configuration log. Granting a group pilot features stays with "
            "superusers."
        ),
        legacy_permission="tribes.change_tribegroup",
        staff_permission="tribes.change_tribegroup",
    ),
    "corporations.affiliation.manage": FeatureDefinition(
        code="corporations.affiliation.manage",
        label="Set corporation affiliations",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "Put a corporation on an affiliation type (Alliance, Associate, "
            "Militia...) or take it off, with a history entry."
        ),
        default_auth_group_names=_aff("People Team"),
        legacy_permission="groups.change_affiliationtype",
    ),
    "fittings.doctrine.approve": FeatureDefinition(
        code="fittings.doctrine.approve",
        label="Approve doctrine changes",
        scope=FeatureScope.TRIBE_CHIEF,
        description="Approve doctrine and fitting change requests.",
        default_tribe_group_codes=_tribe_codes("pulse.readiness"),
    ),
    "fittings.doctrine.propose": FeatureDefinition(
        code="fittings.doctrine.propose",
        label="Propose doctrine changes",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description="Propose doctrine and fitting changes.",
        default_tribe_group_codes=_tribe_codes("pulse.readiness"),
    ),
    "fittings.admin": FeatureDefinition(
        code="fittings.admin",
        label="Administer fittings and doctrines",
        scope=FeatureScope.STAFF,
        description=(
            "Create, edit, retire and restore fittings and doctrines on the "
            "site without review, set a doctrine's protection level and "
            "edit fitting skill overrides."
        ),
        staff_permission="fittings.change_evefitting",
        legacy_permission="fittings.change_evefitting",
    ),
    "surveys.manage": FeatureDefinition(
        code="surveys.manage",
        label="Manage community surveys",
        scope=FeatureScope.STAFF,
        description=(
            "Create, open, and close community survey campaigns and view "
            "corporation fill-out progress, and read the responses."
        ),
        staff_permission="surveys.change_surveycampaign",
        legacy_permission="surveys.change_surveycampaign",
        deny_community_statuses=(),
    ),
    "tasks.manage": FeatureDefinition(
        code="tasks.manage",
        label="Manage tasks",
        scope=FeatureScope.STAFF,
        description=(
            "Turn automatic tasks on or off, set their timers, and see "
            "project templates."
        ),
        staff_permission="taskboard.change_taskrulesetting",
        legacy_permission="taskboard.change_taskrulesetting",
        deny_community_statuses=(),
    ),
    "intel.view": FeatureDefinition(
        code="intel.view",
        label="View intel",
        scope=FeatureScope.AFFILIATION,
        description=(
            "See shared d-scans and Local reports and the capital and fleet "
            "pings in the desktop app's Intel window."
        ),
        legacy_permission="intel.view_intelreport",
        default_affiliation_names=_aff("Alliance", "Associate"),
    ),
    "intel.report": FeatureDefinition(
        code="intel.report",
        label="Share intel",
        scope=FeatureScope.AFFILIATION,
        description="Paste a d-scan or Local list into the shared intel sheet.",
        legacy_permission="intel.add_intelreport",
        default_affiliation_names=_aff("Alliance", "Associate"),
    ),
    "intel.affiliations": FeatureDefinition(
        code="intel.affiliations",
        label="Manage intel affiliations",
        scope=FeatureScope.STAFF,
        description=(
            "See the evidence behind blocs, pets and associates, confirm or "
            "reject suggested affiliations, and check members who fly with "
            "other blocs."
        ),
        staff_permission="intel.change_intelaffiliation",
        legacy_permission="intel.change_intelaffiliation",
    ),
    "intel.standings": FeatureDefinition(
        code="intel.standings",
        label="View affiliations",
        scope=FeatureScope.AFFILIATION,
        description=(
            "See where we stand with other groups, and what is saved about "
            "them for everyone in the alliance."
        ),
        default_affiliation_names=_aff("Alliance"),
    ),
    "intel.standings.fleet_commanders": FeatureDefinition(
        code="intel.standings.fleet_commanders",
        label="Affiliations, as a Fleet Commander",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Set standings, add what we know about a group, and see what is "
            "saved for Fleet Commanders."
        ),
        default_tribe_group_codes=_tribe_codes("pulse.fleet-commanders"),
    ),
    "intel.standings.diplomats": FeatureDefinition(
        code="intel.standings.diplomats",
        label="Affiliations, as a Diplomat",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Everything a Fleet Commander can do on Affiliations, and see "
            "what is saved for Diplomats."
        ),
        default_tribe_group_codes=_tribe_codes("support.diplomacy"),
    ),
    "intel.standings.recon": FeatureDefinition(
        code="intel.standings.recon",
        label="Affiliations, as Recon",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Add structures, stagings, ship caches and notes about a group, "
            "answer recommendations, and see what is saved for Fleet "
            "Commanders."
        ),
        default_tribe_group_codes=_tribe_codes("intel.scouts"),
    ),
    "intel.tasks": FeatureDefinition(
        code="intel.tasks",
        label="Scout for fleets",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description="Take what FCs ask Recon to watch, and record a structure's condition.",
        default_tribe_group_codes=_tribe_codes("intel.scouts"),
    ),
    "intel.tasks.manage": FeatureDefinition(
        code="intel.tasks.manage",
        label="Mark target structures",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=("Mark structures as targets on the hitlist."),
        default_tribe_group_codes=_tribe_codes("pulse.fleet-commanders"),
    ),
    "intel.capitals": FeatureDefinition(
        code="intel.capitals",
        label="View capital intel",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "See which capital pilots tracked alliances have, and choose "
            "the alliances."
        ),
        default_tribe_group_codes=_tribe_codes(
            "pulse.fleet-commanders", "intel.scouts"
        ),
    ),
    "posts.tags.manage": FeatureDefinition(
        code="posts.tags.manage",
        label="Manage post tags",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description="Create, rename and merge the tags used on posts.",
        legacy_permission="posts.change_evetag",
        default_tribe_group_codes=_tribe_codes("pulse.thinkspeak"),
    ),
    "reddit.approvals.manage": FeatureDefinition(
        code="reddit.approvals.manage",
        label="Review corporation Reddit posts",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Approve or reject corporation Reddit post templates and "
            "changes, and run the Reddit rotation."
        ),
        legacy_permission="reddit.change_redditpostchangerequest",
        default_tribe_group_codes=_tribe_codes("pulse.thinkspeak"),
    ),
    "campaigns.view": FeatureDefinition(
        code="campaigns.view",
        label="View campaigns",
        scope=FeatureScope.AFFILIATION,
        description="See Faction Warfare campaigns and their standings.",
        legacy_permission="campaigns.view_campaign",
        default_affiliation_names=_aff("Alliance", "Militia", "Associate"),
    ),
    "campaigns.enlist": FeatureDefinition(
        code="campaigns.enlist",
        label="Take part in campaigns",
        scope=FeatureScope.AFFILIATION,
        description=(
            "Every campaign counts these pilots' activity, and they can "
            "report a system's advantage."
        ),
        legacy_permission="campaigns.add_campaignenlistment",
        default_affiliation_names=_aff("Alliance"),
    ),
    "campaigns.form_gang": FeatureDefinition(
        code="campaigns.form_gang",
        label="Form campaign gangs",
        scope=FeatureScope.AFFILIATION,
        description="Start a tracked gang from a campaign page.",
        legacy_permission="campaigns.add_campaignevent",
        default_affiliation_names=_aff("Alliance"),
    ),
    "campaigns.create": FeatureDefinition(
        code="campaigns.create",
        label="Create campaigns",
        scope=FeatureScope.AUTH_GROUP,
        description="Create and schedule Faction Warfare campaigns.",
        legacy_permission="campaigns.add_campaign",
    ),
    "campaigns.manage": FeatureDefinition(
        code="campaigns.manage",
        label="Manage campaigns",
        scope=FeatureScope.STAFF,
        description="Edit any campaign, accept weekly plans, set orders.",
        legacy_permission="campaigns.change_campaign",
        staff_permission="campaigns.change_campaign",
    ),
    "campaigns.coordination": FeatureDefinition(
        code="campaigns.coordination",
        label="Campaign coordination Discord",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "Link a campaign to a Discord server and its timers and fleet "
            "pings channels. Unwired, so only superusers pass."
        ),
        deny_community_statuses=(),
    ),
    # Site gates moved off Django permission strings. Each one ships with
    # empty wiring plus the permission it replaces as legacy_permission, so
    # its audience is exactly today's; widen it by wiring it in the admin.
    "fleets.manage_any": FeatureDefinition(
        code="fleets.manage_any",
        label="Manage any fleet",
        scope=FeatureScope.STAFF,
        description=(
            "Edit, run, and see hidden volunteer rosters on fleets you "
            "don't command."
        ),
        legacy_permission="fleets.manage_any_fleet",
        staff_permission="fleets.manage_any_fleet",
    ),
    "tribes.roster.view": FeatureDefinition(
        code="tribes.roster.view",
        label="View tribe rosters",
        scope=FeatureScope.AFFILIATION,
        description="See member names and portraits on tribe group rosters.",
        legacy_permission="eveonline.add_evecharactertag",
    ),
    "industry.industrialists.view": FeatureDefinition(
        code="industry.industrialists.view",
        label="View industrialists",
        scope=FeatureScope.AFFILIATION,
        description="Open the industrialists directory.",
        legacy_permission="eveonline.add_evecharactertag",
    ),
    "characters.readiness": FeatureDefinition(
        code="characters.readiness",
        label="Character readiness",
        scope=FeatureScope.AFFILIATION,
        description=(
            "Show readiness and missing-tag warnings for your characters."
        ),
        legacy_permission="eveonline.add_evecharactertag",
    ),
    "corporations.members.view_all": FeatureDefinition(
        code="corporations.members.view_all",
        label="View all corporation members",
        scope=FeatureScope.STAFF,
        description="Open the alliance-wide corporation member lists.",
        legacy_permission="eveonline.view_evecorporation",
        staff_permission="eveonline.view_evecorporation",
    ),
    "notifications.push": FeatureDefinition(
        code="notifications.push",
        label="Push notifications",
        scope=FeatureScope.AFFILIATION,
        description="Subscribe a browser to push notifications.",
        legacy_permission="subscriptions.add_usersubscription",
    ),
    "learning.admin": FeatureDefinition(
        code="learning.admin",
        label="Administer certificates",
        scope=FeatureScope.STAFF,
        description="Links from the learning pages to certificate admin.",
        legacy_permission="learning.change_certificate",
        staff_permission="learning.view_certificate",
    ),
    "skillsets.admin": FeatureDefinition(
        code="skillsets.admin",
        label="Administer skillsets",
        scope=FeatureScope.STAFF,
        description="Links from the learning pages to skillset admin.",
        legacy_permission="eveonline.change_eveskillset",
        staff_permission="eveonline.view_eveskillset",
    ),
    "learning.mentors": FeatureDefinition(
        code="learning.mentors",
        label="Request mentor classes",
        scope=FeatureScope.AFFILIATION,
        description=(
            "Ask a mentor for a one-to-one class and ask to become a mentor."
        ),
        default_affiliation_names=_aff("Alliance"),
    ),
    "learning.manage": FeatureDefinition(
        code="learning.manage",
        label="Author learning content",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Edit certificates, learning guides and onboarding programs, "
            "and award or revoke certificates by hand."
        ),
        legacy_permission="learning.change_certificate",
        default_tribe_group_codes=_tribe_codes("pulse.thinkspeak"),
    ),
    "skillsets.manage": FeatureDefinition(
        code="skillsets.manage",
        label="Author skillsets",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Create, edit, import, retire and delete skill plans, and link "
            "them to doctrines and fittings (Readiness owns skill plans)."
        ),
        legacy_permission="eveonline.change_eveskillset",
        default_tribe_group_codes=_tribe_codes("pulse.readiness"),
    ),
    "creators.moderate": FeatureDefinition(
        code="creators.moderate",
        label="Moderate creators",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Approve or suspend creator accounts and feature or hide items."
        ),
        legacy_permission="creators.change_creatoraccount",
        default_tribe_group_codes=_tribe_codes("pulse.thinkspeak"),
    ),
    "content.manage": FeatureDefinition(
        code="content.manage",
        label="Manage site content",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description="Edit the alliance content sections.",
        default_tribe_group_codes=_tribe_codes("pulse.thinkspeak"),
        deny_community_statuses=(),
    ),
    "surveys.results.view": FeatureDefinition(
        code="surveys.results.view",
        label="View survey results",
        scope=FeatureScope.STAFF,
        description=(
            "Read survey responses. Survey managers pass (same staff "
            "permission as surveys.manage), as do superusers."
        ),
        staff_permission="surveys.change_surveycampaign",
        legacy_permission="surveys.change_surveycampaign",
        deny_community_statuses=(),
    ),
    "esi_health.manage": FeatureDefinition(
        code="esi_health.manage",
        label="Manage ESI health",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "See every corporation's ESI problems, decide how scope changes "
            "are asked for and message pilots on Discord. Unwired, so only "
            "superusers pass."
        ),
        deny_community_statuses=(),
    ),
    "site.debug_pages": FeatureDefinition(
        code="site.debug_pages",
        label="Debug pages",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "Internal data and in-progress pages. Unwired, so only "
            "superusers pass."
        ),
        deny_community_statuses=(),
    ),
    "characters.lookup": FeatureDefinition(
        code="characters.lookup",
        label="Look up a user's characters",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "List the characters behind any primary character. Unwired, so "
            "only superusers pass."
        ),
        deny_community_statuses=(),
    ),
    "site.all_pages": FeatureDefinition(
        code="site.all_pages",
        label="See every page",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "The page finder and breadcrumbs list every page as available, "
            "whatever its own gate. Unwired, so only superusers pass."
        ),
        deny_community_statuses=(),
    ),
    "voice.join": FeatureDefinition(
        code="voice.join",
        label="Join fleet voice",
        scope=FeatureScope.AFFILIATION,
        description=(
            "Connect to the alliance Mumble server: Lobby, the Open channels "
            "and any Mumble fleet the pilot is in."
        ),
        default_affiliation_names=_aff("Alliance", "Associate"),
    ),
    "voice.commander": FeatureDefinition(
        code="voice.commander",
        label="Command in every Mumble fleet",
        scope=FeatureScope.TRIBE_MEMBERSHIP,
        description=(
            "Sit in Command, speak first and broadcast in every Mumble fleet "
            "branch."
        ),
        default_tribe_group_codes=_tribe_codes("pulse.fleet-commanders"),
    ),
    "voice.admin": FeatureDefinition(
        code="voice.admin",
        label="Administer fleet voice",
        scope=FeatureScope.AUTH_GROUP,
        description=(
            "Move, mute and kick anywhere on Mumble and ban pilots from voice. "
            "Strategic FCs have it too. Unwired, so otherwise only superusers."
        ),
        deny_community_statuses=(),
    ),
}
