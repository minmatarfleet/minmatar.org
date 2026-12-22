import type { LoyaltyOffer } from '@dtypes/api.minmatar.org'
import {
    conversion_for_side,
    conversion_ordering_key,
    market_price_for_side,
    offer_lp_for_volume,
    type LoyaltyOffersSide,
} from '@helpers/loyalty_offers_metrics'
import {
    loyalty_conversion_breakdown,
    resolve_input_cost_isk,
    type LoyaltyConversionCostOptions,
} from '@helpers/loyalty_conversion_breakdown'

/**
 * Per-row figures for the LP store offers table: how much LP the market
 * absorbs a week, how deep that is, and where the ISK goes for the pilot's LP.
 */

export type LoyaltyOfferDepth = 'thin' | 'steady' | 'deep'

/** Weekly LP below this is thin: one seller can swamp the book. */
export const THIN_WEEKLY_LP_MAX = 500_000

/** Weekly LP above this is deep: room for a real conversion run. */
export const DEEP_WEEKLY_LP_MIN = 5_000_000

/** The offers table's own sort key, which the API does not know about. */
export const WEEKLY_LP_ORDERING = 'weekly_lp'

/** Units sold in an average week of the last 30 days. */
export function offer_usual_week_units(offer: Pick<LoyaltyOffer, 'volume_30d'>): number | null {
    return offer.volume_30d == null ? null : offer.volume_30d * 7 / 30
}

/**
 * Units a week we count on: the lower of last week and the usual week, so
 * neither one busy week nor a market that has gone quiet looks deep.
 */
export function offer_weekly_units(offer: Pick<LoyaltyOffer, 'volume_7d' | 'volume_30d'>): number {
    const weeks = [offer.volume_7d, offer_usual_week_units(offer)].filter((units) => units != null)
    return weeks.length ? Math.max(0, Math.min(...weeks)) : 0
}

/** LP the Jita market absorbs per week for this offer. */
export function offer_weekly_lp(offer: LoyaltyOffer): number {
    return offer_lp_for_volume(offer, offer_weekly_units(offer))
}

export function offer_depth(weekly_lp: number): LoyaltyOfferDepth {
    if (weekly_lp < THIN_WEEKLY_LP_MAX)
        return 'thin'
    if (weekly_lp > DEEP_WEEKLY_LP_MIN)
        return 'deep'
    return 'steady'
}

export interface LoyaltyOfferRowFigures {
    net_isk_per_lp: number | null
    weekly_lp: number
    depth: LoyaltyOfferDepth
}

export function offer_row_figures(
    offer: LoyaltyOffer,
    side: LoyaltyOffersSide,
    include_freight: boolean,
    include_sales_tax: boolean,
): LoyaltyOfferRowFigures {
    const weekly_lp = offer_weekly_lp(offer)
    return {
        net_isk_per_lp: conversion_for_side(offer, side, include_freight, include_sales_tax),
        weekly_lp,
        depth: offer_depth(weekly_lp),
    }
}

/** The API cannot sort by weekly LP; ask it for its default instead. */
export function api_offer_ordering(ordering: string, side: LoyaltyOffersSide): string {
    return ordering.replace('-', '') === WEEKLY_LP_ORDERING
        ? `-${conversion_ordering_key(side)}`
        : ordering
}

/** Sort by weekly LP; other orderings pass through. */
export function sort_offers_by_weekly_lp(offers: LoyaltyOffer[], ordering: string): LoyaltyOffer[] {
    if (ordering.replace('-', '') !== WEEKLY_LP_ORDERING)
        return offers
    const direction = ordering.startsWith('-') ? -1 : 1
    return [...offers].sort((a, b) => direction * (offer_weekly_lp(a) - offer_weekly_lp(b)))
}

export type LoyaltyLpWaterfallKey =
    | 'store_isk'
    | 'required_items'
    | 'freight_in'
    | 'sales_tax'
    | 'freight_out'

export interface LoyaltyLpWaterfall {
    /** Jita value of the output per LP, before any cost. */
    gross_isk_per_lp: number | null
    /** Costs per LP, in the order they are paid. Zero rows are dropped. */
    costs: Array<{ key: LoyaltyLpWaterfallKey, isk_per_lp: number }>
    net_isk_per_lp: number | null
}

/**
 * "Where each LP goes": gross Jita value per LP, minus store ISK, required
 * items, freight in, sales tax and freight out. Costs switched off in the
 * filters are left out and added back into net.
 */
export function offer_lp_waterfall(
    offer: LoyaltyOffer,
    side: LoyaltyOffersSide,
    options: LoyaltyConversionCostOptions,
): LoyaltyLpWaterfall {
    const breakdown = loyalty_conversion_breakdown({
        lp_cost: offer.lp_cost,
        quantity: offer.quantity,
        market_price: market_price_for_side(offer, side),
        input_cost_isk: offer.input_cost_isk,
        costs: offer.conversion_costs?.[side],
        isk_cost: offer.isk_cost,
        other_cost: offer.other_cost,
        net_isk_per_lp: conversion_for_side(offer, side, true, true),
    })
    const lp = offer.lp_cost > 0 ? offer.lp_cost : null
    const store_isk = lp != null ? (offer.isk_cost || 0) / lp : 0
    const required_items = Math.max(0, (breakdown.input_isk_per_lp ?? 0) - store_isk)

    const candidates: Array<[LoyaltyLpWaterfallKey, number | null, boolean]> = [
        ['store_isk', store_isk, true],
        ['required_items', required_items, true],
        ['freight_in', breakdown.input_freight_isk_per_lp, options.include_freight],
        ['sales_tax', breakdown.sales_tax_isk_per_lp, options.include_sales_tax],
        ['freight_out', breakdown.output_freight_isk_per_lp, options.include_freight],
    ]
    const costs: LoyaltyLpWaterfall['costs'] = []
    for (const [key, value, included] of candidates) {
        if (!included || value == null || value <= 0)
            continue
        costs.push({ key, isk_per_lp: value })
    }

    return {
        gross_isk_per_lp: breakdown.raw_isk_per_lp,
        costs,
        net_isk_per_lp: conversion_for_side(
            offer,
            side,
            options.include_freight,
            options.include_sales_tax,
        ),
    }
}

export interface LoyaltyTradeBreakdown {
    /** How many times the pilot makes the trade: what their LP covers, at least once. */
    trades: number
    lp: number
    /** Jita value of everything traded for; null without a price. */
    sold_isk: number | null
    store_isk: number
    items_isk: number
    /** Freight both ways; 0 when it is switched off. */
    courier_isk: number
    sales_tax_isk: number
    /** What is left after every cost counted. */
    net_isk: number | null
    /** ISK paid up front: the store's ISK and the items it asks for. */
    required_isk: number
}

/** The waterfall in ISK, for the whole trades `lp` pays for. */
export function offer_trade_breakdown(
    offer: LoyaltyOffer,
    side: LoyaltyOffersSide,
    options: LoyaltyConversionCostOptions,
    lp: number,
): LoyaltyTradeBreakdown {
    const trades = offer.lp_cost > 0 ? Math.max(1, Math.floor(lp / offer.lp_cost)) : 1
    const spent_lp = trades * offer.lp_cost
    const waterfall = offer_lp_waterfall(offer, side, options)
    const cost = (key: LoyaltyLpWaterfallKey) =>
        (waterfall.costs.find((row) => row.key === key)?.isk_per_lp ?? 0) * spent_lp
    const store_isk = (offer.isk_cost || 0) * trades
    const required_isk = resolve_input_cost_isk(offer) * trades
    return {
        trades,
        lp: spent_lp,
        sold_isk: waterfall.gross_isk_per_lp == null ? null : waterfall.gross_isk_per_lp * spent_lp,
        store_isk,
        items_isk: Math.max(0, required_isk - store_isk),
        courier_isk: cost('freight_in') + cost('freight_out'),
        sales_tax_isk: cost('sales_tax'),
        net_isk: waterfall.net_isk_per_lp == null ? null : waterfall.net_isk_per_lp * spent_lp,
        required_isk,
    }
}
