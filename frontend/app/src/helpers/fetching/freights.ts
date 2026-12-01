import type { FreightContract, FreightDestinations, FreightQuoteOptions, FreightSystem } from '@dtypes/api.minmatar.org'

import { get_contracts, get_freight_destinations, get_freight_quote_options, get_freight_systems, type FreightQuoteChoices } from '@helpers/api.minmatar.org/freights'
import { get_locations_by_ids } from '@helpers/api.minmatar.org/locations'
import type { ApiToken } from '@helpers/api.minmatar.org/client'

const STATUS_SORT_ORDER: Record<string, number> = {
    outstanding: 0,
    in_progress: 1,
    finished: 2,
}

export function freight_route_label(start: string, end: string): string {
    return `${start} → ${end}`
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
}

/** Amamake, home: the default end when the page isn't told one. */
export const FREIGHT_DEFAULT_DESTINATION_SYSTEM = 30002537

export interface FreightCalculatorEnd {
    system_id:      number | null;
    system_name:    string | null;
    location_id:    number | null;
    destinations:   FreightDestinations | null;
}

export interface FreightCalculatorData {
    systems:    FreightSystem[];
    from:       FreightCalculatorEnd;
    to:         FreightCalculatorEnd;
    /** Corporation service, Urgent and Express for this pilot. */
    options:    FreightQuoteOptions;
}

/**
 * The calculator's Hauling for / Express / Urgent fields, from its query
 * string or posted form (`corporation_id`, `express`, `urgent`).
 */
export function freight_quote_choices(get: (name: string) => unknown): FreightQuoteChoices {
    const corporation_id = parseInt(String(get('corporation_id') ?? '')) || null
    const checked = (name: string) => ['true', 'on', '1'].includes(String(get(name) ?? '').toLowerCase())
    return { corporation_id, express: checked('express'), urgent: checked('urgent') }
}

/** The first station or structure a jump freighter can dock at. */
export function first_open_destination(destinations: FreightDestinations | null): number | null {
    return destinations?.destinations.find((destination) => !destination.blocked)?.location_id ?? null
}

async function calculator_end(system_id: number | null, system_name: string | null, location_id: number | null, token?: ApiToken): Promise<FreightCalculatorEnd> {
    if (!system_id)
        return { system_id: null, system_name: null, location_id: null, destinations: null }
    const destinations = await get_freight_destinations(system_id, token)
    const known = destinations.destinations.some((destination) => destination.location_id === location_id)
    return {
        system_id,
        system_name,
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
        const [location] = await get_locations_by_ids([to_location_id])
        if (location) {
            to_system = location.solar_system_id
            to_system_name = bank_name(to_system) ?? location.solar_system_name
        }
    }
    const from_system = in_bank(FREIGHT_DEFAULT_ORIGIN.system_id) ? FREIGHT_DEFAULT_ORIGIN.system_id : null

    const [from, to, options] = await Promise.all([
        calculator_end(from_system, bank_name(from_system), FREIGHT_DEFAULT_ORIGIN.location_id, token),
        calculator_end(to_system, to_system_name, to_location_id, token),
        // Without options the calculator still quotes standard service.
        get_freight_quote_options(token).catch((error) => {
            console.log(error)
            return FREIGHT_NO_OPTIONS
        }),
    ])
    return { systems, from, to, options }
}

export async function fetch_freight_contracts(history: boolean = false, token?: ApiToken): Promise<FreightContract[]> {
    const contracts = await get_contracts(history, token)
    const valid_contracts = contracts.filter(contract => (contract.issuer_id ?? 0) > 0)

    return valid_contracts.sort((a, b) => {
        const status_diff = (STATUS_SORT_ORDER[a.status] ?? 99) - (STATUS_SORT_ORDER[b.status] ?? 99)
        if (status_diff !== 0)
            return status_diff

        const a_date = new Date(a.status === 'finished' ? (a.date_completed ?? a.date_issued) : a.date_issued).getTime()
        const b_date = new Date(b.status === 'finished' ? (b.date_completed ?? b.date_issued) : b.date_issued).getTime()
        return b_date - a_date
    })
}

export function filter_freight_contracts_by_location(
    contracts: FreightContract[],
    location_name: string | null,
): FreightContract[] {
    if (!location_name)
        return contracts

    const needle = location_name.toLowerCase()

    return contracts.filter(contract => {
        const start = contract.start_location_name.toLowerCase()
        const end = contract.end_location_name.toLowerCase()

        return (
            needle.includes(start)
            || needle.includes(end)
            || start.includes(needle)
            || end.includes(needle)
        )
    })
}
