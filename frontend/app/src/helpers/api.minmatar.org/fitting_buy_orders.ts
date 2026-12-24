import { api_request } from '@helpers/api.minmatar.org/client'
import type { FittingBuyCustomFitCheck, FittingBuyIndustryOrder } from '@dtypes/api.minmatar.org'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/market`

export interface FittingBuySwap {
    preferred_type_id: number
    substitute_type_id: number
    notes?: string
}

export interface FittingBuyFitCopy {
    quantity: number
    eft: string
    is_swapped: boolean
    variant_type_id: number | null
    variant_name: string
}

export interface FittingBuyLine {
    id: number
    /** Null for a fit the owner pasted in (is_custom). */
    fitting_id: number | null
    fitting_name: string
    ship_id: number
    quantity: number
    swaps: FittingBuySwap[]
    max_completable: number | null
    sort_order: number
    eft: string
    original_eft: string
    original_quantity: number
    swapped_quantity: number
    has_swaps: boolean
    fit_copies: FittingBuyFitCopy[]
    is_custom: boolean
}

export interface FittingBuyAlternate {
    type_id: number
    type_name: string
    jita_sell_volume: number | null
    jita_order_count: number | null
    jita_sell_min: string | null
    cpu?: number | null
    pg?: number | null
    /** Spare on-hand units the split can use before buying in Jita. */
    stock_qty?: number
}

export interface FittingBuyAllocation {
    type_id: number
    type_name: string
    qty: number
}

export interface FittingBuyItem {
    type_id: number
    type_name: string
    needed_qty: number
    stock_qty: number
    buy_qty: number
    jita_sell_volume: number | null
    jita_order_count: number | null
    jita_sell_min: string | null
    unit_price: string | null
    shortfall: number | null
    is_short: boolean
    cpu?: number | null
    pg?: number | null
    can_allocate?: boolean
    allocate_buy_qty?: number | null
    allocated_from_type_id?: number | null
    alternates: FittingBuyAlternate[]
    allocations: FittingBuyAllocation[]
}

export interface FittingBuySubstitution {
    fitting_id: number
    preferred_type_id: number
    preferred_name: string
    substitute_type_id: number
    substitute_name: string
    notes: string
}

export interface FittingBuyJitaCheck {
    id: number
    status: string
    done_count: number
    total_count: number
    force_refresh: boolean
    error: string
    finished_at: string | null
}

export interface FittingBuyIndustrySource {
    type_id: number
    type_name: string
    unit_price: string
    order_id: number
    public_short_code: string
}

export interface FittingBuyContractFees {
    broker_fee: string
    sales_tax: string
    total: string
    net: string
}

export interface FittingBuyContractFeeRates {
    contract_type: string
    broker_rate: string
    broker_min: string
    sales_tax_rate: string
}

export type FittingBuyContractType = 'alliance' | 'public'

export interface FittingBuyHullSourceChoice {
    order_id: number
    public_short_code: string
    unit_price: string | null
    quantity: number
    fulfilled: boolean
    created_at: string
}

export interface FittingBuyContractPrice {
    line_id: number
    fitting_id: number | null
    fitting_name: string
    ship_id: number
    ship_name: string
    eft: string
    quantity: number
    is_swapped: boolean
    variant_name: string
    hull_cost: string | null
    hull_cost_from_jita: boolean
    hull_cost_source: '' | 'landed' | 'industry' | 'jita'
    hull_cost_industry_order_id: number | null
    hull_cost_industry_short_code: string
    hull_source_needed: boolean
    hull_source_choices: FittingBuyHullSourceChoice[]
    fitting_cost: string | null
    fitting_uses_stock: boolean
    landed_per_ship: string | null
    landed_complete: boolean
    missing_type_names: string[]
    landed_plus_20: string | null
    landed_line_total: string | null
    jita_sell_per_ship: string | null
    jita_plus_20: string | null
    jita_marked_up: string | null
    contract_price: string | null
    contract_line_total: string | null
    fees: FittingBuyContractFees | null
    other_fees: FittingBuyContractFees | null
    profit: string | null
    industry_sources: FittingBuyIndustrySource[]
}

export interface FittingBuyOrderListShip {
    fitting_id: number | null
    fitting_name: string
    ship_id: number
    quantity: number
}

export interface FittingBuyOrderListItem {
    id: number
    status: string
    owner_id: number
    owner_username: string
    owner_character_id: number
    owner_character_name: string
    line_count: number
    ships: FittingBuyOrderListShip[]
    include_hull: boolean
    jita_checked_at: string | null
    created_at: string
    updated_at: string
    is_owner: boolean
}

export interface FittingBuyOrderDetail {
    id: number
    status: string
    guide_step: 'stock' | 'purchase' | 'contract'
    notes: string
    owner_id: number
    owner_username: string
    owner_character_id: number
    owner_character_name: string
    stock_paste: string
    include_hull: boolean
    jita_checked_at: string | null
    created_at: string
    updated_at: string
    is_owner: boolean
    lines: FittingBuyLine[]
    items: FittingBuyItem[]
    multibuy: string
    fits_eft: string
    unresolved_stock_names: string[]
    substitutions: FittingBuySubstitution[]
    active_jita_check: FittingBuyJitaCheck | null
    contract_prices: FittingBuyContractPrice[]
    contract_markup_pct: string
    contract_markup_presets: number[]
    contract_type: FittingBuyContractType | string
    contract_fee_rates: FittingBuyContractFeeRates | null
    multibuy_blocked: boolean
    multibuy_block_reason: string
    shopping_landed_complete: boolean
    /** The industry order whose Fittings tab made it (#3891). */
    industry_order: FittingBuyIndustryOrder | null
}

export async function list_fitting_buy_orders(
    access_token: string,
    options: { status?: string; mine?: boolean; include_completed?: boolean } = {},
) {
    const params = new URLSearchParams()
    if (options.status)
        params.set('status', options.status)
    if (options.mine)
        params.set('mine', 'true')
    if (options.include_completed)
        params.set('include_completed', 'true')
    const qs = params.toString()
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders${qs ? `?${qs}` : ''}`
    return await api_request<FittingBuyOrderListItem[]>(endpoint, { token: access_token })
}

export async function get_fitting_buy_order(access_token: string, order_id: number) {
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders/${order_id}`
    return await api_request<FittingBuyOrderDetail>(endpoint, { token: access_token })
}

export async function create_fitting_buy_order(
    access_token: string,
    payload: {
        notes?: string
        include_hull?: boolean
        lines: { fitting_id: number; quantity: number }[]
        /** Fits pasted as EFT; they stay on this order, no site fitting is made. */
        custom_fits?: { eft: string; quantity: number }[]
    },
) {
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders`
    return await api_request<FittingBuyOrderDetail>(endpoint, {
        method: 'POST',
        token: access_token,
        body: payload,
    })
}

/** Parses a pasted EFT fit and names every item the site doesn't know. Saves nothing. */
export async function check_fitting_buy_custom_fit(access_token: string, eft: string) {
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders/custom-fit-check`
    return await api_request<FittingBuyCustomFitCheck>(endpoint, {
        method: 'POST',
        token: access_token,
        body: { eft },
    })
}

export async function patch_fitting_buy_order(
    access_token: string,
    order_id: number,
    payload: {
        notes?: string
        status?: string
        stock_paste?: string
        include_hull?: boolean
        contract_markup_pct?: string
        contract_type?: string
        hull_type_id?: number
        hull_industry_order_id?: number
    },
) {
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders/${order_id}`
    return await api_request<FittingBuyOrderDetail>(endpoint, {
        method: 'PATCH',
        token: access_token,
        body: payload,
    })
}

export async function delete_fitting_buy_order(
    access_token: string,
    order_id: number,
) {
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders/${order_id}`
    return await api_request<any>(endpoint, {
        method: 'DELETE',
        token: access_token,
    })
}

export async function apply_fitting_buy_swap(
    access_token: string,
    order_id: number,
    line_id: number,
    payload: { preferred_type_id: number; substitute_type_id: number; notes?: string },
) {
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders/${order_id}/lines/${line_id}/swaps`
    return await api_request<FittingBuyOrderDetail>(endpoint, {
        method: 'POST',
        token: access_token,
        body: payload,
    })
}

export async function put_fitting_buy_allocations(
    access_token: string,
    order_id: number,
    payload: {
        preferred_type_id: number
        entries: { type_id: number; qty: number }[]
    },
) {
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders/${order_id}/allocations`
    return await api_request<FittingBuyOrderDetail>(endpoint, {
        method: 'PUT',
        token: access_token,
        body: payload,
    })
}

export async function start_fitting_buy_jita_check(
    access_token: string,
    order_id: number,
    payload: { force_refresh?: boolean; type_ids?: number[] } = {},
) {
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders/${order_id}/check-jita`
    return await api_request<FittingBuyJitaCheck>(endpoint, {
        method: 'POST',
        token: access_token,
        body: payload,
    })
}

export async function poll_fitting_buy_jita_check(
    access_token: string,
    order_id: number,
    check_id: number,
) {
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders/${order_id}/check-jita/${check_id}`
    return await api_request<{
        check: FittingBuyJitaCheck
        order: FittingBuyOrderDetail | null
    }>(endpoint, { token: access_token })
}

export async function paste_fitting_buy_landed_prices(
    access_token: string,
    order_id: number,
    paste: string,
) {
    const endpoint = `${API_ENDPOINT}/fitting-buy-orders/${order_id}/landed-prices`
    return await api_request<{
        updated: number
        unresolved: string[]
        order: FittingBuyOrderDetail
    }>(endpoint, {
        method: 'POST',
        token: access_token,
        body: { paste },
    })
}
