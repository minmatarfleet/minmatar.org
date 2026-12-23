import type {
    BuybackAppraisal,
    BuybackHistory,
    BuybackOnHand,
    BuybackPurchaseFill,
    BuybackPurchaseOrder,
    BuybackSettings,
    BuybackStockStats,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/buyback`

export async function get_buyback_settings() {
    return await api_request<BuybackSettings>(`${API_ENDPOINT}/settings`, {
        error: 'Error fetching buyback settings',
    })
}

export async function get_buyback_stock() {
    return await api_request<BuybackOnHand>(`${API_ENDPOINT}/stock`, {
        error: 'Error fetching buyback stock',
    })
}

export async function get_buyback_stock_stats() {
    return await api_request<BuybackStockStats>(`${API_ENDPOINT}/stock/stats`, {
        error: 'Error fetching buyback stock stats',
    })
}

/** `headers` carries the visitor's address (`forwarded_for`) so the API's per-caller limit counts visitors. */
export async function post_buyback_appraisal(paste: string, headers?: Record<string, string>) {
    return await api_request<BuybackAppraisal>(`${API_ENDPOINT}/appraise`, {
        method: 'POST',
        body: { paste },
        headers,
        error: 'Error appraising buyback paste',
    })
}

export async function post_buyback_stock_fill(
    paste: string,
    source?: string,
    options: {
        access_token?: string | false | null
        character_id?: number | null
        facility_key?: string | null
        use_reprocessing_implants?: boolean
        headers?: Record<string, string>
    } = {},
) {
    return await api_request<BuybackPurchaseFill>(`${API_ENDPOINT}/stock/fill`, {
        method: 'POST',
        token: options.access_token,
        headers: options.headers,
        body: {
            paste,
            source: source ?? null,
            character_id: options.character_id ?? null,
            facility_key: options.facility_key ?? null,
            use_reprocessing_implants: options.use_reprocessing_implants ?? false,
        },
        error: 'Error filling buyback purchase',
    })
}

export async function post_buyback_purchase_order(
    access_token: string,
    paste: string,
    source?: string,
    options: {
        character_id?: number | null
        facility_key?: string | null
        use_reprocessing_implants?: boolean
    } = {},
) {
    return await api_request<BuybackPurchaseOrder>(`${API_ENDPOINT}/stock/orders`, {
        method: 'POST',
        token: access_token,
        body: {
            paste,
            source: source ?? 'stockpile',
            character_id: options.character_id ?? null,
            facility_key: options.facility_key ?? null,
            use_reprocessing_implants: options.use_reprocessing_implants ?? false,
        },
        error: 'Error placing buyback purchase',
    })
}

export async function post_buyback_purchase_order_complete(
    access_token: string,
    order_id: number,
) {
    return await api_request<BuybackPurchaseOrder>(`${API_ENDPOINT}/stock/orders/${order_id}/complete`, {
        method: 'POST',
        token: access_token,
        error: 'Error completing buyback purchase',
    })
}

export async function post_buyback_purchase_order_cancel(
    access_token: string,
    order_id: number,
) {
    return await api_request<BuybackPurchaseOrder>(`${API_ENDPOINT}/stock/orders/${order_id}/cancel`, {
        method: 'POST',
        token: access_token,
        error: 'Error cancelling buyback purchase',
    })
}

/** Signed in, a pilot also gets their own pending purchases, and the buyback team everyone's. */
export async function get_buyback_history(
    params: { kind?: string, limit?: number, offset?: number, order?: number | null },
    access_token?: string | false,
) {
    const query = new URLSearchParams()
    for (const [key, value] of Object.entries(params))
        if (value) query.set(key, String(value))

    return await api_request<BuybackHistory>(`${API_ENDPOINT}/history?${query}`, {
        token: access_token,
        error: 'Error fetching buyback history',
    })
}
