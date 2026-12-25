/** Market seeding: what to bring to a market, who brings it, and what sold there. */
import type {
    SeedingFitDetail,
    SeedingFits,
    SeedingItemDetail,
    SeedingItems,
    SeedingMarket,
    SeedingMarketKey,
    SeedingOrder,
    SeedingOrderBody,
    SeedingOrderPatch,
    SeedingOrderSaved,
    SeedingQuote,
    SeedingQuoteBody,
    SeedingReport,
} from '@dtypes/api.minmatar.org'
import { api_request, api_response } from '@helpers/api.minmatar.org/client'
import { query_string } from '@helpers/string'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/market/seeding`

/** Signed out, only the home market answers. */
const optional_token = (access_token: string | false) => (access_token ? { token: access_token } : {})

/** Home, and the deployment for a pilot who may know of it. Gives up quickly: the page waits for it. */
export const get_seeding_markets = (access_token: string | false) =>
    api_request<SeedingMarket[]>(`${API_ENDPOINT}/markets`, {
        ...optional_token(access_token),
        error: 'Error fetching the markets',
        signal: AbortSignal.timeout(1500),
    })

/** `item` puts one more type on the list when our fits don't use it. */
export const get_seeding_items = (access_token: string | false, market: SeedingMarketKey, item: number = 0) =>
    api_request<SeedingItems>(`${API_ENDPOINT}/items?${query_string({ market, ...(item ? { item } : {}) })}`, {
        ...optional_token(access_token),
        error: 'Error fetching what to bring',
    })

export const get_seeding_item = (access_token: string | false, market: SeedingMarketKey, type_id: number) =>
    api_request<SeedingItemDetail>(`${API_ENDPOINT}/items/${type_id}?${query_string({ market })}`, {
        ...optional_token(access_token),
        error: 'Error fetching the item',
    })

export const get_seeding_fits = (access_token: string | false, market: SeedingMarketKey) =>
    api_request<SeedingFits>(`${API_ENDPOINT}/fits?${query_string({ market })}`, {
        ...optional_token(access_token),
        error: 'Error fetching the fits',
    })

export const get_seeding_fit = (access_token: string | false, market: SeedingMarketKey, fitting_id: number) =>
    api_request<SeedingFitDetail>(`${API_ENDPOINT}/fits/${fitting_id}?${query_string({ market })}`, {
        ...optional_token(access_token),
        error: 'Error fetching the fit',
    })

export const get_seeding_report = (access_token: string | false, market: SeedingMarketKey) =>
    api_request<SeedingReport>(`${API_ENDPOINT}/report?${query_string({ market })}`, {
        ...optional_token(access_token),
        error: 'Error fetching the market report',
    })

/** Null when the viewer can't make seeding orders (signed out, or not in the alliance). */
export const get_seeding_orders = (access_token: string, market: SeedingMarketKey) =>
    api_request<SeedingOrder[]>(`${API_ENDPOINT}/orders?${query_string({ market })}`, {
        token: access_token,
        allow: [401, 403],
        error: 'Error fetching the seeding orders',
    })

export const quote_seeding_order = (access_token: string, body: SeedingQuoteBody) =>
    api_request<SeedingQuote>(`${API_ENDPOINT}/quote`, {
        method: 'POST',
        token: access_token,
        body,
        error: 'Error pricing the seeding order',
    })

export const save_seeding_order = (access_token: string, body: SeedingOrderBody) =>
    api_request<SeedingOrderSaved>(`${API_ENDPOINT}/orders`, {
        method: 'POST',
        token: access_token,
        body,
        error: 'Error saving the seeding order',
    })

export const patch_seeding_order = (access_token: string, order_id: number, body: SeedingOrderPatch) =>
    api_response(`${API_ENDPOINT}/orders/${order_id}`, {
        method: 'PATCH',
        token: access_token,
        body,
        error: 'Error changing the seeding order',
    })
