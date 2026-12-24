import type {
    FreightContract,
    FreightContractHistory,
    FreightDestination,
    FreightDestinations,
    FreightQuote,
    FreightPopularRoute,
    FreightQuoteOptions,
    FreightStandardRoute,
    FreightSystem,
} from '@dtypes/api.minmatar.org'

import { get_contracts, get_contracts_history, get_freight_destinations, get_freight_popular_routes, get_freight_quote_options, get_freight_systems, type FreightQuoteChoices, type FreightQuoteResult } from '@helpers/api.minmatar.org/freights'
import { get_locations_by_ids } from '@helpers/api.minmatar.org/locations'
import type { ApiToken } from '@helpers/api.minmatar.org/client'
import { query_string } from '@helpers/string'
import { get_system_security } from '@helpers/sde/map'

export function freight_route_label(start: string, end: string): string {
    return `${start} → ${end}`
}

/** The query of `/partials/freight_route_component` that fills in both ends of a route. */
export function freight_route_query(route: Pick<FreightStandardRoute, 'origin' | 'destination'>): string {
    return query_string({
        from_system: String(route.origin.solar_system_id),
        from_system_name: route.origin.solar_system_name,
        from_location: String(route.origin.location_id),
        to_system: String(route.destination.solar_system_id),
        to_system_name: route.destination.solar_system_name,
        to_location: String(route.destination.location_id),
    })
}

/** When the newest contract last synced, or null when none says. */
export function freight_contracts_updated_at(contracts: Pick<FreightContract, 'updated_at'>[]): Date | null {
    const times = contracts
        .map(({ updated_at }) => updated_at ? new Date(updated_at).getTime() : NaN)
        .filter((time) => !Number.isNaN(time))
    return times.length > 0 ? new Date(Math.max(...times)) : null
}

/** Jita 4-4, where most hauls start. */
export const FREIGHT_DEFAULT_ORIGIN = { system_id: 30000142, location_id: 60003760 }
/** No corporation service or Urgent: what the calculator offers when options fail to load. */
export const FREIGHT_NO_OPTIONS: FreightQuoteOptions = {
    corporations: [],
    can_mark_urgent: false,
    express_fee: 150_000_000,
    express_expiration_days: 1,
    express_days_to_complete: 1,
    quote_disclaimer: '',
}

/** Amamake, home: the default end when the page isn't told one. */
export const FREIGHT_DEFAULT_DESTINATION_SYSTEM = 30002537

export interface FreightCalculatorEnd {
    system_id:      number | null;
    system_name:    string | null;
    /** The system's raw SDE security, shown beside its name. */
    security:       number | null;
    location_id:    number | null;
    destinations:   FreightDestinations | null;
}

/** What a link fills in: `?m3=1200&collateral=280000000`. */
export interface FreightCargo {
    m3?:            number;
    collateral?:    number;
}

export function read_freight_cargo(params: URLSearchParams): FreightCargo {
    const amount = (name: string) => {
        const value = Math.ceil(Number(params.get(name)))
        return Number.isSafeInteger(value) && value > 0 ? value : undefined
    }
    return { m3: amount('m3'), collateral: amount('collateral') }
}

export interface FreightCalculatorData {
    systems:    FreightSystem[];
    from:       FreightCalculatorEnd;
    to:         FreightCalculatorEnd;
    /** Corporation service, Urgent and Express for this pilot. */
    options:    FreightQuoteOptions;
    /** The routes pilots use most, each one click that fills From and To. */
    popular:    FreightPopularRoute[];
}

/**
 * The calculator's Hauling for / Express / Urgent / Discount code fields, from
 * its query string or posted form (`corporation_id`, `express`, `urgent`,
 * `discount_code`).
 */
export function freight_quote_choices(get: (name: string) => unknown): FreightQuoteChoices {
    const corporation_id = parseInt(String(get('corporation_id') ?? '')) || null
    const checked = (name: string) => ['true', 'on', '1'].includes(String(get(name) ?? '').toLowerCase())
    const discount_code = String(get('discount_code') ?? '').trim().toUpperCase().slice(0, 64)
    return { corporation_id, express: checked('express'), urgent: checked('urgent'), ...(discount_code ? { discount_code } : {}) }
}

/** The first station or structure a jump freighter can dock at. */
export function first_open_destination(destinations: FreightDestinations | null): number | null {
    return destinations?.destinations.find((destination) => !destination.blocked)?.location_id ?? null
}

/** Kickout stations the station picker lists before "+ N more". */
export const FREIGHT_KICKOUT_SHOWN = 2

/** Open places the station picker lists before "Choose from N more". */
export const FREIGHT_STATIONS_SHOWN = 5

export interface FreightStationOptions {
    /** Where a jump freighter can dock, in the backend's order (our locations, then the busiest). */
    open:           FreightDestination[];
    /** The open places listed straight away: the first five, plus the picked one. */
    shown:          FreightDestination[];
    /** The other open places, behind "Choose from N more". */
    more:           FreightDestination[];
    /** The first kickout stations, listed last and disabled. */
    kickout:        FreightDestination[];
    /** Kickout stations left out of the list ("+ N more kickout stations"). */
    kickout_more:   number;
}

/**
 * A system's stations as the picker lists them: the first five open ones (and
 * the picked one, wherever it is), the rest behind "Choose from N more", then
 * up to two kickout stations. A list one longer than five shows in full.
 */
export function freight_station_options(destinations: FreightDestinations | null, selected: number | null = null): FreightStationOptions {
    const all = destinations?.destinations ?? []
    const open = all.filter((destination) => !destination.blocked)
    const kickout = all.filter((destination) => destination.blocked)
    const collapse = open.length > FREIGHT_STATIONS_SHOWN + 1
    const shown = collapse
        ? open.filter((destination, index) => index < FREIGHT_STATIONS_SHOWN || destination.location_id === selected)
        : open
    return {
        open,
        shown,
        more: open.filter((destination) => !shown.includes(destination)),
        kickout: kickout.slice(0, FREIGHT_KICKOUT_SHOWN),
        kickout_more: Math.max(0, kickout.length - FREIGHT_KICKOUT_SHOWN),
    }
}

export interface CappedFreightQuote {
    result:     FreightQuoteResult;
    /** The lane's maximum the volume was capped to, or null when it wasn't. */
    capped_m3:  number | null;
}

/**
 * A volume over one load (`too_large`) is quoted at the lane's maximum
 * instead: `quote_at(0)` asks for the maximum, `quote_at(max)` prices it.
 * Anything else, or a failed lookup, keeps the original result.
 */
export async function capped_freight_quote(result: FreightQuoteResult, m3: number | null, quote_at: (m3: number) => Promise<FreightQuoteResult>): Promise<CappedFreightQuote> {
    if (result.error?.code !== 'too_large' || !m3)
        return { result, capped_m3: null }
    try {
        const max_m3 = (await quote_at(0)).quote?.max_m3 ?? null
        if (!max_m3 || max_m3 >= m3)
            return { result, capped_m3: null }
        const capped = await quote_at(max_m3)
        return capped.quote ? { result: capped, capped_m3: max_m3 } : { result, capped_m3: null }
    } catch (error) {
        console.log(error)
        return { result, capped_m3: null }
    }
}

/** Whether a standard route runs between these two stations. */
export function freight_lane_has_standard_route(routes: FreightStandardRoute[], origin_location_id: number, destination_location_id: number): boolean {
    return routes.some((route) => route.origin.location_id === origin_location_id && route.destination.location_id === destination_location_id)
}

/**
 * A freeform lane only takes full loads: the volume field is locked to the
 * jump freighter's hold. A lane with a standard route stays free even when
 * freeform priced this load, so the pilot can still change the volume.
 */
export function freight_volume_locked(quote: FreightQuote | null, routes: FreightStandardRoute[]): boolean {
    if (!quote || quote.kind !== 'freeform')
        return false
    return !freight_lane_has_standard_route(routes, quote.origin.location_id, quote.destination.location_id)
}

export interface FreightMinimum {
    /** The volume the minimum fee pays for: every load under it costs the same. */
    minimum_m3: number;
    /** How much more fits for the same fee, up to one full load. */
    add_m3:     number;
}

/** A standard route's minimum fee, when the haul is under it; null when it isn't. */
export function freight_minimum(quote: FreightQuote): FreightMinimum | null {
    const { min_fee } = quote.breakdown
    if (quote.kind !== 'core' || min_fee <= 0 || quote.isk_per_m3 <= 0 || quote.m3 * quote.isk_per_m3 >= min_fee)
        return null
    const minimum_m3 = Math.ceil(min_fee / quote.isk_per_m3)
    const room = Math.min(minimum_m3, quote.max_m3 ?? minimum_m3)
    return { minimum_m3, add_m3: Math.max(0, Math.ceil(room - quote.m3)) }
}

/** The checkout field a quote error is shown at. */
export type FreightErrorField = 'route' | 'to' | 'm3' | 'collateral' | 'addons'

const FREIGHT_ERROR_FIELDS: Record<string, FreightErrorField> = {
    same_system:                'to',
    no_path:                    'to',
    too_large:                  'm3',
    invalid_volume:             'm3',
    collateral_over_cap:        'collateral',
    invalid_collateral:         'collateral',
    not_service_corporation:    'addons',
    urgent_not_allowed:         'addons',
}

/** Where the checkout shows a quote error: at the field that caused it, else under the route. */
export function freight_error_field(code: string): FreightErrorField {
    return FREIGHT_ERROR_FIELDS[code] ?? 'route'
}

/** The quote error codes the checkout has words for; others show the backend's detail. */
export const FREIGHT_QUOTE_ERROR_CODES = [
    'unknown_location', 'same_system', 'system_not_served', 'station_blocked', 'too_large', 'collateral_over_cap', 'no_path',
    'not_service_corporation', 'urgent_not_allowed',
] as const

export interface FreightSaving {
    key:        'pushx' | 'blackfrog';
    amount:     number;
    /** Percent of the other service's price, rounded. */
    pct:        number;
}

/**
 * "Cheaper than PushX" and "Cheaper than Black Frog": only when the settings show
 * savings, the estimate exists and it is dearer than our reward.
 */
export function freight_savings(quote: FreightQuote): FreightSaving[] {
    if (!quote.show_savings)
        return []
    const estimates: [FreightSaving['key'], number | null][] = [
        ['pushx', quote.pushx_estimate],
        ['blackfrog', quote.blackfrog_estimate],
    ]
    return estimates.flatMap(([key, estimate]) => {
        if (estimate == null || estimate <= quote.reward)
            return []
        const amount = estimate - quote.reward
        return [{ key, amount, pct: Math.round(amount / estimate * 100) }]
    })
}

export interface FreightStandardRouteGroup {
    group:          'from' | 'into';
    /** The From system the group leaves, or the To system it reaches. */
    system_name:    string;
    routes:         FreightStandardRoute[];
}

/** Standard routes as the picker groups them: "From {system}", then "Into {system}". */
export function freight_standard_route_groups(routes: FreightStandardRoute[]): FreightStandardRouteGroup[] {
    const groups: FreightStandardRouteGroup[] = []
    for (const group of ['from', 'into'] as const) {
        const members = routes.filter((route) => (route.group === 'into' ? 'into' : 'from') === group)
        if (members.length === 0)
            continue
        const place = group === 'from' ? members[0].origin : members[0].destination
        groups.push({ group, system_name: place.solar_system_name || place.name, routes: members })
    }
    return groups
}

export interface FreightSystemGroup {
    kind:       'hubs' | 'region' | 'other';
    /** The region's name; empty for hubs and other regions (the page names those). */
    name:       string;
    systems:    FreightSystem[];
}

/**
 * The supported systems as the "View supported systems" dialog lists them:
 * trade hubs first, then regions by how many systems they have, then the
 * regions with a single system together.
 */
export function freight_system_groups(systems: FreightSystem[]): FreightSystemGroup[] {
    const by_name = (a: FreightSystem, b: FreightSystem) => a.name.localeCompare(b.name)
    const hubs = systems.filter((system) => system.is_hub).sort(by_name)
    const regions = new Map<string, FreightSystem[]>()
    for (const system of systems.filter((system) => !system.is_hub))
        regions.set(system.region_name, [...(regions.get(system.region_name) ?? []), system])
    const sized = [...regions.entries()]
        .map(([name, members]) => ({ name, systems: members.sort(by_name) }))
        .sort((a, b) => b.systems.length - a.systems.length || a.name.localeCompare(b.name))
    const groups: FreightSystemGroup[] = []
    if (hubs.length > 0)
        groups.push({ kind: 'hubs', name: '', systems: hubs })
    groups.push(...sized.filter((region) => region.systems.length > 1).map((region) => ({ kind: 'region' as const, ...region })))
    const other = sized.filter((region) => region.systems.length === 1).flatMap((region) => region.systems).sort(by_name)
    if (other.length > 0)
        groups.push({ kind: 'other', name: '', systems: other })
    return groups
}

/** One end of the checkout: the system, its stations, and the picked one (else the first open one). */
export async function freight_calculator_end(system_id: number | null, system_name: string | null, location_id: number | null, token?: ApiToken): Promise<FreightCalculatorEnd> {
    if (!system_id)
        return { system_id: null, system_name: null, security: null, location_id: null, destinations: null }
    const [destinations, security] = await Promise.all([
        get_freight_destinations(system_id, token),
        get_system_security(system_id).catch(() => null),
    ])
    const known = destinations.destinations.some((destination) => destination.location_id === location_id)
    return {
        system_id,
        system_name,
        security,
        location_id: known ? location_id : first_open_destination(destinations),
        destinations,
    }
}

/**
 * What the calculator opens with: the bank, Jita 4-4 as the start, and the
 * end from `?to=<location_id>` (the structure page's Send freight) or Amamake.
 */
export async function fetch_freight_calculator(token: ApiToken, to_location_id: number | null): Promise<FreightCalculatorData> {
    const systems = await get_freight_systems(token)
    const in_bank = (system_id: number) => systems.some((system) => system.solar_system_id === system_id)
    const bank_name = (system_id: number | null) => systems.find((system) => system.solar_system_id === system_id)?.name ?? null

    let to_system: number | null = in_bank(FREIGHT_DEFAULT_DESTINATION_SYSTEM) ? FREIGHT_DEFAULT_DESTINATION_SYSTEM : null
    let to_system_name: string | null = bank_name(to_system)
    if (to_location_id) {
        const [location] = await get_locations_by_ids([to_location_id], token)
        if (location) {
            to_system = location.solar_system_id
            to_system_name = bank_name(to_system) ?? location.solar_system_name
        }
    }
    const from_system = in_bank(FREIGHT_DEFAULT_ORIGIN.system_id) ? FREIGHT_DEFAULT_ORIGIN.system_id : null

    const [from, to, options, popular] = await Promise.all([
        freight_calculator_end(from_system, bank_name(from_system), FREIGHT_DEFAULT_ORIGIN.location_id, token),
        freight_calculator_end(to_system, to_system_name, to_location_id, token),
        // Without options the calculator still quotes standard service.
        get_freight_quote_options(token).catch((error) => {
            console.log(error)
            return FREIGHT_NO_OPTIONS
        }),
        // A suggestion: the calculator works without it.
        get_freight_popular_routes(token).catch((error) => {
            console.log(error)
            return []
        }),
    ])
    return { systems, from, to, options, popular }
}

/**
 * The open contracts, in the backend's queue order (waiting before in
 * progress, Express and Urgent first, then oldest first) so haulers take
 * contracts from the top.
 */
export async function fetch_freight_contracts(token?: ApiToken): Promise<FreightContract[]> {
    const contracts = await get_contracts(token)
    return contracts.filter(contract => (contract.issuer_id ?? 0) > 0)
}

/** Finished contracts on one page of History. */
export const FREIGHT_HISTORY_PAGE_SIZE = 50

/** What History's search box and pager ask the partial for. The API takes up to 100 characters. */
export function freight_history_params(params: URLSearchParams): { q: string, page: number } {
    return {
        q: (params.get('q') ?? '').trim().slice(0, 100),
        page: Math.max(1, parseInt(params.get('page') ?? '') || 1),
    }
}

/** One page of finished contracts, or the last one when the list has fewer pages than asked for. */
export async function fetch_freight_history(q: string, page: number, token?: ApiToken): Promise<FreightContractHistory & { page: number }> {
    const limit = FREIGHT_HISTORY_PAGE_SIZE
    const history = await get_contracts_history({ q, limit, offset: (page - 1) * limit }, token)
    const last_page = Math.max(1, Math.ceil(history.total / limit))
    if (page <= last_page)
        return { ...history, page }
    return { ...await get_contracts_history({ q, limit, offset: (last_page - 1) * limit }, token), page: last_page }
}

/** An outstanding contract this close to expiring turns red. */
export const FREIGHT_EXPIRES_SOON_MS = 24 * 60 * 60 * 1000
/** And this close, it pulses too. */
export const FREIGHT_EXPIRES_IMMINENT_MS = 6 * 60 * 60 * 1000

export type FreightContractExpiry = 'imminent' | 'soon'

/**
 * How close an outstanding contract is to expiring unaccepted: `imminent`
 * within 6 hours, `soon` within a day, otherwise null. Contracts already
 * taken, already expired or without an expiry date are never flagged.
 */
export function freight_contract_expiry(
    contract: Pick<FreightContract, 'status' | 'date_expired'>,
    now: Date = new Date(),
): FreightContractExpiry | null {
    if (contract.status !== 'outstanding' || !contract.date_expired)
        return null

    const left = new Date(contract.date_expired).getTime() - now.getTime()
    if (Number.isNaN(left) || left <= 0)
        return null
    if (left <= FREIGHT_EXPIRES_IMMINENT_MS)
        return 'imminent'
    if (left <= FREIGHT_EXPIRES_SOON_MS)
        return 'soon'
    return null
}

export function filter_freight_contracts_by_location(
    contracts: FreightContract[],
    location_name: string | null,
): FreightContract[] {
    if (!location_name)
        return contracts

    const needle = location_name.toLowerCase()

    return contracts.filter(contract => {
        // A finished contract has no route for most pilots, so nothing to match.
        return [contract.start_location_name, contract.end_location_name].some((name) =>
            !!name && (needle.includes(name.toLowerCase()) || name.toLowerCase().includes(needle)))
    })
}
