import type {
    InferredSalesMonthlyVolumePage,
    MarketHealth,
    MarketOperatorStatistics,
    RestockContracts,
    RestockCount,
    RestockItems,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT =  `${import.meta.env.API_URL}/api/market`

export async function get_market_health(
    location_id: number,
    options: { days?: number } = { days: 30 },
) {
    const params = new URLSearchParams()
    params.set('location_id', String(location_id))
    if (options.days != null)
        params.set('days', String(options.days))

    const ENDPOINT = `${API_ENDPOINT}/health?${params.toString()}`

    return await api_request<MarketHealth>(ENDPOINT, {
        error: 'Error fetching market health',
    })
}

export async function get_inferred_sales_monthly_types(
    location_id: number,
    year: number,
    month: number,
    options: {
        page?: number
        sort?: string
        sold_class?: string
        q?: string
        access_token?: string | false
    } = {},
): Promise<InferredSalesMonthlyVolumePage> {
    const params = new URLSearchParams()
    params.set('location_id', String(location_id))
    params.set('year', String(year))
    params.set('month', String(month))
    if (options.page != null) params.set('page', String(options.page))
    if (options.sort) params.set('sort', options.sort)
    if (options.sold_class) params.set('sold_class', options.sold_class)
    if (options.q) params.set('q', options.q)

    const ENDPOINT = `${API_ENDPOINT}/inferred-sales/monthly/types?${params.toString()}`

    return await api_request<InferredSalesMonthlyVolumePage>(ENDPOINT, {
        token: options.access_token,
        error: 'Error fetching monthly volume page',
    })
}

export async function get_market_character_statistics() {
    const ENDPOINT = `${API_ENDPOINT}/character-statistics`

    return await api_request<MarketOperatorStatistics[]>(ENDPOINT, {
        error: 'Error fetching market character statistics',
    })
}

/** What to bring to the staging market; `every_item` adds what needs no restock. */
export async function get_restock_items(every_item: boolean = false) {
    const ENDPOINT = `${API_ENDPOINT}/restock/items${every_item ? '?every_item=true' : ''}`

    return await api_request<RestockItems>(ENDPOINT, {
        error: 'Error fetching what to restock',
    })
}

/** The fits nobody has on contract at the staging market. */
export async function get_restock_contracts() {
    const ENDPOINT = `${API_ENDPOINT}/restock/contracts`

    return await api_request<RestockContracts>(ENDPOINT, {
        error: 'Error fetching the fits to put on contract',
    })
}

/** How many items and ships need restocking, for the /market/ card. Gives up quickly: the page waits for it. */
export async function get_restock_count() {
    const ENDPOINT = `${API_ENDPOINT}/restock/count`

    return await api_request<RestockCount>(ENDPOINT, {
        error: 'Error counting what to restock',
        signal: AbortSignal.timeout(1500),
    })
}
