import type { BuildLocation, BuildProfit } from '@dtypes/api.minmatar.org'
import { format_isk, LP_STORE_AMOUNT } from '@helpers/numbers'
import { query_string } from '@helpers/string'

type TranslatePath = (path: string) => string

export const BUILD_PLANNER_PATH = '/industry/planner/'
/** The table under the header; `build_profit_component` swaps it. */
export const BUILD_PROFIT_ID = 'build-profit'
/** The item, its amount and its totals; swapped out of band with the table. */
export const BUILD_HEADER_ID = 'build-header'
/** The amount and the location, sent together. */
export const BUILD_FORM_ID = 'build-form'
/** What the API accepts. */
export const MAX_BUILD_QUANTITY = 10_000_000

/** What the planner shows: `quantity` null is a usual batch, `location` '' the best one. */
export interface BuildChoice {
    type_id: number;
    quantity: number | null;
    location: string;
    /** The location whose costs are open. */
    open: string;
}

/** Reads the choice from the page's or the partial's URL; null without an item. */
export function parse_build_choice(params: URLSearchParams): BuildChoice | null {
    const type_id = parseInt(params.get('type_id') ?? '') || 0
    if (type_id <= 0)
        return null
    const quantity = parseInt(params.get('quantity') ?? '') || 0
    const key = (name: string) => (params.get(name) ?? '').trim().toLowerCase().slice(0, 32)
    return {
        type_id,
        quantity: quantity > 0 ? Math.min(quantity, MAX_BUILD_QUANTITY) : null,
        location: key('location'),
        open: key('open'),
    }
}

const choice_query = (choice: Partial<BuildChoice>): string => query_string({
    ...(choice.type_id ? { type_id: choice.type_id } : {}),
    ...(choice.quantity ? { quantity: choice.quantity } : {}),
    ...(choice.location ? { location: choice.location } : {}),
})

export function build_page_url(translatePath: TranslatePath, choice: Partial<BuildChoice> = {}): string {
    const query = choice_query(choice)
    return `${translatePath(BUILD_PLANNER_PATH)}${query ? `?${query}` : ''}`
}

export const build_partial_url = (translatePath: TranslatePath, choice: BuildChoice): string =>
    `${translatePath('/partials/build_profit_component/')}?${choice_query(choice)}`

/** The step-by-step planner, set to what this page worked out: the same location, and the same parts built. */
export const build_plan_url = (translatePath: TranslatePath, profit: BuildProfit, location: BuildLocation): string =>
    translatePath(`/industry/orders/planner/?${query_string({
        type_id: profit.type_id,
        quantity: profit.quantity,
        facility: location.key,
        build: location.build_type_ids.join(','),
    })}`)

/** The picked location, or the best one. */
export const picked_location = (profit: BuildProfit, key: string): BuildLocation | undefined =>
    profit.locations.find((location) => location.key === key) ?? profit.locations[0]

export type ProfitTone = 'good' | 'fair' | 'thin' | 'loss'

/** Colour of a profit by its share of the sale: 20% and up, 10% and up, under 10%, a loss. */
export function profit_tone(margin_percent: number | null | undefined): ProfitTone | null {
    if (margin_percent == null) return null
    if (margin_percent < 0) return 'loss'
    if (margin_percent < 10) return 'thin'
    return margin_percent < 20 ? 'fair' : 'good'
}

/** 267M, 1.2B, −18M. */
export const short_isk = (isk: number | null | undefined): string => format_isk(isk, { format: LP_STORE_AMOUNT })

/** 41%, −6%; an em dash without a price. */
export const margin_text = (percent: number | null | undefined): string =>
    percent == null ? '—' : `${Math.round(percent)}%`.replace('-', '−')

/** How long a batch takes to sell, in the largest unit that stays honest: 9 days, 3 weeks, 4 months. */
export function sell_time(days: number, lang: string): string {
    const [unit, size] = days < 14 ? ['day', 1] as const : days < 60 ? ['week', 7] as const : ['month', 30] as const
    return new Intl.NumberFormat(lang, { style: 'unit', unit, unitDisplay: 'long' })
        .format(Math.max(1, Math.round(days / size)))
}

export type BuildCost = 'materials' | 'jobs' | 'blueprint' | 'freight'

export interface BuildCostRow {
    cost: BuildCost;
    isk: number;
    /** More (or less) than at the best location; null for the best one itself. */
    more_isk: number | null;
}

/** What a location costs, line by line, next to the best location. A blueprint line only when it costs something. */
export function build_cost_rows(location: BuildLocation, best: BuildLocation): BuildCostRow[] {
    const costs = (at: BuildLocation): Record<BuildCost, number> => ({
        materials: at.materials_isk,
        jobs: at.jobs_and_tax_isk,
        blueprint: at.blueprint_isk ?? 0,
        freight: at.freight_isk,
    })
    const here = costs(location)
    const there = costs(best)
    return (Object.keys(here) as BuildCost[])
        .filter((cost) => cost !== 'blueprint' || here.blueprint > 0)
        .map((cost) => ({
            cost,
            isk: here[cost],
            more_isk: location.key === best.key ? null : here[cost] - there[cost],
        }))
}
