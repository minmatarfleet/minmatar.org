/** Buyback's Sell tab: what we buy, and the answers to a paste. Sample prices. */
import type { BuybackAcceptedItem, BuybackAppraisal, BuybackAppraisalLine, BuybackDemandProduct, BuybackSettings } from '@dtypes/api.minmatar.org'

const ships: BuybackDemandProduct[] = [
    { type_id: 24694, name: 'Maelstrom', quantity: 400, is_ship: true },
    { type_id: 644, name: 'Typhoon', quantity: 350, is_ship: true },
    { type_id: 24702, name: 'Hurricane', quantity: 300, is_ship: true },
    { type_id: 587, name: 'Rifter', quantity: 250, is_ship: true },
    { type_id: 22456, name: 'Sabre', quantity: 40, is_ship: true },
]

const item = (type_id: number, name: string, category: string, demand_products: BuybackDemandProduct[] = []): BuybackAcceptedItem => ({
    type_id,
    name,
    category,
    in_demand: demand_products.length > 0,
    demand_products,
    demand_status: demand_products.length > 0 ? 'high' : 'surplus',
    demand_quantity: 0,
    stockpile_quantity: 0,
})

export const settings = {
    active: true,
    assignee_name: 'Minmatar Extraction Company',
    assignee_type: 'corporation',
    location: null,
    locations: [
        { location_id: 1, name: 'Amo - Minmatar Ore Reprocessing', short_name: 'Amo', type_id: 35835 },
        { location_id: 2, name: 'Gukarla - Hydra Freeport', short_name: 'Gukarla', type_id: 35826 },
    ],
    rate_rules: { demand_jita_buy: 0.95, surplus_jita_buy: 0.9, ore_refine: 0.85 },
    accepted_items: [
        item(62516, 'Compressed Veldspar', 'ore', ships),
        item(62517, 'Compressed Veldspar II-Grade', 'ore', ships),
        item(2393, 'Bacteria', 'p1'),
        item(2463, 'Nanites', 'p2', ships.slice(0, 2)),
        item(3725, 'Livestock', 'p2'),
    ],
} as unknown as BuybackSettings

const bought = (type_id: number, name: string, quantity: number, jita_buy: number, rate: number): BuybackAppraisalLine => ({
    type_id,
    name,
    quantity,
    accepted: true,
    jita_buy,
    rate,
    rate_reason: rate === 0.95 ? 'supply_chain_import' : 'surplus',
    unit_price: jita_buy * rate,
    line_total: jita_buy * rate * quantity,
} as BuybackAppraisalLine)

const refused = (type_id: number | null, name: string, quantity: number, price_jump: number | null = null): BuybackAppraisalLine => ({
    type_id,
    name,
    quantity,
    price_jump,
    accepted: false,
    jita_buy: null,
    rate: null,
    rate_reason: null,
    unit_price: null,
    line_total: null,
} as BuybackAppraisalLine)

const answer = (lines: BuybackAppraisalLine[]) => ({
    lines,
    offer_total: lines.reduce((total, line) => total + (line.line_total ?? 0), 0),
} as BuybackAppraisal)

const kept = [bought(2393, 'Bacteria', 12000, 500, 0.9), bought(2463, 'Nanites', 3200, 10000, 0.95)]

export const offer = answer([...kept, refused(34, 'Tritanium', 250000), refused(null, 'Compresed Scordite', 12)])
export const jumped = answer([...kept, refused(3725, 'Livestock', 900, 0.35), refused(34, 'Tritanium', 250000)])
export const only_jumped = answer([refused(3725, 'Livestock', 900, 0.35)])
export const nothing_bought = answer([refused(34, 'Tritanium', 250000)])
export const long_offer = answer([bought(2463, 'Nanites', 12_000_000, 10000, 0.95)])
