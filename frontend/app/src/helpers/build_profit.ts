import type { BuildImprovements, BuildItem, BuildLocation, BuildMarketChoice, BuildProfit, BuildProfitRequest } from '@dtypes/api.minmatar.org'
import { settings_body, type BuildSettings } from '@helpers/build_settings'
import { format_isk, LP_STORE_AMOUNT } from '@helpers/numbers'
import { query_string } from '@helpers/string'

type TranslatePath = (path: string) => string

export const BUILD_PLANNER_PATH = '/industry/planner/'
/** The tabs and what they show; `build_profit_component` swaps it. */
export const BUILD_PROFIT_ID = 'build-profit'
/** The items, their amounts and their totals; swapped out of band with the tabs. */
export const BUILD_HEADER_ID = 'build-header'
/** The items and every choice about them, sent together. */
export const BUILD_FORM_ID = 'build-form'
/** What the API accepts. */
export const MAX_BUILD_QUANTITY = 10_000_000
export const MAX_BUILD_ITEMS = 10
/** An invented copy's ME and TE without a decryptor. */
export const PLAIN_COPY = { me: 2, te: 4 }

export const BUILD_TABS = ['where', 'parts', 'invention', 'refining'] as const
export type BuildTab = typeof BUILD_TABS[number]

export interface BuildPick {
    type_id: number;
    /** Null is a usual batch. */
    quantity: number | null;
    /** '' as the planner picks, which is the pilot's own blueprint when they have one; 'invent' never theirs; 'none' or a decryptor's type id; 'me8-16' for a blueprint of theirs. */
    blueprint: string;
}

/** What the planner shows. `location` '' is the best one. */
export interface BuildChoice {
    /** At least one. */
    items: BuildPick[];
    location: string;
    /** The location whose costs are open. */
    open: string;
    tab: BuildTab;
    /** Parts built or bought whatever is cheaper. */
    build: number[];
    buy: number[];
    /** The character that refines the ore: the pilot's own or someone who helps. Null is their best one. */
    refiner: number | null;
    /** One item, shown as a list to add another to. */
    adding: boolean;
    /** The saved plan this changes; null for a new one. */
    plan: number | null;
}

const BLUEPRINT = /^(none|invent|\d{1,9}|me(?:\d|10)-(?:1?\d|20))$/
const positive = (text: string | null | undefined): number => Math.max(0, parseInt(text ?? '') || 0)
const amount = (text: string | null | undefined): number | null => Math.min(positive(text), MAX_BUILD_QUANTITY) || null
const blueprint = (text: string | null | undefined): string => text && BLUEPRINT.test(text) ? text : ''
const type_ids = (text: string | null): number[] => [...new Set((text ?? '').split(',').map(positive).filter(Boolean))].slice(0, 500)

/** `me8-16`, held to what a blueprint can have. */
export const own_blueprint = (me: string | number | null | undefined, te: string | number | null | undefined): string =>
    `me${Math.min(10, positive(String(me ?? '')))}-${Math.min(20, positive(String(te ?? '')))}`

/** The ME and TE of the pilot's own blueprint; null when it isn't one. */
export function read_own_blueprint(text: string): { me: number, te: number } | null {
    const [, me, te] = text.match(/^me(\d+)-(\d+)$/) ?? []
    return me === undefined ? null : { me: Number(me), te: Number(te) }
}

export const item_token = ({ type_id, quantity, blueprint }: BuildPick): string =>
    [type_id, quantity ?? '', blueprint].join(':').replace(/:+$/, '')

function read_items(params: URLSearchParams): BuildPick[] {
    const tokens = params.has('items')
        ? (params.get('items') ?? '').split(',').map((token) => token.split(':'))
        : [[params.get('type_id') ?? '', params.get('quantity') ?? '', params.get('blueprint') ?? '']]
    const items = new Map<number, BuildPick>()
    for (const [id, quantity, copy] of tokens) {
        const type_id = positive(id)
        if (type_id && !items.has(type_id))
            items.set(type_id, { type_id, quantity: amount(quantity), blueprint: blueprint(copy) })
    }
    return [...items.values()].slice(0, MAX_BUILD_ITEMS)
}

/**
 * The Invention tab's fields win over the item's own: `source-<id>`, `blueprint-<id>`, `me-<id>` and `te-<id>`.
 * `own-<id>` has the ME and TE of copies the pilot has in EVE: with those the planner builds unless told to invent.
 */
function read_copy(params: URLSearchParams, item: BuildPick): BuildPick {
    const field = (name: string) => params.get(`${name}-${item.type_id}`)
    const in_eve = field('own')
    if (field('source') === 'copies') {
        const copies = field('me') === null && in_eve ? in_eve : own_blueprint(field('me') ?? PLAIN_COPY.me, field('te') ?? PLAIN_COPY.te)
        return { ...item, blueprint: copies === in_eve ? '' : copies }
    }
    return field('source') === 'invent' ? { ...item, blueprint: blueprint(field('blueprint') ?? (in_eve ? 'invent' : '')) } : item
}

/** Reads the choice from the page's or the partial's URL; null without an item. */
export function parse_build_choice(params: URLSearchParams): BuildChoice | null {
    const items = read_items(params).map((item) => read_copy(params, item))
    if (items.length === 0) return null

    const build = new Set(type_ids(params.get('build')))
    const buy = new Set(type_ids(params.get('buy')))
    // `part-<id>` is empty while the planner decides.
    for (const [name, value] of params) {
        const part = positive(name.match(/^part-(\d+)$/)?.[1])
        if (!part || !['build', 'buy'].includes(value)) continue
        build.delete(part)
        buy.delete(part)
        ;(value === 'build' ? build : buy).add(part)
    }
    // The header sends the location and the refiner hidden; a picked radio in the tab comes after it.
    const last = (name: string) => params.getAll(name).at(-1) ?? ''
    const key = (name: string) => last(name).trim().toLowerCase().slice(0, 32)
    return {
        items,
        location: key('location'),
        open: key('open'),
        tab: BUILD_TABS.find((tab) => tab === params.get('tab')) ?? 'where',
        build: [...build],
        buy: [...buy],
        refiner: positive(last('refiner')) || null,
        adding: items.length === 1 && params.get('add') === '1',
        plan: positive(params.get('plan')) || null,
    }
}

export const one_item = (type_id: number, quantity: number | null = null): BuildPick => ({ type_id, quantity, blueprint: '' })

/** The query of a choice, without what wasn't chosen. */
export function choice_query({ items = [], location, tab, build, buy, refiner, adding, plan }: Partial<BuildChoice>): string {
    const [item] = items
    return query_string({
        ...(items.length === 1 ? {
            type_id: item.type_id,
            ...(item.quantity ? { quantity: item.quantity } : {}),
            ...(item.blueprint ? { blueprint: item.blueprint } : {}),
        } : items.length > 1 ? { items: items.map(item_token).join(',') } : {}),
        ...(location ? { location } : {}),
        ...(tab && tab !== 'where' ? { tab } : {}),
        ...(build?.length ? { build: build.join(',') } : {}),
        ...(buy?.length ? { buy: buy.join(',') } : {}),
        ...(refiner ? { refiner } : {}),
        ...(adding && items.length === 1 ? { add: 1 } : {}),
        ...(plan ? { plan } : {}),
    })
}

export function build_page_url(translatePath: TranslatePath, choice: Partial<BuildChoice> = {}): string {
    const query = choice_query(choice)
    return `${translatePath(BUILD_PLANNER_PATH)}${query ? `?${query}` : ''}`
}

export const build_partial_url = (translatePath: TranslatePath, choice: BuildChoice): string =>
    `${translatePath('/partials/build_profit_component/')}?${choice_query(choice)}`

/** What the API is asked for. */
export const build_request = (choice: BuildChoice, settings: BuildSettings): BuildProfitRequest => ({
    items: choice.items.map(({ type_id, quantity, blueprint }) => ({
        type_id,
        quantity,
        ...(blueprint === 'invent' ? { use_own: false } : read_own_blueprint(blueprint) ?? (blueprint ? { decryptor: blueprint } : {})),
    })),
    settings: settings_body(settings),
    build: choice.build,
    buy: choice.buy,
    location: choice.location,
    refiner: choice.refiner,
    with_inventions: choice.tab === 'invention',
    with_refiners: choice.tab === 'refining',
})

export interface BuildPlanUrl {
    item: BuildItem;
    location: BuildLocation;
    settings: BuildSettings;
    /** The pilot's own copy or blueprint, as `BuildPick` has it. */
    blueprint?: string;
}

/** The step-by-step planner for one item, set to what this page worked out: the same location, parts, copy and settings. */
export function build_plan_url(translatePath: TranslatePath, { item, location, settings, blueprint = '' }: BuildPlanUrl): string {
    const own = read_own_blueprint(blueprint)
    const decryptor = item.here?.invention ? item.here.invention.decryptor_type_id ?? 'none' : null
    return translatePath(`/industry/orders/planner/?${query_string({
        type_id: item.type_id,
        quantity: item.quantity,
        facility: location.key,
        build: (item.here?.build_type_ids ?? []).join(','),
        ...(own ? own : decryptor ? { decryptor, source: item.here!.invention!.source_type_id } : {}),
        ...(settings.freight ? {} : { freight: 0 }),
        ...(settings.buy_ore ? {} : { ore: 0 }),
        ...(settings.max_job_hours ? { hours: settings.max_job_hours } : {}),
        ...(settings.refining_tax_percent === null ? {} : { refining_tax: settings.refining_tax_percent }),
    })}`)
}

export interface PlanSettings {
    /** Of the blueprint: the original, or the invented item's copy. */
    me: number | null;
    te: number | null;
    decryptor: string;
    /** The tech 1 blueprint or relic it is invented from. */
    source: number | null;
    freight: boolean;
    buy_ore: boolean;
    max_job_hours: number | null;
    refining_tax_percent: number | null;
    /** The pilot's character that refines the ore. */
    character: number | null;
    implant: boolean;
    /** The yield of someone who helps, as a fraction. */
    refine_rate: number | null;
}

/** What `build_plan_url` passed on, and links from before plans were saved, as the step-by-step planner reads it. */
export function read_plan_settings(params: URLSearchParams): PlanSettings {
    const number = (name: string, max: number) => {
        const value = parseFloat(params.get(name) ?? '')
        return value >= 0 ? Math.min(max, value) : null
    }
    return {
        me: number('me', 10),
        te: number('te', 20),
        decryptor: params.get('decryptor')?.match(/^(none|\d{1,9})$/)?.[0] ?? 'auto',
        source: positive(params.get('source')) || null,
        freight: params.get('freight') !== '0',
        buy_ore: params.get('ore') !== '0',
        max_job_hours: Math.round(number('hours', 720) ?? 0) || null,
        refining_tax_percent: number('refining_tax', 50),
        character: positive(params.get('character')) || null,
        implant: params.get('implant') === '1',
        refine_rate: number('refine', 1) || null,
    }
}

/** The choice with each item that takes over two months to sell cut to a month of sales; null when none does. */
export function cut_to_month(choice: BuildChoice, items: BuildItem[]): BuildChoice | null {
    const month = new Map(items.filter(({ market }) => sell_speed(market.days_to_sell) === 'stuck').map((item) => [item.type_id, item.month_quantity]))
    if (![...month.values()].some(Boolean)) return null
    return { ...choice, items: choice.items.map((item) => ({ ...item, quantity: month.get(item.type_id) ?? item.quantity })) }
}

export type SellSpeed = 'slow' | 'stuck'

/** Amamake, Jita sell or Jita buy: names from EVE, the same in every language. */
export const market_name = ({ key, system_name }: Pick<BuildMarketChoice, 'key' | 'system_name'>): string =>
    key === 'jita_buy' ? 'Jita buy' : key === 'jita' ? 'Jita sell' : system_name ?? ''

/** Over a month to sell is slow, over two is more than the market takes. */
export const sell_speed = (days: number | null | undefined): SellSpeed | null =>
    !days || days <= 30 ? null : days <= 60 ? 'slow' : 'stuck'

/** The longest any of the items takes to sell; null without recent sales. */
export const days_to_sell = (items: BuildItem[]): number | null =>
    Math.max(0, ...items.map(({ market }) => market.days_to_sell ?? 0)) || null

/** The picked location, as the API settled it. */
export const picked_location = (profit: BuildProfit): BuildLocation | undefined =>
    profit.locations.find((location) => location.key === profit.location)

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

export type BuildCost = 'materials' | 'stock' | 'jobs' | 'blueprint' | 'freight'

export interface BuildCostRow {
    cost: BuildCost;
    isk: number;
    /** More (or less) than at the best location; null for the best one itself. */
    more_isk: number | null;
}

/** What a location costs, line by line, next to the best location. What the pilot has there comes off the materials. A blueprint or stock line only when there is one. */
export function build_cost_rows(location: BuildLocation, best: BuildLocation): BuildCostRow[] {
    const costs = (at: BuildLocation): Record<BuildCost, number> => ({
        materials: at.materials_isk + at.stock_isk,
        // Not -0, which would show as −0.
        stock: 0 - at.stock_isk,
        jobs: at.jobs_and_tax_isk,
        blueprint: at.blueprint_isk ?? 0,
        freight: at.freight_isk,
    })
    const here = costs(location)
    const there = costs(best)
    return (Object.keys(here) as BuildCost[])
        .filter((cost) => cost === 'stock' ? here.stock || there.stock : cost !== 'blueprint' || here.blueprint > 0)
        .map((cost) => ({
            cost,
            isk: here[cost],
            more_isk: location.key === best.key ? null : here[cost] - there[cost],
        }))
}

/** 86%. */
export const yield_text = (rate: number): string => `${Math.round(rate * 100)}%`

/** 11.4M Veldspar, 325K Zeolites: what is refined, without the "Compressed" each name starts with. */
export const ore_text = (location: Pick<BuildLocation, 'ore'>): string =>
    Object.entries(location.ore ?? {})
        .sort(([, one], [, other]) => other - one)
        .map(([name, units]) => `${short_isk(units)} ${name.replace(/^Compressed /, '')}`)
        .join(', ')

export type BuildHint = 'size' | 'help'

/** Which way to earn more is worth the one button beside the profit: the one that adds more. Null without any. */
export function best_hint({ sizes, suggested, help_isk }: BuildImprovements, quantity: number): BuildHint | null {
    const each = size_gain({ sizes, suggested }, quantity)
    if (!each && !help_isk) return null
    return (each ?? 0) * quantity >= (help_isk ?? 0) ? 'size' : 'help'
}

/** What the suggested size earns more on each unit; null without one. */
export function size_gain({ sizes, suggested }: Pick<BuildImprovements, 'sizes' | 'suggested'>, quantity: number): number | null {
    const at = (units: number | null | undefined) => sizes.find((size) => size.quantity === units)
    const own = at(quantity)
    const better = at(suggested)
    return own && better ? better.each_isk - own.each_isk : null
}

/** What the pilot's profit counts with: their blueprints and skills, and their stock unless it is switched off. */
export type OwnCounts = 'own_stock' | 'own' | null

export const own_counts = (signed_in: boolean, settings: BuildSettings): OwnCounts =>
    !signed_in ? null : settings.use_stock ? 'own_stock' : 'own'

export const improvements_url = (translatePath: TranslatePath, choice: BuildChoice): string =>
    `${translatePath('/partials/build_improvements_component/')}?${choice_query(choice)}`
