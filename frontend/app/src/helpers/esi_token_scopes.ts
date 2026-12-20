/** Mirrors backend/eveonline/scopes.py for UI tooltips. */

export const BASIC_SCOPES = [
    'esi-corporations.read_structures.v1',
    'esi-fleets.read_fleet.v1',
    'esi-fleets.write_fleet.v1',
    'esi-assets.read_assets.v1',
    'esi-skills.read_skills.v1',
    'esi-skills.read_skillqueue.v1',
    'esi-killmails.read_killmails.v1',
    'esi-clones.read_clones.v1',
    'esi-clones.read_implants.v1',
    'esi-search.search_structures.v1',
    'esi-characters.read_corporation_roles.v1',
    'esi-characters.read_titles.v1',
    'esi-characters.read_medals.v1',
    'esi-characters.read_standings.v1',
    'esi-characters.read_freelance_jobs.v1',
    'esi-fittings.read_fittings.v1',
    'esi-universe.read_structures.v1',
    'esi-wallet.read_character_wallet.v1',
    'esi-access.read_lists.v1',
    'esi-activities.read_character.v1',
    'esi-structures.read_character.v1',
    'esi-contracts.read_character_contracts.v1',
    'esi-markets.read_character_orders.v1',
] as const

export const DIRECTOR_SCOPES = [
    'esi-characters.read_notifications.v1',
    'esi-corporations.read_corporation_membership.v1',
    'esi-corporations.read_blueprints.v1',
    'esi-corporations.read_contacts.v1',
    'esi-corporations.read_container_logs.v1',
    'esi-corporations.read_divisions.v1',
    'esi-corporations.read_facilities.v1',
    'esi-corporations.read_fw_stats.v1',
    'esi-corporations.read_medals.v1',
    'esi-corporations.read_projects.v1',
    'esi-corporations.read_standings.v1',
    'esi-corporations.read_starbases.v1',
    'esi-corporations.read_titles.v1',
    'esi-corporations.track_members.v1',
    'esi-assets.read_corporation_assets.v1',
    'esi-killmails.read_corporation_killmails.v1',
    'esi-planets.read_customs_offices.v1',
    'esi-wallet.read_corporation_wallets.v1',
    'esi-contracts.read_corporation_contracts.v1',
    'esi-corporations.read_freelance_jobs.v1',
    'esi-industry.read_corporation_jobs.v1',
    'esi-industry.read_corporation_mining.v1',
    'esi-markets.read_corporation_orders.v1',
    'esi-structures.read_corporation.v1',
] as const

export const INDUSTRY_SCOPES = [
    'esi-characters.read_blueprints.v1',
    'esi-characters.read_agents_research.v1',
    'esi-planets.manage_planets.v1',
    'esi-planets.read_customs_offices.v1',
    'esi-industry.read_character_jobs.v1',
    'esi-industry.read_character_mining.v1',
    'esi-industry.read_corporation_jobs.v1',
    'esi-industry.read_corporation_mining.v1',
] as const

export const MARKET_SCOPES = [
    'esi-contracts.read_corporation_contracts.v1',
    'esi-markets.read_corporation_orders.v1',
    'esi-markets.structure_markets.v1',
] as const

/** Mirrors backend FLEET_COMMANDER_SCOPES. */
export const FLEET_COMMANDER_SCOPES = [
    'esi-fittings.write_fittings.v1',
    'esi-characters.read_contacts.v1',
    'esi-characters.write_contacts.v1',
] as const

/** Mirrors backend DESKTOP_SCOPES. Optional, on by default for new characters. */
export const DESKTOP_SCOPES = [
    'esi-ui.write_waypoint.v1',
    'esi-ui.open_window.v1',
    'esi-location.read_location.v1',
    'esi-location.read_ship_type.v1',
    'esi-location.read_online.v1',
    'esi-characters.read_fatigue.v1',
] as const

const EXECUTOR_SCOPES = [
    'esi-mail.send_mail.v1',
    'esi-mail.read_mail.v1',
    'esi-mail.organize_mail.v1',
    'esi-alliances.read_contacts.v1',
] as const

/** Mirrors backend FACTION_WARFARE_SCOPES. Requested for every new character. */
export const FACTION_WARFARE_SCOPES = [
    'esi-characters.read_fw_stats.v1',
    'esi-characters.read_loyalty.v1',
    'esi-characters.read_notifications.v1',
] as const

const TOKEN_SCOPES: Record<string, readonly string[]> = {
    Basic: BASIC_SCOPES,
    Director: [...BASIC_SCOPES, ...DIRECTOR_SCOPES],
    Industry: [...BASIC_SCOPES, ...INDUSTRY_SCOPES],
    Market: [...BASIC_SCOPES, ...MARKET_SCOPES],
    // Director and Market share the corporation contract and order scopes.
    Executor: [
        ...new Set([
            ...BASIC_SCOPES,
            ...DIRECTOR_SCOPES,
            ...MARKET_SCOPES,
            ...EXECUTOR_SCOPES,
        ]),
    ],
    FleetCommander: [...BASIC_SCOPES, ...FLEET_COMMANDER_SCOPES],
    FactionWarfare: [...BASIC_SCOPES, ...FACTION_WARFARE_SCOPES],
    Desktop: [...BASIC_SCOPES, ...DESKTOP_SCOPES],
    Campaign: [...BASIC_SCOPES, ...FACTION_WARFARE_SCOPES],
    Public: ['publicData'],
}

/**
 * Scopes required by `token_type` that are beyond the standard Basic set.
 * Empty when the type is Basic/unknown or has no elevated scopes.
 */
export function elevated_scopes_for_token_type(
    token_type: string | null | undefined,
): string[] {
    const key = (token_type ?? '').trim()
    if (!key || key === 'Basic') return []

    const scopes = TOKEN_SCOPES[key]
    if (!scopes) return []

    const basic = new Set<string>(BASIC_SCOPES)
    return scopes.filter((scope) => !basic.has(scope))
}
