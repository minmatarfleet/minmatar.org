/** What the Sell tab of Buyback shows: the items we take, and the offer for a paste (#4079). */
import type { BuybackAcceptedItem, BuybackAppraisalLine, BuybackDemandProduct, BuybackSettings } from '@dtypes/api.minmatar.org'
import type { DisplayItem } from '@dtypes/layout_components'
import { buyback_ore_base, ore_variant_family } from '@helpers/buyback_ore'

export const BUYBACK_CATEGORIES = ['ore', 'p1', 'p2', 'p3', 'p4', 'ice'] as const
export type BuybackCategory = (typeof BUYBACK_CATEGORIES)[number]

/** How many ordered ships an open item shows before "16 more". */
export const DEMAND_PRODUCTS_SHOWN = 3

/** Offers this long get the smaller figure, so they stay on one line. */
const LONG_OFFER = 10_000_000_000

/** 0.95 as "95%", 0.925 as "92.5%". */
export function rate_percent(rate: number | null | undefined): string {
    if (rate == null) return '—'
    return `${Number((rate * 100).toFixed(2))}%`
}

/** The parts of a paste. `offer` is whole ISK, as the contract takes it. */
export interface BuybackOffer {
    offer:          number
    is_long:        boolean
    /** Largest total first. */
    accepted:       BuybackAppraisalLine[]
    /** Items we know and don't buy, as well as those we had no price for. */
    left_out:       BuybackAppraisalLine[]
    /** Items we buy, but not while their Jita price is far above usual. */
    jumped:         BuybackAppraisalLine[]
    /** Lines whose name is no item in EVE. */
    unknown:        BuybackAppraisalLine[]
}

export function buyback_offer(lines: BuybackAppraisalLine[], offer_total: number): BuybackOffer {
    const accepted = lines
        .filter((line) => line.accepted)
        .sort((a, b) => (b.line_total ?? 0) - (a.line_total ?? 0) || a.name.localeCompare(b.name))
    const refused = lines.filter((line) => !line.accepted)
    const offer = accepted.length > 0 ? Math.floor(offer_total) : 0
    return {
        offer,
        is_long: offer >= LONG_OFFER,
        accepted,
        left_out: refused.filter((line) => line.type_id != null && line.price_jump == null),
        jumped: refused.filter((line) => line.price_jump != null),
        unknown: refused.filter((line) => line.type_id == null),
    }
}

/** The kinds of one ore are wanted for the same ships: each ship once, most ordered first. */
export function merge_demand_products(items: Pick<BuybackAcceptedItem, 'demand_products'>[]): BuybackDemandProduct[] {
    const by_id = new Map<number, BuybackDemandProduct>()
    for (const product of items.flatMap((item) => item.demand_products ?? [])) {
        const known = by_id.get(product.type_id)
        if (!known || known.quantity < product.quantity) by_id.set(product.type_id, product)
    }
    return [...by_id.values()].sort((a, b) => b.quantity - a.quantity || a.name.localeCompare(b.name))
}

const by_demand_then_name = (a: DisplayItem, b: DisplayItem) =>
    Number(Boolean(b.in_demand)) - Number(Boolean(a.in_demand)) || a.name.localeCompare(b.name)

const single = (item: BuybackAcceptedItem): DisplayItem => ({
    type_id: item.type_id,
    name: item.name,
    in_demand: Boolean(item.in_demand),
    demand_products: merge_demand_products([item]),
})

/** Every grade of an ore on one row; an ore we take in one grade only keeps its full name. */
function ore_items(items: BuybackAcceptedItem[]): DisplayItem[] {
    const families = new Map<string, BuybackAcceptedItem[]>()
    for (const item of items) {
        const family = ore_variant_family(item.name) ?? item.name
        families.set(family, [...families.get(family) ?? [], item])
    }
    return [...families].flatMap(([family, kinds]) => {
        if (kinds.length < 2 && !buyback_ore_base(`Compressed ${family}`)) return kinds.map(single)
        const variants = kinds.slice().sort((a, b) => a.name.localeCompare(b.name))
        const plain = variants.find((kind) => kind.name === `Compressed ${family}`) ?? variants[0]
        return [{
            type_id: plain.type_id,
            name: family,
            variants,
            in_demand: variants.some((kind) => Boolean(kind.in_demand)),
            demand_products: merge_demand_products(variants),
        }]
    })
}

/** What we buy, a column for each category that has something, in demand first. */
export function buyback_groups(items: BuybackSettings['accepted_items']): { category: BuybackCategory, items: DisplayItem[] }[] {
    return BUYBACK_CATEGORIES
        .map((category) => {
            const taken = items.filter((item) => item.category === category)
            return { category, items: (category === 'ore' ? ore_items(taken) : taken.map(single)).sort(by_demand_then_name) }
        })
        .filter((group) => group.items.length > 0)
}

/** The two paste boxes: beside the rates, and in the phone's drawer. */
export const BUYBACK_PASTE_FORMS = { page: 'buyback-paste', drawer: 'buyback-paste-drawer' } as const
export type BuybackPasteFormId = (typeof BUYBACK_PASTE_FORMS)[keyof typeof BUYBACK_PASTE_FORMS]

/** Where a paste that got no answer says why: under the box it came from, which keeps its text. */
export function paste_error_target(form_id: string | null): string {
    const form = Object.values(BUYBACK_PASTE_FORMS).find((id) => id === form_id) ?? BUYBACK_PASTE_FORMS.page
    return `#${form}-error`
}
