// Fixtures for the Supply Chain pages (rust/stories/features/industry/Product*.stories.ts and their unit tests).
// Pilots and figures are made up.
import type { Product, ProductInsights, ProductListItem, ProductMovedItem } from '@dtypes/api.minmatar.org'
import { builders } from './industry'

const B = 1_000_000_000
const M = 1_000_000

type WaySeed = [way: string, units: number, isk: number]

const moved = (ways: WaySeed[]): ProductMovedItem['moved'] => ({
    isk: ways.reduce((sum, [, , isk]) => sum + isk, 0),
    units: ways.reduce((sum, [, units]) => sum + units, 0),
    ways: ways.map(([way, units, isk]) => ({ way, units, isk })),
})

const item = (id: number, type_id: number, name: string, tab: string, kind: string, ways: WaySeed[]): ProductMovedItem =>
    ({ id, type_id, name, tab, kind, moved: moved(ways) })

const ship = (id: number, type_id: number, name: string, kind: string, market: [number, number], contracts: [number, number], orders: [number, number]) =>
    item(id, type_id, name, 'ships', kind, [['market', ...market], ['contracts', ...contracts], ['orders', ...orders]])

export const products_moved: ProductMovedItem[] = [
    ship(1, 644, 'Typhoon', 'battleship', [65, 9.8 * B], [69, 17.8 * B], [478, 69.1 * B]),
    ship(2, 24702, 'Hurricane', 'battlecruiser', [200, 8.1 * B], [3, 200 * M], [280, 19.8 * B]),
    ship(3, 19720, 'Revelation', 'capital', [0, 0], [12, 42 * B], [0, 0]),
    ship(4, 626, 'Vexor', 'cruiser', [436, 5.6 * B], [8, 299 * M], [0, 0]),
    ship(5, 17920, 'Bhaalgorn', 'battleship', [2, 2.7 * B], [0.33, 1.1 * B], [1, 1.2 * B]),
    ship(6, 587, 'Rifter', 'frigate', [0, 0], [0, 0], [0, 0]),
    item(7, 57479, 'Core Temperature Regulator', 'components', 'core_part', [['market', 40, 210 * M], ['contracts', 0, 0], ['builds', 6779, 23.9 * B]]),
    item(8, 21013, 'Capital Drone Bay', 'components', 'capital_part', [['market', 0, 0], ['contracts', 0, 0], ['builds', 138, 1.1 * B]]),
    item(9, 35, 'Pyerite', 'materials', 'mineral', [['market', 280 * M, 4.2 * B], ['buyback', 1.32 * B, 19.9 * B]]),
    item(10, 17887, 'Oxygen Isotopes', 'materials', 'ice', [['market', 4.1 * M, 3.2 * B], ['buyback', 0, 0]]),
]

/** Enough ships that some wait for the pilot to scroll. */
export const products_moved_many: ProductMovedItem[] = Array.from({ length: 45 }, (_, index) =>
    ship(100 + index, 587, `Hull ${String(index + 1).padStart(2, '0')}`, 'frigate', [90 - index, (90 - index) * 10 * M], [1, 20 * M], [0, 0]))

export const products_names: ProductListItem[] = products_moved.map(({ id, type_id, name, tab, kind }) => ({
    id, type_id, name, tab, kind,
    strategy: 'produced', volume: null, blueprint_or_reaction_type_id: null, supplied_for: [], supplies: [],
}))

const product = (over: Partial<Product> & Pick<Product, 'id' | 'type_id' | 'name' | 'tab' | 'kind'>): Product => ({
    strategy: 'produced',
    volume: 115_000,
    blueprint_or_reaction_type_id: over.type_id + 1,
    supplied_for: [],
    supplies: [],
    made_from: [],
    units_per_run: 1,
    character_producers: [],
    corporation_producers: [],
    ...over,
})

type MaterialSeed = [type_id: number, name: string, quantity: number, product_id: number | null]
const made_from = (rows: MaterialSeed[]): Product['made_from'] => rows.map(([type_id, name, quantity, product_id]) => ({ type_id, name, quantity, product_id }))

export const product_ship: Product = product({
    id: 4, type_id: 626, name: 'Vexor', tab: 'ships', kind: 'cruiser',
    made_from: made_from([
        [34, 'Tritanium', 540_000, 11], [35, 'Pyerite', 180_000, 9], [36, 'Mexallon', 36_000, 12], [37, 'Isogen', 10_000, null],
        [38, 'Nocxium', 1_500, null], [39, 'Zydrine', 350, null], [40, 'Megacyte', 140, null],
    ]),
})
export const product_component: Product = product({
    id: 8, type_id: 21013, name: 'Capital Drone Bay', tab: 'components', kind: 'capital_part',
    made_from: made_from([[35, 'Pyerite', 90_000, 9], [34, 'Tritanium', 24_375, 11], [57457, 'Reinforced Carbon Fiber', 100, null]]),
})
export const product_material: Product = product({
    id: 9, type_id: 35, name: 'Pyerite', tab: 'materials', kind: 'mineral', strategy: 'harvested', blueprint_or_reaction_type_id: null,
})

const MONDAY = Date.UTC(2026, 8, 28)
const WEEK = 7 * 86_400_000
const weeks = (rows: number[][]): ProductInsights['weekly'] => rows.map((isk, index) => ({ week_start: new Date(MONDAY + index * WEEK).toISOString(), isk }))
const pilots = (units: number[]): ProductInsights['builders'] => units.map((count, index) => {
    const pilot = builders[index % builders.length]
    return { character_id: pilot.id, character_name: pilot.name, units: count }
})
const figures = (id: number, over: Partial<ProductInsights>): ProductInsights => {
    const { tab, kind, moved } = products_moved.find((row) => row.id === id) as ProductMovedItem
    return {
        ready: true, generated_at: '2026-12-27T18:00:00Z', tab, kind, moved, weekly: [], builders: [], used_in: [], mined_from: [],
        for_sale: { market_units: 0, lowest_price: null, contracts: null }, needed: [], ...over,
    }
}

export const insights_ship: ProductInsights = figures(4, {
    weekly: weeks([1.5, 1.6, 1.8, 0.7, 1.3, 1.8, 0.4, 0.8, 0, 1.2, 2.1, 0.58, 2.7].map((isk, index) => [isk * B, index % 3 === 2 ? 0.2 * B : 0, 0])),
    builders: pilots([31, 26, 14, 12, 7, 5, 2]),
    for_sale: { market_units: 43, lowest_price: 13_400_000, contracts: 6 },
    needed: [{ order_id: 3531, units: 12, needed_by: '2027-01-04', system_name: 'Amamake' }],
})
export const insights_component: ProductInsights = figures(8, {
    weekly: weeks(Array.from({ length: 13 }, (_, index) => [0, 0, (index * 53 % 400) * M])),
    builders: pilots([160, 132]),
    used_in: [
        { type_id: 23757, name: 'Archon', units: 30, product_id: 13 },
        { type_id: 24483, name: 'Nidhoggur', units: 30, product_id: null },
        { type_id: 37604, name: 'Apostle', units: 5, product_id: null },
    ],
    for_sale: { market_units: 38, lowest_price: 6_810_000, contracts: null },
})
export const insights_material: ProductInsights = figures(9, {
    weekly: weeks(Array.from({ length: 13 }, (_, index) => [0.3 * B, (index * 7 % 5) * 1.5 * B])),
    used_in: [{ type_id: 24694, name: 'Maelstrom', units: 985_000, product_id: 14 }, { type_id: 644, name: 'Typhoon', units: 630_000, product_id: 1 }],
    mined_from: [{ type_id: 1224, name: 'Pyroxeres', units: 100 }, { type_id: 18, name: 'Plagioclase', units: 1_166 }],
})
export const insights_quiet: ProductInsights = figures(6, {
    weekly: weeks(Array.from({ length: 13 }, () => [0, 0, 0])),
    for_sale: { market_units: 0, lowest_price: null, contracts: 0 },
})
