import type {
    FreightAddSystemsResult,
    FreightBlockedStationType,
    FreightChangeLogPage,
    FreightDiscountCode,
    FreightDiscountCodeCreate,
    FreightDiscountCodeDetail,
    FreightDiscountCodePatch,
    FreightManageRoute,
    FreightManageSystem,
    FreightPricingPatch,
    FreightPricingPreview,
    FreightPricingSettings,
    FreightManageRoutes,
    FreightRouteCreate,
    FreightRoutePatch,
    FreightServiceCorporation,
    FreightServiceSettings,
    FreightServiceSettingsPatch,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'
import type { FreightRouteQuote } from '@dtypes/api.minmatar.org'
import type { FreightPricingInput } from '@helpers/market_settings'
import { query_string } from '@helpers/string'

const MANAGE_ENDPOINT = `${import.meta.env.API_URL}/api/freight/manage`
const API_ENDPOINT = `${MANAGE_ENDPOINT}/routes`

/** Every route, retired ones included, or null when the user may not edit them. */
export async function get_freight_manage_routes(access_token: string) {
    return await api_request<FreightManageRoutes>(API_ENDPOINT, { token: access_token, allow: [403] })
}

export async function add_freight_route(access_token: string, payload: FreightRouteCreate) {
    return await api_request<FreightManageRoute>(API_ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: payload,
    })
}

export async function patch_freight_route(access_token: string, route_id: number, payload: FreightRoutePatch) {
    return await api_request<FreightManageRoute>(`${API_ENDPOINT}/${route_id}`, {
        method: 'PATCH',
        token: access_token,
        body: payload,
    })
}

/**
 * Remove a route made in error. Only a retired route nobody used: the API
 * answers 409 with the reason otherwise, which `api_request` throws.
 */
export async function delete_freight_route(access_token: string, route_id: number) {
    return await api_request<null>(`${API_ENDPOINT}/${route_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

/** The service settings (corporation, new-route defaults, disclaimer), or null without access. */
export async function get_freight_service_settings(access_token: string) {
    return await api_request<FreightServiceSettings>(`${MANAGE_ENDPOINT}/settings`, { token: access_token, allow: [403] })
}

export async function patch_freight_service_settings(access_token: string, payload: FreightServiceSettingsPatch) {
    return await api_request<FreightServiceSettings>(`${MANAGE_ENDPOINT}/settings`, {
        method: 'PATCH',
        token: access_token,
        body: payload,
    })
}

/** Who changed which route or setting, newest first, or null without access. */
export async function get_freight_change_log(access_token: string, offset: number = 0, limit: number = 50) {
    return await api_request<FreightChangeLogPage>(`${MANAGE_ENDPOINT}/changelog?${query_string({ offset: String(offset), limit: String(limit) })}`, { token: access_token, allow: [403] })
}

/** What the sample haul costs with these (unsaved) pricing values, and whether the XL fee is dead. */
export async function quote_freight_route(access_token: string, payload: FreightPricingInput) {
    return await api_request<FreightRouteQuote>(`${API_ENDPOINT}/quote`, {
        method: 'POST',
        token: access_token,
        body: payload,
    })
}

/** The freeform pricing settings, or null when the user may not edit them. */
export async function get_freight_pricing(access_token: string) {
    return await api_request<FreightPricingSettings>(`${MANAGE_ENDPOINT}/pricing`, { token: access_token, allow: [403] })
}

export async function patch_freight_pricing(access_token: string, payload: FreightPricingPatch) {
    return await api_request<FreightPricingSettings>(`${MANAGE_ENDPOINT}/pricing`, {
        method: 'PATCH',
        token: access_token,
        body: payload,
    })
}

/**
 * A sample freeform haul at the saved pricing, broken down as checkout shows
 * it (Jita → Huola, 3.5B collateral unless another lane is asked for).
 */
export async function get_freight_pricing_preview(
    access_token: string,
    query: { origin_system_id?: number | null, destination_system_id?: number | null, collateral?: number | null } = {},
) {
    const values = Object.fromEntries(
        Object.entries(query).filter(([, value]) => value != null).map(([name, value]) => [name, String(value)]),
    )
    const search = Object.keys(values).length > 0 ? `?${query_string(values)}` : ''
    return await api_request<FreightPricingPreview>(`${MANAGE_ENDPOINT}/pricing/preview${search}`, { token: access_token, allow: [403] })
}

/** The delivery system bank, or null when the user may not edit it. */
export async function get_freight_manage_systems(access_token: string) {
    return await api_request<FreightManageSystem[]>(`${MANAGE_ENDPOINT}/systems`, { token: access_token, allow: [403] })
}

/** Add pasted system names; unknown names come back instead of failing. */
export async function add_freight_systems(access_token: string, names: string[]) {
    return await api_request<FreightAddSystemsResult>(`${MANAGE_ENDPOINT}/systems`, {
        method: 'POST',
        token: access_token,
        body: { names },
    })
}

export async function remove_freight_system(access_token: string, solar_system_id: number) {
    return await api_request<null>(`${MANAGE_ENDPOINT}/systems/${solar_system_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

/** Blocked NPC station models, unblocked ones included, or null without access. */
export async function get_freight_blocked_station_types(access_token: string) {
    return await api_request<FreightBlockedStationType[]>(`${MANAGE_ENDPOINT}/blocked-station-types`, { token: access_token, allow: [403] })
}

export async function block_freight_station_type(access_token: string, name: string, note: string = '') {
    return await api_request<FreightBlockedStationType>(`${MANAGE_ENDPOINT}/blocked-station-types`, {
        method: 'POST',
        token: access_token,
        body: { name, note },
    })
}

export async function unblock_freight_station_type(access_token: string, blocked_id: number) {
    return await api_request<FreightBlockedStationType>(`${MANAGE_ENDPOINT}/blocked-station-types/${blocked_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

/** Corporations hauled at cost (corporation service), or null without access. */
export async function get_freight_service_corporations(access_token: string) {
    return await api_request<FreightServiceCorporation[]>(`${MANAGE_ENDPOINT}/service-corporations`, { token: access_token, allow: [403] })
}

/** Add a corporation by name or ticker; null when no corporation matches. */
export async function add_freight_service_corporation(access_token: string, name: string) {
    return await api_request<FreightServiceCorporation>(`${MANAGE_ENDPOINT}/service-corporations`, {
        method: 'POST',
        token: access_token,
        body: { name },
        allow: [404],
    })
}

export async function remove_freight_service_corporation(access_token: string, corporation_id: number) {
    return await api_request<null>(`${MANAGE_ENDPOINT}/service-corporations/${corporation_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

const DISCOUNT_CODES_ENDPOINT = `${MANAGE_ENDPOINT}/discount-codes`

/** Every discount code, newest first, or null when the user may not manage them. */
export async function get_freight_discount_codes(access_token: string) {
    return await api_request<FreightDiscountCode[]>(DISCOUNT_CODES_ENDPOINT, { token: access_token, allow: [403] })
}

/** One code's contracts, totals and history, or null when there is no such code. */
export async function get_freight_discount_code(access_token: string, code_id: number) {
    return await api_request<FreightDiscountCodeDetail>(`${DISCOUNT_CODES_ENDPOINT}/${code_id}`, { token: access_token, allow: [403, 404] })
}

export async function add_freight_discount_code(access_token: string, payload: FreightDiscountCodeCreate) {
    return await api_request<FreightDiscountCode>(DISCOUNT_CODES_ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: payload,
    })
}

export async function patch_freight_discount_code(access_token: string, code_id: number, payload: FreightDiscountCodePatch) {
    return await api_request<FreightDiscountCode>(`${DISCOUNT_CODES_ENDPOINT}/${code_id}`, {
        method: 'PATCH',
        token: access_token,
        body: payload,
    })
}
