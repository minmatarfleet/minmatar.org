import type {
    FreightContract,
    FreightContractHistory,
    FreightContractsStats,
    FreightDestinations,
    FreightQuote,
    FreightQuoteError,
    FreightQuoteOptions,
    FreightPopularRoute,
    FreightStandardRoute,
    FreightSystem,
    SpaceTruckerStatistics,
    FreightDiscountQuoteRequest,
} from '@dtypes/api.minmatar.org'
import { api_request, api_response, type ApiToken } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/freight`

export async function get_contracts(token?: ApiToken) {
    return await api_request<FreightContract[]>(`${API_ENDPOINT}/contracts`, {
        token,
        error: 'Error fetching freight contracts',
    })
}

/** One page of finished contracts, newest delivery first; `q` searches all of them. */
export async function get_contracts_history({ q, limit, offset }: { q: string, limit: number, offset: number }, token?: ApiToken) {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset), ...(q ? { q } : {}) })
    return await api_request<FreightContractHistory>(`${API_ENDPOINT}/contracts/history?${params}`, {
        token,
        error: 'Error fetching freight contracts',
    })
}

export async function get_contracts_stats(token?: ApiToken) {
    return await api_request<FreightContractsStats>(`${API_ENDPOINT}/contracts/stats`, {
        token,
        error: 'Error fetching freight contracts stats',
    })
}

export async function get_characters_statistics(token?: ApiToken) {
    return await api_request<SpaceTruckerStatistics[]>(`${API_ENDPOINT}/character-statistics`, {
        token,
        error: 'Error fetching freight contracts',
    })
}

export function freight_contracts_history_csv_url(): string {
    return '/api/freight/contracts/history.csv'
}

/** The systems freight delivers to: any pair can be quoted. */
export async function get_freight_systems(token?: ApiToken) {
    return await api_request<FreightSystem[]>(`${API_ENDPOINT}/systems`, {
        token,
        error: 'Error fetching freight systems',
    })
}

/** Structures and NPC stations in a system, blocked station models flagged. */
export async function get_freight_destinations(system_id: number, token?: ApiToken) {
    const params = new URLSearchParams({ system_id: String(system_id) })
    return await api_request<FreightDestinations>(`${API_ENDPOINT}/destinations?${params}`, {
        token,
        error: 'Error fetching freight destinations',
    })
}

/**
 * Standard routes leaving the From system or reaching the To system, to fill
 * both ends in one pick. `group` says which: "from" or "into".
 */
export async function get_freight_standard_routes(origin_system_id: number | null, destination_system_id: number | null, token?: ApiToken) {
    const params = new URLSearchParams()
    if (origin_system_id)
        params.set('origin_system_id', String(origin_system_id))
    if (destination_system_id)
        params.set('destination_system_id', String(destination_system_id))
    return await api_request<FreightStandardRoute[]>(`${API_ENDPOINT}/standard-routes?${params}`, {
        token,
        error: 'Error fetching freight standard routes',
    })
}

/**
 * The routes with the most finished contracts in the last 90 days, busiest
 * first, each between two stops the calculator can price.
 */
export async function get_freight_popular_routes(token?: ApiToken) {
    return await api_request<FreightPopularRoute[]>(`${API_ENDPOINT}/popular-routes`, {
        token,
        error: 'Error fetching popular freight routes',
    })
}

export type FreightQuoteResult = { quote: FreightQuote, error?: undefined } | { quote?: undefined, error: FreightQuoteError }

/**
 * What the pilot picked beside the haul: corporation service, Express,
 * Urgent. The quote's query parameters, not an API schema.
 */
export type FreightQuoteChoices = {
    corporation_id?:    number | null;
    express?:           boolean;
    urgent?:            boolean;
    discount_code?:     string;
}

/** The alliance logistics corporations this pilot runs, Urgent access (fleet commanders) and the Express terms. */
export async function get_freight_quote_options(token?: ApiToken) {
    return await api_request<FreightQuoteOptions>(`${API_ENDPOINT}/quote-options`, {
        token,
        error: 'Error fetching freight quote options',
    })
}

/**
 * Price a haul. Corporation service is at cost; standard service pays the
 * cheaper of the lane's core route and freeform. A haul we can't quote comes
 * back as `error` with a stable `code`, not a throw.
 */
export async function get_freight_quote(
    origin_location_id: number,
    destination_location_id: number,
    m3: number,
    collateral: number,
    token?: ApiToken,
    choices: FreightQuoteChoices = {},
    headers?: Record<string, string>,
): Promise<FreightQuoteResult> {
    const params = new URLSearchParams({
        origin_location_id: String(origin_location_id),
        destination_location_id: String(destination_location_id),
        m3: String(m3),
        collateral: String(collateral),
    })
    if (choices.corporation_id)
        params.set('corporation_id', String(choices.corporation_id))
    if (choices.express)
        params.set('express', 'true')
    if (choices.urgent)
        params.set('urgent', 'true')
    if (choices.discount_code)
        params.set('discount_code', choices.discount_code)
    const response = await api_response(`${API_ENDPOINT}/quote?${params}`, {
        token,
        headers,
        allow: [400],
        error: 'Error fetching freight quote',
    })
    if (response.status === 400)
        return { error: await response.json() as FreightQuoteError }
    return { quote: await response.json() as FreightQuote }
}

/** Log a quote taken with a discount code (the pilot opened the contract instructions). */
export async function record_freight_discount_quote(payload: FreightDiscountQuoteRequest, token?: ApiToken, headers?: Record<string, string>) {
    await api_response(`${API_ENDPOINT}/discount-quotes`, {
        method: 'POST',
        token,
        body: payload,
        headers,
        error: 'Error logging the discounted quote',
    })
}
