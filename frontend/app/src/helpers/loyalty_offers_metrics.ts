import type { LoyaltyOffer } from '@dtypes/api.minmatar.org'
import {
    loyalty_conversion_breakdown,
    net_isk_per_lp_for_cost_options,
    type LoyaltyConversionCostOptions,
} from '@helpers/loyalty_conversion_breakdown'

export type LoyaltyOffersSide = 'sell' | 'buy' | 'avg_7d'

/** Tribal Liberation Force — default currency on the public offers page. */
export const TLIB_CORP_ID = 1000182

export const DEFAULT_LOYALTY_OFFERS_SIDE: LoyaltyOffersSide = 'buy'

/** Default: net conversion includes Red Frog input/output freight. */
export const DEFAULT_INCLUDE_FREIGHT = true

/** Default: net conversion includes Accounting V sales tax. */
export const DEFAULT_INCLUDE_SALES_TAX = true

export function resolve_conversion_cost_options(
    include_freight: boolean = DEFAULT_INCLUDE_FREIGHT,
    include_sales_tax: boolean = DEFAULT_INCLUDE_SALES_TAX,
): LoyaltyConversionCostOptions {
    return {
        include_freight,
        include_sales_tax,
    }
}

export function conversion_for_side(
    offer: LoyaltyOffer,
    side: LoyaltyOffersSide,
    include_freight: boolean = DEFAULT_INCLUDE_FREIGHT,
    include_sales_tax: boolean = DEFAULT_INCLUDE_SALES_TAX,
): number | null {
    const net_with_all_costs = side === 'buy'
        ? offer.conversion_isk_per_lp_buy
        : side === 'avg_7d'
            ? offer.conversion_isk_per_lp_avg_7d
            : offer.conversion_isk_per_lp_sell
    const options = resolve_conversion_cost_options(
        include_freight,
        include_sales_tax,
    )
    if (options.include_freight && options.include_sales_tax)
        return net_with_all_costs

    const breakdown = loyalty_conversion_breakdown({
        lp_cost: offer.lp_cost,
        quantity: offer.quantity,
        market_price: market_price_for_side(offer, side),
        input_cost_isk: offer.input_cost_isk,
        costs: offer.conversion_costs?.[side],
        isk_cost: offer.isk_cost,
        other_cost: offer.other_cost,
        net_isk_per_lp: net_with_all_costs,
    })
    return net_isk_per_lp_for_cost_options(
        net_with_all_costs,
        breakdown,
        options,
    )
}

export function market_price_for_side(
    offer: LoyaltyOffer,
    side: LoyaltyOffersSide,
): number | null {
    if (side === 'buy')
        return offer.jita_buy
    if (side === 'avg_7d')
        return offer.jita_avg_7d
    return offer.jita_sell
}

/**
 * Re-sort when freight/tax is excluded and ordering is by conversion — API
 * order still uses fully-netted rates.
 */
export function sort_loyalty_offers(
    offers: LoyaltyOffer[],
    ordering: string,
    side: LoyaltyOffersSide,
    include_freight: boolean = DEFAULT_INCLUDE_FREIGHT,
    include_sales_tax: boolean = DEFAULT_INCLUDE_SALES_TAX,
): LoyaltyOffer[] {
    if (include_freight && include_sales_tax)
        return offers

    const conversion_key = conversion_ordering_key(side)
    const descending = ordering.startsWith('-')
    const key = descending ? ordering.slice(1) : ordering
    if (key !== conversion_key)
        return offers

    return [...offers].sort((a, b) => {
        const av = conversion_for_side(a, side, include_freight, include_sales_tax)
        const bv = conversion_for_side(b, side, include_freight, include_sales_tax)
        if (av == null && bv == null)
            return 0
        if (av == null)
            return 1
        if (bv == null)
            return -1
        return descending ? bv - av : av - bv
    })
}

export function conversion_ordering_key(side: LoyaltyOffersSide): string {
    if (side === 'buy')
        return 'conversion_buy'
    if (side === 'avg_7d')
        return 'conversion_avg_7d'
    return 'conversion_sell'
}

/** LP needed to cover market volume (matches row volume tooltips). */
export function offer_lp_for_volume(
    offer: LoyaltyOffer,
    volume: number | null | undefined,
): number {
    if (volume == null || volume <= 0)
        return 0
    const qty = offer.quantity || 1
    return Math.ceil(volume / qty) * offer.lp_cost
}
