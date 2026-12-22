/**
 * LP offer ISK/LP breakdown.
 *
 * The backend owns the conversion (industry.helpers.plan_costing): the net and
 * the tax and freight inside it come from the API (`conversion_costs`). This
 * module only lines them up for the breakdown and the cost toggles.
 */

import type { LoyaltyOfferConversionCosts } from '@dtypes/api.minmatar.org'

export interface LoyaltyConversionBreakdown {
    raw_isk_per_lp: number | null
    input_isk_per_lp: number | null
    sales_tax_isk_per_lp: number | null
    input_freight_isk_per_lp: number | null
    output_freight_isk_per_lp: number | null
    net_isk_per_lp: number | null
}

export interface LoyaltyConversionBreakdownInput {
    lp_cost: number
    quantity: number
    market_price: number | null | undefined
    input_cost_isk: number | null | undefined
    /** This side's tax and freight per LP, as served by the API. */
    costs: LoyaltyOfferConversionCosts | null | undefined
    /** Fallback when API has not stored input_cost_isk yet. */
    isk_cost?: number | null
    /** Fallback for input cost. */
    other_cost?: number | null
    net_isk_per_lp: number | null | undefined
}

/** Which net-cost components are included in displayed ISK/LP. */
export interface LoyaltyConversionCostOptions {
    include_freight: boolean
    include_sales_tax: boolean
}

function per_lp(amount: number | null | undefined, lp_cost: number): number | null {
    if (amount == null || lp_cost <= 0)
        return null
    return amount / lp_cost
}

/**
 * Store ISK + required/mfg. Prefer API field; else isk_cost + other_cost.
 */
export function resolve_input_cost_isk(
    input: Pick<
        LoyaltyConversionBreakdownInput,
        'input_cost_isk' | 'isk_cost' | 'other_cost'
    >,
): number {
    if (input.input_cost_isk != null)
        return input.input_cost_isk
    return (input.isk_cost ?? 0) + (input.other_cost ?? 0)
}

export function loyalty_conversion_breakdown(
    input: LoyaltyConversionBreakdownInput,
): LoyaltyConversionBreakdown {
    const lp = input.lp_cost
    const qty = Math.max(input.quantity, 1)
    const revenue = input.market_price != null
        ? input.market_price * qty
        : null

    const input_cost = resolve_input_cost_isk(input)
    const costs = input.costs

    return {
        raw_isk_per_lp: per_lp(revenue, lp),
        input_isk_per_lp: per_lp(input_cost, lp),
        sales_tax_isk_per_lp: revenue != null ? costs?.sales_tax_isk_per_lp ?? null : null,
        input_freight_isk_per_lp: costs?.input_freight_isk_per_lp ?? null,
        output_freight_isk_per_lp: revenue != null ? costs?.output_freight_isk_per_lp ?? null : null,
        net_isk_per_lp: input.net_isk_per_lp ?? null,
    }
}

/** Sum of input + output freight ISK/LP components (0 when missing). */
export function freight_isk_per_lp_total(
    breakdown: Pick<
        LoyaltyConversionBreakdown,
        'input_freight_isk_per_lp' | 'output_freight_isk_per_lp'
    >,
): number {
    return (breakdown.input_freight_isk_per_lp ?? 0)
        + (breakdown.output_freight_isk_per_lp ?? 0)
}

/**
 * API net includes freight + sales tax. Add back any components that are
 * toggled off in the UI.
 */
export function net_isk_per_lp_for_cost_options(
    net_with_all_costs: number | null | undefined,
    breakdown: Pick<
        LoyaltyConversionBreakdown,
        | 'input_freight_isk_per_lp'
        | 'output_freight_isk_per_lp'
        | 'sales_tax_isk_per_lp'
    >,
    options: LoyaltyConversionCostOptions,
): number | null {
    if (net_with_all_costs == null)
        return null
    let net = net_with_all_costs
    if (!options.include_freight)
        net += freight_isk_per_lp_total(breakdown)
    if (!options.include_sales_tax)
        net += breakdown.sales_tax_isk_per_lp ?? 0
    return net
}
