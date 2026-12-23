from enum import Enum
from typing import List

from esi.models import Token, Scope

BASIC_SCOPES = [
    "esi-corporations.read_structures.v1",
    "esi-fleets.read_fleet.v1",
    "esi-fleets.write_fleet.v1",
    "esi-assets.read_assets.v1",
    "esi-skills.read_skills.v1",
    "esi-skills.read_skillqueue.v1",
    "esi-killmails.read_killmails.v1",
    "esi-clones.read_clones.v1",
    "esi-clones.read_implants.v1",
    # Character search covers corporations and alliances, not only structures.
    "esi-search.search_structures.v1",
    # Added together (2026-11) so the next re-login covers what the site is
    # likely to read about a pilot, without another round of asking. Each is
    # read-only and about the pilot's own standing in their corporation or
    # what their docking access already shows; no mail, contacts or location
    # (location is Desktop's, on a click). Mail stays out for good.
    "esi-characters.read_corporation_roles.v1",
    "esi-characters.read_titles.v1",
    "esi-characters.read_medals.v1",
    "esi-characters.read_standings.v1",
    "esi-characters.read_freelance_jobs.v1",
    "esi-fittings.read_fittings.v1",
    "esi-universe.read_structures.v1",
    # Added together (2026-12): the pilot's own wallet; the structure access
    # lists they can see (who else is on them is a spy check); their
    # activities; and structures they own, to resolve assets inside them.
    "esi-wallet.read_character_wallet.v1",
    "esi-access.read_lists.v1",
    "esi-activities.read_character.v1",
    "esi-structures.read_character.v1",
    # Moved from Market (2026-12): every pilot's own contracts and orders.
    "esi-contracts.read_character_contracts.v1",
    "esi-markets.read_character_orders.v1",
]

DIRECTOR_SCOPES = [
    "esi-characters.read_notifications.v1",
    "esi-corporations.read_corporation_membership.v1",
    "esi-corporations.read_blueprints.v1",
    "esi-corporations.read_contacts.v1",
    "esi-corporations.read_container_logs.v1",
    "esi-corporations.read_divisions.v1",
    "esi-corporations.read_facilities.v1",
    "esi-corporations.read_fw_stats.v1",
    "esi-corporations.read_medals.v1",
    "esi-corporations.read_projects.v1",
    "esi-corporations.read_standings.v1",
    "esi-corporations.read_starbases.v1",
    "esi-corporations.read_titles.v1",
    "esi-corporations.track_members.v1",
    "esi-assets.read_corporation_assets.v1",
    "esi-killmails.read_corporation_killmails.v1",
    "esi-planets.read_customs_offices.v1",
    "esi-wallet.read_corporation_wallets.v1",
    # Every other corporation scope ESI has (2026-11), so a director logs in
    # once. Corporation contracts, orders, jobs and mining also sit in Market
    # and Industry; scope_group() tells those groups apart by their character
    # scopes.
    "esi-contracts.read_corporation_contracts.v1",
    "esi-corporations.read_freelance_jobs.v1",
    "esi-industry.read_corporation_jobs.v1",
    "esi-industry.read_corporation_mining.v1",
    "esi-markets.read_corporation_orders.v1",
    "esi-structures.read_corporation.v1",
]

# Scopes added to a group after tokens were granted that no
# feature needs yet. Gates (token_satisfies_type: tribe group token
# requirements, and the groups scope_groups() lists) don't require them, so
# growing a group never locks a pilot out; the "Update ESI" task still asks
# for them. Take a scope out of here when a feature starts depending on it.
NOT_GATED_SCOPES = {
    "Basic": frozenset(
        [
            "esi-characters.read_corporation_roles.v1",
            "esi-characters.read_titles.v1",
            "esi-characters.read_medals.v1",
            "esi-characters.read_standings.v1",
            "esi-characters.read_freelance_jobs.v1",
            "esi-fittings.read_fittings.v1",
            "esi-universe.read_structures.v1",
            "esi-wallet.read_character_wallet.v1",
            "esi-access.read_lists.v1",
            "esi-activities.read_character.v1",
            "esi-structures.read_character.v1",
            "esi-contracts.read_character_contracts.v1",
            "esi-markets.read_character_orders.v1",
        ]
    ),
    "Director": frozenset(
        [
            "esi-contracts.read_corporation_contracts.v1",
            "esi-corporations.read_freelance_jobs.v1",
            "esi-industry.read_corporation_jobs.v1",
            "esi-industry.read_corporation_mining.v1",
            "esi-markets.read_corporation_orders.v1",
            "esi-structures.read_corporation.v1",
        ]
    ),
    # Contacts (2026-12), for FCs setting temporary standings. Fittings
    # tokens granted before keep counting as Fleet Commander.
    "Executor": frozenset(
        [
            "esi-alliances.read_contacts.v1",
            "esi-mail.read_mail.v1",
            "esi-mail.organize_mail.v1",
        ]
    ),
    "FleetCommander": frozenset(
        [
            "esi-characters.read_contacts.v1",
            "esi-characters.write_contacts.v1",
        ]
    ),
}

INDUSTRY_SCOPES = [
    "esi-characters.read_blueprints.v1",
    "esi-characters.read_agents_research.v1",
    "esi-planets.manage_planets.v1",
    "esi-planets.read_customs_offices.v1",
    "esi-industry.read_character_jobs.v1",
    "esi-industry.read_character_mining.v1",
    "esi-industry.read_corporation_jobs.v1",
    "esi-industry.read_corporation_mining.v1",
]

# Only what the market tools call: structure order books, attributed orders
# and contracts. Corp wallets stay in Director, where buyback and the wallet
# journal look for them. The pilot's own contracts and orders are in Basic.
MARKET_SCOPES = [
    "esi-contracts.read_corporation_contracts.v1",
    "esi-markets.read_corporation_orders.v1",
    "esi-markets.structure_markets.v1",
]

# The alliance's mail-sending character. Its own mail is read and organised
# here; no pilot's mail is ever asked for.
EXECUTOR_SCOPES = [
    "esi-mail.send_mail.v1",
    "esi-mail.read_mail.v1",
    "esi-mail.organize_mail.v1",
    # The alliance's contact list, read with the executor corporation's CEO.
    "esi-alliances.read_contacts.v1",
]

# Lets a fleet commander save fleet refits / custom fits in-game so the
# MOTD can link them, and read and set their own contacts so they can give
# temporary standings (a third party in fleet, a blue for an op). Added on
# top of Basic.
FLEET_COMMANDER_SCOPES = [
    "esi-fittings.write_fittings.v1",
    "esi-characters.read_contacts.v1",
    "esi-characters.write_contacts.v1",
]

# What campaigns read per pilot: Faction Warfare LP payout notifications, the
# only per-pilot record that a complex, advantage site or battlefield was
# completed. Readiness checks this alone, not the whole Faction Warfare group.
CAMPAIGN_SCOPES = [
    "esi-characters.read_notifications.v1",
]

# FW stats used to sit in Basic. Moving it here shrinks Basic, so every token
# granted before still satisfies Basic and the groups built on it.
FACTION_WARFARE_SCOPES = [
    "esi-characters.read_fw_stats.v1",
    # Moved from Basic (2026-12). Sell LP fills in the pilot's LP with it.
    "esi-characters.read_loyalty.v1",
    *CAMPAIGN_SCOPES,
]

# What the Minmatar Fleet desktop app uses on the pilot's behalf. Optional, on
# by default in the add-character dialog. UI writes happen only on an explicit
# click, one request per click (docs/desktop/ccp-third-party-guidelines.md,
# rules 2 and 14). Nothing here overlaps another group, so scope_group() can
# tell a Desktop token apart.
DESKTOP_SCOPES = [
    # Set destination: route to the fleet, the form-up or staging.
    "esi-ui.write_waypoint.v1",
    # Open a contract, a market item or a pilot's info window in the client.
    "esi-ui.open_window.v1",
    # Where the pilot is, for jumps to the fleet when no game log is readable.
    "esi-location.read_location.v1",
    # The hull they're in, for the doctrine check before joining a fleet.
    "esi-location.read_ship_type.v1",
    # Which characters are logged in, for picking the one to sign up or route.
    "esi-location.read_online.v1",
    # Jump fatigue, for capital pilots deciding whether they can make a fleet.
    "esi-characters.read_fatigue.v1",
]


class TokenType(Enum):
    DIRECTOR = "Director"
    PUBLIC = "Public"
    BASIC = "Basic"
    INDUSTRY = "Industry"
    MARKET = "Market"
    EXECUTOR = "Executor"
    FLEET_COMMANDER = "FleetCommander"
    FACTION_WARFARE = "FactionWarfare"
    DESKTOP = "Desktop"
    # Legacy name for Faction Warfare. Still stored on characters and in
    # campaign links, so it stays parseable and grants the same scopes.
    CAMPAIGN = "Campaign"


# Every character's token should hold these on top of Basic (Public guest
# logins aside). Every add and re-login requests them, and the "Update ESI"
# task (taskboard.rules.collect_update_scopes) asks working tokens without
# them to log in again. Gates still check the token type alone, so older
# tokens without these keep passing. Adding a group here asks everyone.
REQUIRED_SCOPE_GROUPS = [TokenType.FACTION_WARFARE]

# Groups a pilot may switch on in the add-character dialog, on top of Basic.
SELECTABLE_SCOPE_GROUPS = (
    TokenType.FACTION_WARFARE,
    TokenType.INDUSTRY,
    TokenType.MARKET,
    TokenType.DESKTOP,
    TokenType.FLEET_COMMANDER,
    TokenType.DIRECTOR,
)


def parse_scope_groups(value: str | None) -> List[TokenType]:
    """Selectable groups named in a comma-separated list, in order, once each.

    Anything else, Executor included, is dropped rather than refused, so an
    old or edited link still signs the pilot in with what it can.
    """
    groups: List[TokenType] = []
    for name in (value or "").split(","):
        try:
            group = TokenType(name.strip())
        except ValueError:
            continue
        if group in SELECTABLE_SCOPE_GROUPS and group not in groups:
            groups.append(group)
    return groups


def _scopes(token_type: TokenType, basic: list, director: list) -> list:
    match token_type:
        case TokenType.BASIC:
            return list(basic)
        case TokenType.DIRECTOR:
            return basic + director
        case TokenType.INDUSTRY:
            return basic + INDUSTRY_SCOPES
        case TokenType.FLEET_COMMANDER:
            return basic + FLEET_COMMANDER_SCOPES
        case TokenType.FACTION_WARFARE | TokenType.CAMPAIGN:
            return basic + FACTION_WARFARE_SCOPES
        case TokenType.PUBLIC:
            return ["publicData"]
        case TokenType.MARKET:
            return basic + MARKET_SCOPES
        case TokenType.DESKTOP:
            return basic + DESKTOP_SCOPES
        case TokenType.EXECUTOR:
            return basic + director + MARKET_SCOPES + EXECUTOR_SCOPES
        case _:
            return []


def scopes_for(token_type: TokenType):
    """Returns the full list of scopes for the specified token type (Basic + added groups)."""
    # Director and Market share the corporation contract and order scopes.
    return list(
        dict.fromkeys(_scopes(token_type, BASIC_SCOPES, DIRECTOR_SCOPES))
    )


def gated_scopes(token_type: TokenType) -> set[str]:
    """The scopes a gate requires for token_type: all but NOT_GATED_SCOPES.

    A scope another part of the type also lists (corporation contracts in
    Market) stays required.
    """
    basic = [s for s in BASIC_SCOPES if s not in NOT_GATED_SCOPES["Basic"]]
    director = [
        s for s in DIRECTOR_SCOPES if s not in NOT_GATED_SCOPES["Director"]
    ]
    own = NOT_GATED_SCOPES.get(token_type.value, frozenset())
    return set(_scopes(token_type, basic, director)) - own


def scopes_for_groups(groups: List[str]) -> List[str]:
    """Returns the union of scopes for all given scope groups (no order)."""
    if not groups:
        return []
    result = set()
    for name in groups:
        try:
            token_type = TokenType(name)
        except ValueError:
            continue
        scopes = scopes_for(token_type)
        if scopes:
            result.update(scopes)
    return sorted(result)


def scope_group(token: Token) -> str | None:
    """Returns the widest scope group that the token matches"""
    if not token:
        return None

    token_scopes = scope_names(token)

    if "esi-mail.send_mail.v1" in token_scopes:
        return TokenType.EXECUTOR.value
    if "esi-markets.structure_markets.v1" in token_scopes:
        return TokenType.MARKET.value
    if "esi-corporations.read_corporation_membership.v1" in token_scopes:
        return TokenType.DIRECTOR.value
    if "esi-characters.read_blueprints.v1" in token_scopes:
        return TokenType.INDUSTRY.value
    if "esi-fittings.write_fittings.v1" in token_scopes:
        return TokenType.FLEET_COMMANDER.value
    # Faction Warfare is the narrowest group that carries notifications. It is
    # tested last, or a pilot who added it on top of Industry would be
    # relabelled and lose their industry scopes on the next re-auth.
    if "esi-characters.read_notifications.v1" in token_scopes:
        return TokenType.FACTION_WARFARE.value
    # Desktop comes after Faction Warfare for the same reason: new characters
    # get both, and the label should stay the group campaigns look for.
    if "esi-ui.write_waypoint.v1" in token_scopes:
        return TokenType.DESKTOP.value
    if "esi-fleets.read_fleet.v1" in token_scopes:
        return TokenType.BASIC.value

    return TokenType.PUBLIC.value


# Widest first, the order scope_group() tests them in.
LISTED_SCOPE_GROUPS = (
    TokenType.EXECUTOR,
    TokenType.MARKET,
    TokenType.DIRECTOR,
    TokenType.INDUSTRY,
    TokenType.FLEET_COMMANDER,
    TokenType.FACTION_WARFARE,
    TokenType.DESKTOP,
)


def scope_groups(token: Token) -> List[str]:
    """Every scope group the token holds, widest first.

    scope_group()'s label always comes first, so a token missing a scope that
    was added to its group later keeps the label it had. The others are listed
    only when the token has all of their scopes. Basic or Public is the only
    entry when nothing wider matches.
    """
    widest = scope_group(token)
    if widest is None:
        return []
    groups = [widest]
    token_scopes = set(scope_names(token))
    for token_type in LISTED_SCOPE_GROUPS:
        if token_type.value not in groups and gated_scopes(
            token_type
        ).issubset(token_scopes):
            groups.append(token_type.value)
    return groups


def scope_names(token: Token) -> List[str]:
    token_scopes = []
    for scope in token.scopes.all():
        token_scopes.append(scope.name)
    return sorted(token_scopes)


def token_type_str(s) -> str:
    if s is None:
        return ""
    elif isinstance(s, str):
        return s.removeprefix("TokenType.")
    elif isinstance(s, TokenType):
        return str(s.value)
    else:
        return ""


def add_scopes(token_type: TokenType, token: Token):
    for scope_name in scopes_for(token_type):
        scope, _ = Scope.objects.get_or_create(
            name=scope_name,
        )
        token.scopes.add(scope)


def token_satisfies_type(token: Token, token_type: TokenType) -> bool:
    """True when the token includes every gated scope for token_type."""
    if not token:
        return False
    required = gated_scopes(token_type)
    if not required:
        return False
    return required.issubset(set(scope_names(token)))
