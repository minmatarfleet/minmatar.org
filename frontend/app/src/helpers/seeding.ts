/** What the Market seeding pages say about items, fits and orders (docs/market-seeding.md). */
import type {
    SeedingFit,
    SeedingHaul,
    SeedingItem,
    SeedingMarket,
    SeedingMarketKey,
    SeedingOrder,
    SeedingQuoteBody,
} from '@dtypes/api.minmatar.org'
import { short_fit_name } from '@helpers/doctrine_groups'
import { get_item_icon } from '@helpers/eve_image'
import { format_compact, format_isk, number_thousand_separator } from '@helpers/numbers'
import { query_string } from '@helpers/string'
import { counted, fill } from '@helpers/text'

type Translate = (key: any) => string

export type SeedingTab = 'items' | 'fits' | 'report'
export type SeedingView = 'basic' | 'advanced'

export const SEEDING_PATHS: Record<SeedingTab, string> = {
    items: '/market/ops/',
    fits: '/market/ops/contracts/',
    report: '/market/ops/report/',
}
export const SEEDING_PARTIALS: Record<SeedingTab, string> = {
    items: '/partials/seeding_items_component',
    fits: '/partials/seeding_fits_component',
    report: '/partials/seeding_report_component',
}
export const SEEDING_DETAIL_PARTIAL = '/partials/seeding_detail_component'
export const SEEDING_ORDER_PARTIAL = '/partials/seeding_order_component'
export const SEEDING_SLOT = 'seeding-slot'
/** The list of orders on a seeding tab. */
export const SEEDING_ORDERS_ID = 'seeding-orders'
/** Sent on the window when an order was made, listed or cancelled. */
export const SEEDING_CHANGED = 'seeding-order-changed'

/** Rows the Advanced lists show before "Show more". */
export const SEEDING_VISIBLE_ROWS = 16
/** Days of supply past this read "90+". */
const MANY_DAYS = 90
const MAX_LINES = 100

/** When the switch can't be loaded, the page still works for our staging. */
export const STAGING_ONLY: SeedingMarket[] = [{ key: 'staging', name: '', tracked: true }]

export interface SeedingParams {
    market: SeedingMarketKey
    view:   SeedingView
    /** The type a link asked for: its row is found and opened. */
    item:   number
}

export function read_seeding_params(params: URLSearchParams): SeedingParams {
    return {
        market: params.get('market') === 'deployment' ? 'deployment' : 'staging',
        view: params.get('view') === 'advanced' ? 'advanced' : 'basic',
        item: parseInt(params.get('item') ?? '') || 0,
    }
}

/** A page or partial with its market and view, leaving the defaults out. */
export function seeding_url(path: string, params: Partial<SeedingParams>, extra: Record<string, string | number> = {}): string {
    const query = query_string({
        ...(params.market === 'deployment' ? { market: 'deployment' } : {}),
        ...(params.view === 'advanced' ? { view: 'advanced' } : {}),
        ...(params.item ? { item: params.item } : {}),
        ...extra,
    })
    return query ? `${path}?${query}` : path
}

/* ---- Lines: what is picked, in a link and in an order ---- */

export type SeedingLine = SeedingQuoteBody['lines'][number]

/** "i519" for an item, "f12" for a fit. */
export const line_key = (line: Pick<SeedingLine, 'type_id' | 'fitting_id'>): string =>
    line.fitting_id ? `f${line.fitting_id}` : `i${line.type_id}`

/** "i519:25,f12": a line without an amount asks for the suggested one. */
export const encode_lines = (lines: SeedingLine[]): string =>
    lines.map((line) => line.quantity ? `${line_key(line)}:${line.quantity}` : line_key(line)).join(',')

export function parse_line(key: string, quantity: number | null = null): SeedingLine | null {
    const match = /^([if])(\d{1,10})$/.exec(key)
    if (!match)
        return null
    const id = Number(match[2])
    return {
        ...(match[1] === 'i' ? { type_id: id } : { fitting_id: id }),
        quantity: quantity && quantity > 0 ? quantity : null,
    }
}

/** The lines of a link; anything unreadable and any repeat is left out. */
export function parse_lines(text: string | null): SeedingLine[] {
    const lines = new Map<string, SeedingLine>()
    for (const part of (text ?? '').split(',').slice(0, MAX_LINES)) {
        const [key, quantity] = part.split(':')
        const line = parse_line(key, parseInt(quantity ?? '') || null)
        if (line && !lines.has(key))
            lines.set(key, line)
    }
    return [...lines.values()]
}

/** What the pilot already brings, then the new picks: saving an order replaces its lines. */
export function merge_lines(own: SeedingOrder | undefined, picked: SeedingLine[]): SeedingLine[] {
    const mine: SeedingLine[] = (own?.lines ?? []).map(({ type_id, fitting_id, quantity }) => ({ type_id, fitting_id, quantity }))
    const keys = new Set(mine.map(line_key))
    return [...mine, ...picked.filter((line) => !keys.has(line_key(line)))]
}

/** The dialog's form: one `quantity_<key>` for each line, and how it gets there. */
export function read_order_form(form: FormData): { lines: SeedingLine[], haul: SeedingHaul } {
    const removed = String(form.get('remove') ?? '')
    const lines: SeedingLine[] = []
    for (const [name, value] of form.entries()) {
        const key = name.replace(/^quantity_/, '')
        if (key === name || key === removed)
            continue
        const line = parse_line(key, parseInt(String(value).replace(/[^\d]/g, '')) || null)
        if (line)
            lines.push(line)
    }
    return { lines, haul: form.get('haul') === 'self' ? 'self' : 'freight' }
}

/* ---- Numbers ---- */

/** 4401 as 4400, 683 as 680: the first two digits. */
export function plain_number(value: number): number {
    const step = 10 ** Math.max(0, Math.floor(Math.log10(Math.abs(value) || 1)) - 1)
    return Math.round(value / step) * step
}

/** Basic rounds (680, 890K); Advanced shows every digit (683, 894,000). */
export const seeding_number = (value: number | null | undefined, view: SeedingView): string | null =>
    value == null ? null :
    view === 'advanced' ? number_thousand_separator(value) :
    format_compact(plain_number(value))

export const seeding_isk = (value: number): string => format_isk(plain_number(value))

/** "+28%", or null when a price isn't known. */
export const markup_text = (markup: number | null | undefined): string | null =>
    markup == null ? null : `${markup > 0 ? '+' : ''}${number_thousand_separator(markup)}%`

export function days_text(t: Translate, row: Pick<SeedingRow, 'listed' | 'days_left'>): string {
    if (row.listed === 0)
        return t('seeding.sold_out')
    if (row.days_left == null || row.days_left > MANY_DAYS)
        return `${MANY_DAYS}+`
    if (row.days_left < 1)
        return '<1'
    return String(row.days_left)
}

/** The line under a name on a phone: "+28%, 6 days". */
export function phone_line(t: Translate, row: SeedingRow, with_days: boolean): string {
    const parts = [markup_text(row.markup)]
    if (with_days) {
        const days = days_text(t, row)
        parts.push(row.listed === 0 ? t('seeding.sold_out_line') : fill(t(days === '1' || days === '<1' ? 'seeding.days_one' : 'seeding.days'), { count: days }))
    }
    return parts.filter((part) => part !== null).join(', ')
}

/** "13 differ from the fit: 57% to 72% match", or null when none does. */
export function mismatch_text(t: Translate, mismatch: SeedingRow['mismatch']): string | null {
    if (!mismatch)
        return null
    const { count, low, high } = mismatch
    const match = low === high ? `${low}%` : fill(t('seeding.mismatch_range'), { low, high })
    return fill(t(count === 1 ? 'seeding.mismatch_one' : 'seeding.mismatch'), { count: number_thousand_separator(count), match })
}

/** "2 days left", counting a started day as a day. */
export const time_left = (t: Translate, expires_at: string, now: number = Date.now()): string =>
    counted(t, 'seeding.orders.days_left', Math.max(1, Math.ceil((new Date(expires_at).getTime() - now) / 86_400_000)))

/* ---- Rows ---- */

export interface SeedingRow {
    /** `line_key`: what the tick box picks. */
    key:        string
    name:       string
    icon:       string
    isk:        number
    markup:     number | null
    listed:     number
    /** How many we want here, when that is more than just having some. */
    wanted:     number | null
    /** Contracts with this fit's name and too little of it inside, and their match in percent. */
    mismatch:   { count: number, low: number, high: number } | null
    days_left:  number | null
    /** What the stock filters look for. */
    states:     string[]
    type:       string
    /** Tech for an item, doctrines for a fit. */
    groups:     string[]
    /** On the Basic list, but behind "Show more". */
    folded:     boolean
    on_the_way: { quantity: number, pilots: { character_id: number, character_name: string }[] } | null
}

export const RUNNING_LOW_DAYS = 7
export const ITEM_STATES = ['low', 'sold_out', 'overpriced'] as const
export const FIT_STATES = ['on_contract', 'missing'] as const
export const ITEM_TYPES = ['hull', 'high_slot', 'medium_slot', 'low_slot', 'consumable', 'drone', 'rig', 'other'] as const
export const ITEM_TECH = ['t1', 't2', 'faction', 'deadspace', 'other'] as const

/** Home only asks for one of each fit, which "Missing" already says. */
const amount_wanted = (wanted: number | null | undefined): number | null => (wanted && wanted > 1 ? wanted : null)

export function item_row(item: SeedingItem): SeedingRow {
    const days = item.days_left ?? null
    const states = [
        item.listed > 0 && days !== null && days < RUNNING_LOW_DAYS && 'low',
        item.listed === 0 && 'sold_out',
        item.overpriced && 'overpriced',
    ].filter((state) => state !== false)
    return {
        key: `i${item.type_id}`,
        name: item.item_name,
        icon: get_item_icon(item.type_id, 64),
        isk: item.isk_30d,
        markup: item.markup_30d ?? null,
        listed: item.listed,
        wanted: amount_wanted(item.wanted),
        mismatch: null,
        days_left: days,
        states,
        type: item.item_type,
        groups: [item.tech],
        // An amount someone set is wanted whether or not it pays.
        folded: item.loses_isk && amount_wanted(item.wanted) === null,
        on_the_way: null,
    }
}

export function fit_row(fit: SeedingFit): SeedingRow {
    return {
        key: `f${fit.fitting_id}`,
        name: short_fit_name(fit.fitting_name),
        icon: get_item_icon(fit.ship_id, 64),
        isk: fit.isk_30d,
        markup: fit.markup_30d ?? null,
        listed: fit.listed,
        wanted: amount_wanted(fit.wanted),
        mismatch: fit.mismatched ? { count: fit.mismatched, low: fit.match_low ?? 0, high: fit.match_high ?? 0 } : null,
        days_left: fit.days_left ?? null,
        states: [fit.listed > 0 && 'on_contract', fit.missing && 'missing'].filter((state) => state !== false),
        type: '',
        groups: fit.doctrines,
        // An amount someone set is wanted whether or not it sells.
        folded: fit.sold_30d === 0 && amount_wanted(fit.wanted) === null,
        on_the_way: null,
    }
}

/**
 * The rows with what other pilots bring. What the viewer already brings leaves
 * the Basic list: it is in the order above it.
 */
export function rows_with_orders(rows: SeedingRow[], orders: SeedingOrder[], view: SeedingView): SeedingRow[] {
    const own = new Set(orders.filter((order) => order.is_mine).flatMap((order) => order.lines.map(line_key)))
    return rows
        .filter((row) => view === 'advanced' || !own.has(row.key))
        .map((row) => {
            const bringing = orders.flatMap((order) => order.lines
                .filter((line) => line_key(line) === row.key)
                .map((line) => ({ order, quantity: line.quantity })))
            if (!bringing.length)
                return row
            return {
                ...row,
                on_the_way: {
                    quantity: bringing.reduce((sum, { quantity }) => sum + quantity, 0),
                    pilots: bringing.map(({ order: { character_id, character_name } }) => ({ character_id, character_name })),
                },
            }
        })
}

/** Each tab shows the orders that bring its kind of thing; the viewer's own is on both. */
export const orders_for_tab = (orders: SeedingOrder[], tab: 'items' | 'fits'): SeedingOrder[] =>
    orders.filter((order) => order.is_mine || order.lines.some((line) => tab === 'fits' ? line.fitting_id : line.type_id))

/** The system a sentence names: "Amamake". */
export const market_name = (t: Translate, market: SeedingMarket): string =>
    market.name || t(market.key === 'deployment' ? 'seeding.deployment' : 'seeding.staging')
