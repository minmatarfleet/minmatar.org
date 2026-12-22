import type { LoyaltyCurrency, LoyaltyOffer } from '@dtypes/api.minmatar.org'
import { resolve_input_cost_isk } from '@helpers/loyalty_conversion_breakdown'
import { MAX_SELL_LP, SELL_LP_STEP } from '@helpers/loyalty_desk'
import { TLIB_CORP_ID } from '@helpers/loyalty_offers_metrics'
import { offer_depth, offer_weekly_lp, offer_weekly_units } from '@helpers/loyalty_offers_rows'

/**
 * "Turn your LP into ISK", the Basic view: which deep offers to trade a
 * pilot's LP for, and the buy, trade and sell steps that follow.
 */

export interface Militia {
    corporation_id: number
    name: string
    /** Highsec system with the militia corporation's own station, so its LP store. */
    trade_system: string
}

/** The four militias, ours first. Each station is "<system> ... Logistic Support" (ESI, Dec 2026). */
export const MILITIAS: readonly Militia[] = [
    { corporation_id: TLIB_CORP_ID, name: 'Tribal Liberation Force', trade_system: 'Hek' },
    { corporation_id: 1000179, name: '24th Imperial Crusade', trade_system: 'Mehatoor' },
    { corporation_id: 1000180, name: 'State Protectorate', trade_system: 'Nourvukaiken' },
    { corporation_id: 1000181, name: 'Federal Defense Union', trade_system: 'Villore' },
]

export const DEFAULT_CONVERT_LP = 100_000

/** No item takes more than this share of its weekly Jita sales. */
export const MAX_WEEKLY_SALES_SHARE = 0.1

/** An item that would take less than this share of the pilot's LP isn't worth another trip. */
export const MIN_ITEM_LP_SHARE = 0.03

/** The militia in a `currency` param; ours when it names none. */
export function militia_from_param(value: string | null | undefined): Militia {
    return MILITIAS.find((militia) => String(militia.corporation_id) === value) ?? MILITIAS[0]
}

/** "5,000,000" to 5000000. Empty or no digits is 0. */
export function parse_lp(value: string | null | undefined): number {
    const lp = Number((value ?? '').replace(/\D/g, ''))
    return Number.isSafeInteger(lp) ? lp : Number.MAX_SAFE_INTEGER
}

export interface ConvertItem {
    type_id: number
    name: string
    quantity: number
}

export interface ConvertTrade extends ConvertItem {
    lp: number
}

export interface ConvertPlan {
    /** ISK left after every cost. */
    make_isk: number
    /** ISK paid before anything sells: the store's ISK and the items it asks for. */
    need_isk: number
    lp: number
    /** LP this week's sales have no room for. */
    leftover_lp: number
    /** What to buy in Jita; empty when the trades need no items. */
    buy: ConvertItem[]
    buy_isk: number
    trades: ConvertTrade[]
    trade_isk: number
    /** What the sales bring in, after sales tax and courier fees. */
    sell_isk: number
}

export type ConvertResult =
    | { status: 'plan', plan: ConvertPlan }
    /** Less LP than the cheapest trade costs. */
    | { status: 'too_little', min_lp: number }
    /** Prices are in, but nothing sells well enough at a profit. */
    | { status: 'nothing_sells' }
    | { status: 'no_prices' }

interface Candidate {
    offer: LoyaltyOffer
    net_isk_per_lp: number
    max_trades: number
}

function convert_candidates(offers: LoyaltyOffer[]): Candidate[] {
    const candidates: Candidate[] = []
    for (const offer of offers) {
        const net = offer.conversion_isk_per_lp_buy
        if (offer.kind === 'blueprint' || offer.lp_cost <= 0 || net == null || net <= 0)
            continue
        if (offer_depth(offer_weekly_lp(offer)) !== 'deep')
            continue
        const max_trades = Math.floor(offer_weekly_units(offer) * MAX_WEEKLY_SALES_SHARE / Math.max(offer.quantity, 1))
        if (max_trades > 0)
            candidates.push({ offer, net_isk_per_lp: net, max_trades })
    }
    return candidates
}

/**
 * Blend `lp` over the deep offers, sold to Jita buy orders: take the one that
 * earns the most from the LP left, up to its share of weekly sales, then the
 * next. `offers` leaves out the ones that need tags (the API's filter).
 */
export function plan_conversion(offers: LoyaltyOffer[], lp: number): ConvertResult {
    let candidates = convert_candidates(offers)
    if (!candidates.length)
        return { status: offers.some((offer) => offer.jita_buy != null) ? 'nothing_sells' : 'no_prices' }

    const min_lp = Math.min(...candidates.map(({ offer }) => offer.lp_cost))
    if (lp < min_lp)
        return { status: 'too_little', min_lp }

    const picks: Array<{ offer: LoyaltyOffer, trades: number, lp: number, net_isk: number }> = []
    let left = lp
    while (candidates.length) {
        const best = candidates
            .map((candidate) => {
                const trades = Math.min(candidate.max_trades, Math.floor(left / candidate.offer.lp_cost))
                const trade_lp = trades * candidate.offer.lp_cost
                return { offer: candidate.offer, trades, lp: trade_lp, net_isk: trade_lp * candidate.net_isk_per_lp }
            })
            .reduce((a, b) => b.net_isk > a.net_isk ? b : a)
        candidates = candidates.filter(({ offer }) => offer !== best.offer)
        if (best.trades === 0)
            break
        if (picks.length && best.lp < lp * MIN_ITEM_LP_SHARE)
            continue
        picks.push(best)
        left -= best.lp
    }

    const buy = new Map<number, ConvertItem>()
    const plan: ConvertPlan = {
        make_isk: 0, need_isk: 0, lp: lp - left, leftover_lp: 0,
        buy: [], buy_isk: 0, trades: [], trade_isk: 0, sell_isk: 0,
    }
    for (const { offer, trades, lp: trade_lp, net_isk } of picks) {
        const store_isk = offer.isk_cost * trades
        const need_isk = resolve_input_cost_isk(offer) * trades
        plan.make_isk += net_isk
        plan.need_isk += need_isk
        plan.trade_isk += store_isk
        plan.buy_isk += need_isk - store_isk
        plan.trades.push({
            type_id: offer.type_id,
            name: offer.type_name,
            quantity: trades * Math.max(offer.quantity, 1),
            lp: trade_lp,
        })
        for (const item of offer.required_items) {
            const quantity = item.quantity * trades + (buy.get(item.type_id)?.quantity ?? 0)
            buy.set(item.type_id, { type_id: item.type_id, name: item.name, quantity })
        }
    }
    plan.buy = [...buy.values()]
    plan.sell_isk = plan.make_isk + plan.need_isk
    // LP that a trade in the plan could still have used, were there room for it.
    if (left >= Math.min(...picks.map(({ offer }) => offer.lp_cost)))
        plan.leftover_lp = left
    return { status: 'plan', plan }
}

/** The buy list as EVE's multibuy window takes it: one "name quantity" per line. */
export function shopping_list(items: ConvertItem[]): string {
    return items.map((item) => `${item.name} ${item.quantity}`).join('\n')
}

/** What the buyback takes of `lp` in one order, or null when it isn't buying this LP or this little. */
export function buyback_offer(
    currency: LoyaltyCurrency | null | undefined,
    lp: number,
): { lp: number, isk: number } | null {
    if (currency?.corporation_id !== TLIB_CORP_ID || !currency.allow_sell)
        return null
    const sell_lp = Math.floor(Math.min(lp, MAX_SELL_LP) / SELL_LP_STEP) * SELL_LP_STEP
    return sell_lp > 0 ? { lp: sell_lp, isk: sell_lp * currency.default_isk_per_lp } : null
}
