"""Tuning constants for campaign scoring and site inference."""

from __future__ import annotations

from app.covers import SITE_COVERS
from eveonline.killmail_classes import SMALL_GANG_MAX_ATTACKERS

# Paths under /api/campaigns that a campaign slug would otherwise shadow.
RESERVED_SLUGS = frozenset(
    {"entities", "overlay", "payout-codes", "new", "event-codes"}
)

# --- Battle size tiers --------------------------------------------------------
# By the ISK our side destroyed, smallest first: (tier, at least this ISK).
# The Battles tab's Size filter keeps a tier and the ones above it; "large"
# and up carry the MAJOR tag.
BATTLE_SIZE_TIERS: tuple[tuple[str, int], ...] = (
    ("small", 0),
    ("medium", 1_000_000_000),
    ("large", 10_000_000_000),
    ("huge", 50_000_000_000),
)


def battle_size(isk_ours: int) -> str:
    """The tier of a battle with ``isk_ours`` destroyed by our side."""
    found = BATTLE_SIZE_TIERS[0][0]
    for tier, floor in BATTLE_SIZE_TIERS:
        if isk_ours >= floor:
            found = tier
    return found


# --- Complex LP base tiers -------------------------------------------------
# Base LP by complex class before the system multiplier, contested factor and
# insurgency suppression are applied. Several classes collide on the same
# base, which is why inference reports a candidate set rather than one name.
COMPLEX_BASE_TIERS: dict[int, tuple[str, ...]] = {
    10_000: ("Scout NVY-1",),
    12_500: ("Scout NVY-5",),
    15_000: ("Small NVY-1",),
    17_500: ("Small ADV-1",),
    18_750: ("Small NVY-5",),
    20_000: ("Small ADV-5", "Medium NVY-1"),
    25_000: ("Medium NVY-5", "Medium ADV-1", "Large NVY-1", "Large ADV-1"),
    30_000: ("Medium ADV-5", "Large NVY-5", "Large ADV-5", "Open"),
    45_000: ("FRF ELT-5",),
}

# Operational state multiplier on complex LP.
OPERATIONAL_STATE_MULTIPLIER = {
    "frontline": 1.5,
    "command_operations": 1.0,
    "rearguard": 0.01,
    "unknown": 1.0,
}

# Insurgency suppression stages 2-5 raise FW LP payouts.
SUPPRESSION_MULTIPLIER = {0: 1.0, 1: 1.0, 2: 1.05, 3: 1.10, 4: 1.15, 5: 1.20}

# How close an implied base has to sit to a tier to be accepted, as a ratio.
TIER_TOLERANCE = 0.04

# Flat LP amounts that identify an advantage site family member.
ADVANTAGE_SITE_LP = 10_000
SUPPLY_CACHE_LP = 15_000

# Structure type slug → ESI type id. Same catalog as EveStructureTimer.type
# choices and frontend get_structure_id(); do not invent a second list.
STRUCTURE_TYPE_IDS: dict[str, int] = {
    "astrahus": 35832,
    "fortizar": 35833,
    "keepstar": 35834,
    "raitaru": 35825,
    "azbel": 35826,
    "sotiyo": 35827,
    "athanor": 35835,
    "tatara": 35836,
    "tenebrex_cyno_jammer": 37534,
    "pharolux_cyno_beacon": 35840,
    "ansiblex_jump_gate": 35841,
    "orbital_skyhook": 81080,
    "metenox_moon_drill": 81826,
    "mercenary_den": 85230,
    "player_owned_customs_office": 2233,
    "player_owned_starbase": 20059,
}

STRUCTURE_TYPE_BY_ID: dict[int, str] = {
    type_id: slug for slug, type_id in STRUCTURE_TYPE_IDS.items()
}

# Faction variant type id -> the hull it is built on. A 'Draccous' Fortizar
# is a Fortizar with a different look and bonuses.
FACTION_HULLS: dict[int, int] = {
    47512: 35833,  # 'Moreau' Fortizar
    47513: 35833,  # 'Draccous' Fortizar
    47514: 35833,  # 'Horizon' Fortizar
    47515: 35833,  # 'Marginis' Fortizar
    47516: 35833,  # 'Prometheus' Fortizar
    40340: 35834,  # Upwell Palatine Keepstar
}


# Every control tower (SDE group 365 "Control Tower": each race and faction,
# small, medium and large) is a starbase, filed under the one starbase type.
CONTROL_TOWER_TYPE_IDS: frozenset[int] = frozenset(
    {
        4361,
        12235,
        12236,
        16213,
        16214,
        16286,
        20059,
        20060,
        20061,
        20062,
        20063,
        20064,
        20065,
        20066,
        27530,
        27532,
        27533,
        27535,
        27536,
        27538,
        27539,
        27540,
        27589,
        27591,
        27592,
        27594,
        27595,
        27597,
        27598,
        27600,
        27601,
        27603,
        27604,
        27606,
        27607,
        27609,
        27610,
        27612,
        27780,
        27782,
        27784,
        27786,
        27788,
        27790,
    }
)


def hull_type_id(type_id: int | None) -> int | None:
    """The hull a structure type is built on: 47513 -> 35833 (Fortizar),
    and any control tower -> the starbase type."""
    if type_id in CONTROL_TOWER_TYPE_IDS:
        return STRUCTURE_TYPE_IDS["player_owned_starbase"]
    return FACTION_HULLS.get(type_id, type_id)


# --- Event codes -----------------------------------------------------------
# Seeded from a live pull on BearThatCares, 18 Sep YC128, then revised against
# the October YC128 campaign. The wording is rendered client-side from the
# code, so a code is only confirmed once live payouts leave no doubt what it
# is. Unconfirmed codes are stored and shown but never scored.
EVENT_CODE_SEED: list[dict] = [
    {
        "event_code": 371,
        "site_kind": "complex",
        "label": "Complex capture (legacy)",
        "amount_rule": "base by class x system x contested x suppression / pilots inside",
        "confirmed": True,
        "notes": (
            "September captures in Dal, small LP amounts (about 30 to 300). "
            "October payouts with a site id moved to 359 and 373."
        ),
    },
    {
        "event_code": 516,
        "site_kind": "advantage_site",
        "label": "Advantage site",
        "amount_rule": "10,000 flat (RP/beacon/outpost); 15,000 supply cache; other amounts shown, not scored",
        "confirmed": True,
        "notes": (
            "No itemRefID on any of these. September was almost all 10,000 LP "
            "with one 15,000. October also has shares (7,500, 5,000, 8,333), "
            "which stay in this family for display but are not scored. "
            "Rendezvous Point, beacon and outpost may share the code, so it "
            "is confirmed as the family, not as one of them."
        ),
    },
    {
        "event_code": 359,
        "site_kind": "complex",
        "label": "Complex capture",
        "amount_rule": "base by class x system x contested x suppression / pilots inside",
        "confirmed": True,
        "notes": (
            "September saw a single 52,500 LP payout and left the code "
            "unconfirmed. October has hundreds, every one carrying an "
            "itemRefID, with LP on the complex tiers (11,250, 22,500, "
            "26,250, 37,500, 45,000, 52,500). Confirmed against the Aldodan "
            "campaign, 16 Oct YC128."
        ),
    },
    {
        "event_code": 373,
        "site_kind": "complex",
        "label": "Complex capture",
        "amount_rule": "base by class x system x contested x suppression / pilots inside",
        "confirmed": True,
        "notes": (
            "Same shape as 359: an itemRefID on every payout and the same "
            "complex-tier amounts. Confirmed with 359."
        ),
    },
    {
        "event_code": 367,
        "site_kind": "kill",
        "label": "Kill payout",
        "amount_rule": "itemRefID is the killmail id",
        "confirmed": True,
        "notes": "Doubles as the independent check that we caught a kill.",
    },
]

# How much advantage one completed site is worth, as
# (ours generated, theirs removed) percentage points. Keyed by SiteKind.
# The 10,000 LP family is credited as a Rendezvous Point, the common case,
# until the event codes are calibrated well enough to tell them apart.
ADVANTAGE_DELTA_BY_SITE_KIND = {
    "rendezvous_point": (2.0, 0.0),
    "propaganda_beacon": (2.0, 0.0),
    "advantage_site": (2.0, 0.0),
    "listening_outpost": (0.0, 2.0),
    "supply_cache": (0.0, 2.0),
    "battlefield": (15.0, 0.0),
}


# --- Scoring ---------------------------------------------------------------
DEFAULT_SCORING: dict = {
    "kill_base": 10,
    "kill_scale_cap": 5,  # points scale with min(1, cap / enlisted on mail)
    "final_blow_bonus": 5,
    "solo_bonus": 10,
    "fleet_kill_bonus": 5,
    "gang_kill_bonus": 5,
    # Enlisted pilots on the mail (2..max), not every attacker; tunable per
    # campaign, defaulting to the alliance-wide small-gang size.
    "gang_size_max": SMALL_GANG_MAX_ATTACKERS,
    "loss_penalty": -3,
    "loss_penalty_in_fleet": -1,
    "isk_per_point": 10_000_000,
    "isk_points_cap_per_kill": 25,
    "complex_base": 15,
    "primary_system_bonus": 10,
    "advantage_site": 40,
    "supply_cache": 50,
    "battlefield": 60,
    "site_soft_cap": 8,  # sites per pilot per day at full value
    "advantage_reading": 5,
    "fleet_attended": 15,
    "fleet_attended_primary": 30,
    "standing_fleet_day": 15,
    "fleet_led": 40,
    "gang_led": 20,
    "active_day": 5,
    "off_peak_multiplier": 1.25,
    "off_peak_hours": list(range(3, 14)),
    "contribution_mix_bonus": 0.20,
    "order_full_set": 50,
}

# Points added on top of complex_base, by base LP tier.
COMPLEX_TIER_POINTS = {
    10_000: 10,
    12_500: 12,
    15_000: 15,
    17_500: 18,
    18_750: 18,
    20_000: 20,
    25_000: 25,
    30_000: 30,
    45_000: 45,
}

# --- Orders ----------------------------------------------------------------
DEFAULT_ORDER_POINTS = {
    "fleet": 15,
    "standing_fleet": 20,
    "kill": 20,
    "gang_kill": 30,
    "gang": 30,
    "plex": 40,
    "advantage_site": 40,
    "supply_cache": 50,
    "advantage_generated": 60,
    "advantage_report": 15,
    "first_kill": 10,
    "first_plex": 40,
    "weekly_active": 100,
}

# --- Weekly plan -----------------------------------------------------------
MOMENTUM_FACTOR = 1.2
MOMENTUM_BEST_WEEK_CAP = 1.5
MIN_WEEKLY_VP_TARGET = 3_000

# Structures a strategic campaign asks scouts to find and report each week
# (per theater system). Operators can nudge after propose_week.
DEFAULT_STRUCTURES_REPORTED_TARGET = 2.0
DEFENSIVE_PLEX_CONTEST_THRESHOLD = 10.0
ADVANTAGE_READING_STALE_MINUTES = 180
ADVANTAGE_READING_HIDE_MINUTES = 720

# --- Awards ----------------------------------------------------------------
# (code, label, the CampaignParticipantDay column it is decided on)
WEEKLY_AWARDS = [
    ("top_gun", "Top Gun", "kills"),
    ("plex_marathon", "Plex Marathon", "complexes"),
    ("pathfinder", "Pathfinder", "advantage_generated"),
    ("gang_of_the_week", "Gang of the Week", "gang_kills"),
    ("iron_wall", "Iron Wall", "fleets_attended"),
    ("saboteur", "Saboteur", "enemy_advantage_removed"),
]

# (code, label, the CampaignParticipantStat column it is decided on)
CAMPAIGN_AWARDS = [
    ("warlord", "Warlord", "points"),
    ("closer", "Closer", "complexes"),
    ("ever_present", "Ever Present", "active_days"),
]

# Curated cover art (app.covers). Empty = kind fallback on the campaign card
# (strategic → Auga, FW → warzone card).
CAMPAIGN_COVER_CHOICES: list[tuple[str, str]] = [
    ("", "Default (by campaign kind)"),
    *SITE_COVERS,
]

CAMPAIGN_COVER_PATHS = frozenset(
    choice[0] for choice in CAMPAIGN_COVER_CHOICES if choice[0]
)
