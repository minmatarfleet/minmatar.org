/**
 * The Supply Chain pages (docs/design/supply-chain/README.md): their tabs, the
 * ways each kind of product moves, and how amounts are written.
 */
import type { ProductInsights, ProductMovedItem } from '@dtypes/api.minmatar.org'
import { format_compact, number_thousand_separator, type CompactFormat } from '@helpers/numbers'

export const PRODUCT_TABS = ['ships', 'components', 'materials'] as const
export type ProductTab = (typeof PRODUCT_TABS)[number]
export type ProductWay = 'market' | 'contracts' | 'orders' | 'builds' | 'buyback'
/** One way, or all of them together. */
export type ProductView = 'all' | ProductWay

/** In the order the server sends them, which is the order the bars are drawn in. */
export const PRODUCT_WAYS: Record<ProductTab, readonly ProductWay[]> = {
    ships: ['market', 'contracts', 'orders'],
    components: ['market', 'contracts', 'builds'],
    materials: ['market', 'buyback'],
}

const KINDS = {
    ships: ['frigate', 'destroyer', 'cruiser', 'battlecruiser', 'battleship', 'capital', 'other'],
    components: ['capital_part', 'core_part', 'reaction', 'fuel_block', 'rig', 'other'],
    materials: ['mineral', 'ice', 'planetary', 'other'],
} as const satisfies Record<ProductTab, readonly string[]>
export type ProductKind = (typeof KINDS)[ProductTab][number]
export const PRODUCT_KINDS: Record<ProductTab, readonly ProductKind[]> = KINDS

/**
 * The chart colours of these two pages only, so they aren't tokens. Checked for
 * colour blindness on the page's background; a tab never uses the same one twice.
 */
export const WAY_COLOURS: Record<ProductWay, string> = {
    market: '#3f7ff0',
    contracts: '#cc9000',
    buyback: '#cc9000',
    orders: '#d1569f',
    builds: '#d1569f',
}

export const read_product_tab = (value: string | null): ProductTab =>
    PRODUCT_TABS.find((tab) => tab === value) ?? 'ships'

export const products_path = (tab: ProductTab): string =>
    tab === 'ships' ? '/industry/products/' : `/industry/products/?tab=${tab}`

/** One decimal for billions, none for millions: 79.5B, 424M. */
const ISK_MOVED: CompactFormat = {
    tiers: [
        { min: 1e12, divisor: 1e12, digits: 1, suffix: 'T' },
        { min: 1e9, divisor: 1e9, digits: 1, suffix: 'B' },
        { min: 1e6, divisor: 1e6, digits: 0, suffix: 'M' },
        { min: 1e3, divisor: 1e3, digits: 0, suffix: 'k' },
    ],
    small: 'plain',
}

/** 5.7M, 283M, 130k, 47.5k; whole numbers under 10,000. */
const UNITS_MOVED: CompactFormat = {
    tiers: [
        { min: 1e9, divisor: 1e9, digits: 1, suffix: 'B' },
        { min: 1e7, divisor: 1e6, digits: 0, suffix: 'M' },
        { min: 1e6, divisor: 1e6, digits: 1, suffix: 'M' },
        { min: 1e5, divisor: 1e3, digits: 0, suffix: 'k' },
        { min: 1e4, divisor: 1e3, digits: 1, suffix: 'k' },
    ],
    small: 'plain',
    trim_zeros: true,
}

/** A number and the letter after it, which the pages draw lighter. */
export interface Amount {
    number: string
    letter: string
}

const split = (text: string): Amount => {
    const letter = /[A-Za-z]$/.exec(text)?.[0] ?? ''
    return { number: letter ? text.slice(0, -1) : text, letter }
}

export const isk_amount = (isk: number): Amount => split(format_compact(isk, ISK_MOVED))

export const units_amount = (units: number): Amount =>
    units < 9999.5 ? { number: number_thousand_separator(Math.round(units)), letter: '' } : split(format_compact(units, UNITS_MOVED))

export const amount_text = ({ number, letter }: Amount): string => (letter ? `${number} ${letter}` : number)

/** ISK and units of one product by view, for a row that shows any of them. */
export function figures_by_view({ moved }: Pick<ProductMovedItem, 'moved'>): Record<string, { isk: number; units: number }> {
    return Object.fromEntries([
        ['all', { isk: moved.isk, units: moved.units }],
        ...moved.ways.map(({ way, isk, units }) => [way, { isk, units }]),
    ])
}

/** Products of a tab by the ISK they move, the most first; ties by name. */
export const products_of_tab = (products: ProductMovedItem[], tab: ProductTab): ProductMovedItem[] =>
    products
        .filter((product) => product.tab === tab)
        .sort((a, b) => b.moved.isk - a.moved.isk || a.name.localeCompare(b.name))

/** The two columns of a product's page, which its partial replaces. */
export const PRODUCT_MAIN = 'product-main'
export const PRODUCT_ASIDE = 'product-aside'

/** Where the figures of a product's page are. */
export type InsightsState =
    | { status: 'ready'; insights: ProductInsights }
    | { status: 'signed_out' }
    /** Signed in, but not a member: the names and the recipe only. */
    | { status: 'hidden' }
    | { status: 'loading'; poll_url: string }
    | { status: 'slow' }
    | { status: 'error'; error: Error; delay: number; partial_url: string }

/** The figures are worked out in the background on a cold cache; a page asks this often, then stops. */
const MAX_ATTEMPTS = 12

export async function load_insights(
    fetch_insights: () => Promise<ProductInsights>,
    { partial_url, attempt = 0, delay = 0 }: { partial_url: string; attempt?: number; delay?: number },
): Promise<InsightsState> {
    try {
        const insights = await fetch_insights()
        if (insights.ready) return { status: 'ready', insights }
        return attempt < MAX_ATTEMPTS ? { status: 'loading', poll_url: next_attempt(partial_url, attempt) } : { status: 'slow' }
    } catch (error) {
        const caught = error as Error
        return caught.cause === 403 ? { status: 'hidden' } : { status: 'error', error: caught, delay, partial_url }
    }
}

/** The address to ask next while the server works the figures out; null once we stop asking. */
export const poll_url = (partial_url: string, attempt: number): string | null =>
    attempt < MAX_ATTEMPTS ? next_attempt(partial_url, attempt) : null

const next_attempt = (partial_url: string, attempt: number): string =>
    `${partial_url}${partial_url.includes('?') ? '&' : '?'}attempt=${attempt + 1}`
