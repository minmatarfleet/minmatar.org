// Fixtures for the Industry feature stories (rust/stories/features/industry/).
// Typed with the blocks' own prop types so `npm run check` fails when the API or the props change.
import type {
    BuildIdea,
    BuildImprovements,
    BuildItem,
    BuildLocation, BuildMarketChoice,
    BuildPart,
    BuildProfit,
    BuybackHistoryRow,
    FreightContract,
    LoyaltyBuyOptions,
    LoyaltyCurrency,
    LoyaltyMarketOrder,
    LoyaltyOffer,
    LoyaltyPurchase,
    OrderFitting,
    Product,
    ProductBuild,
    ProductBuildMaterial,
    ProductInsights,
    ProductOrderLine,
    ProductRunningJob,
    PlanStage, SavedPlan, SavedPlanSummary,
} from '@dtypes/api.minmatar.org'
import type { BuildChoice } from '@helpers/build_profit'
import type { CargoItem, IndustryOrderUI, OrderLocation } from '@dtypes/layout_components'
import { EVE } from '../../stories/_controls'

// Dates are relative to "now" so deadlines and claim windows stay in the state the story is about.
const DAY = 86_400_000
const HOUR = 3_600_000
export const iso_from_now = (ms: number): string => new Date(Date.now() + ms).toISOString()
export const day_from_now = (days: number): string => iso_from_now(days * DAY).slice(0, 10)

// ---------------------------------------------------------------------------
// People
// ---------------------------------------------------------------------------
export const builders = [
    { id: EVE.character_id, name: EVE.character_name },
    { id: 2112954533, name: 'Rattini Pilot' },
    { id: 2112954534, name: 'Hek Roamer' },
    { id: 2112954535, name: 'Amamake Defender' },
    { id: 2112954536, name: 'Auga Hauler' },
    { id: 2112954537, name: 'Vard Miner' },
]
const [kel, rattini, hek, amamake, auga, vard] = builders

// Freight route settings: rust/fixtures/features/freight-settings.ts.
// Freight quotes, destinations and standard routes: rust/fixtures/features/freight.ts.


// ---------------------------------------------------------------------------
// Product build (one run at Jita prices): ProductBuildCost, ProductBuildMaterials
// ---------------------------------------------------------------------------
type MaterialSeed = [type_id: number, name: string, quantity: number, unit_price: number | null, strategy: string | null, product_id?: number]

const TRITANIUM = 34
const PYERITE = 35
const MEXALLON = 36
const ISOGEN = 37
const NOCXIUM = 38
const ZYDRINE = 39
const MEGACYTE = 40

const material = ([type_id, name, quantity, unit_price, strategy, product_id]: MaterialSeed): ProductBuildMaterial => ({
    type_id,
    name,
    quantity,
    unit_price,
    line_cost: unit_price === null ? null : Math.round(unit_price * quantity),
    strategy,
    industry_product_id: product_id ?? null,
})

const make_build = (
    seed: Pick<ProductBuild, 'product_id' | 'type_id' | 'blueprint_type_id' | 'activity'>
        & Partial<Pick<ProductBuild, 'products_per_run' | 'time_seconds' | 'invention' | 'invention_cost'>>
        & { sell_price: number | null; materials: MaterialSeed[] },
): ProductBuild => {
    const materials = seed.materials.map(material)
    const complete = materials.every(line => line.line_cost !== null)
    const material_cost = complete ? materials.reduce((sum, line) => sum + (line.line_cost ?? 0), 0) : null
    const products_per_run = seed.products_per_run ?? 1
    const margin = material_cost !== null && seed.sell_price !== null
        ? seed.sell_price * products_per_run - material_cost - (seed.invention_cost ?? 0)
        : null
    return {
        product_id: seed.product_id,
        type_id: seed.type_id,
        blueprint_type_id: seed.blueprint_type_id,
        activity: seed.activity,
        products_per_run,
        time_seconds: seed.time_seconds ?? 0,
        sell_price: seed.sell_price,
        materials,
        prices_complete: complete && seed.sell_price !== null,
        material_cost,
        margin,
        invention: seed.invention ?? null,
        invention_cost: seed.invention_cost ?? null,
    }
}

/** A Rifter: cheap T1 frigate, every material priced and tracked in-house. */
export const build_rifter: ProductBuild = make_build({
    product_id: 4001,
    type_id: EVE.rifter_type_id,
    blueprint_type_id: 691,
    activity: 'manufacturing',
    sell_price: 520_000,
    time_seconds: 6_000,
    materials: [
        [TRITANIUM, 'Tritanium', 22_222, 4.1, 'harvested', 3001],
        [PYERITE, 'Pyerite', 6_667, 10.2, 'harvested', 3002],
        [MEXALLON, 'Mexallon', 1_667, 72.5, 'produced', 3003],
        [ISOGEN, 'Isogen', 222, 118, 'imported'],
    ],
})

/** A Hurricane: bigger run, long build time, one input bought from Jita. */
export const build_hurricane: ProductBuild = make_build({
    product_id: 4002,
    type_id: 24702,
    blueprint_type_id: 24703,
    activity: 'manufacturing',
    sell_price: 71_400_000,
    time_seconds: 3 * 86_400 + 4 * 3_600 + 20 * 60,
    materials: [
        [TRITANIUM, 'Tritanium', 2_333_334, 4.1, 'harvested', 3001],
        [PYERITE, 'Pyerite', 466_667, 10.2, 'harvested', 3002],
        [MEXALLON, 'Mexallon', 116_667, 72.5, 'produced', 3003],
        [ISOGEN, 'Isogen', 23_334, 118, 'imported', 3004],
        [NOCXIUM, 'Nocxium', 3_889, 760, 'imported', 3005],
        [ZYDRINE, 'Zydrine', 778, 1_450, 'imported'],
        [MEGACYTE, 'Megacyte', 389, 2_240, null],
    ],
})

/** A Wolf: T2 hull built from a Rifter, with an invention cost taken off the margin. */
export const build_wolf: ProductBuild = make_build({
    product_id: 4003,
    type_id: 11371,
    blueprint_type_id: 11372,
    activity: 'manufacturing',
    sell_price: 38_900_000,
    time_seconds: 2 * 86_400 + 2 * 3_600,
    invention_cost: 2_150_000,
    invention: {
        kind: 'invention',
        source_name: 'Rifter Blueprint',
        decryptor_name: null,
        chance: 0.34,
        runs_per_copy: 1,
        copy_me: 2,
        copy_te: 4,
        cost_per_unit: 2_150_000,
        sources: [],
    },
    materials: [
        [EVE.rifter_type_id, 'Rifter', 1, 520_000, 'produced', 4001],
        [TRITANIUM, 'Tritanium', 120_000, 4.1, 'harvested', 3001],
        [PYERITE, 'Pyerite', 48_000, 10.2, 'harvested', 3002],
        [MEXALLON, 'Mexallon', 12_000, 72.5, 'produced', 3003],
        [ISOGEN, 'Isogen', 6_400, 118, 'imported', 3004],
        [NOCXIUM, 'Nocxium', 1_800, 760, null],
    ],
})

/** Zydrine has no Jita price yet: the cost total, margin and hint go unknown. */
export const build_missing_prices: ProductBuild = make_build({
    ...build_hurricane,
    sell_price: 71_400_000,
    materials: [
        [TRITANIUM, 'Tritanium', 2_333_334, 4.1, 'harvested', 3001],
        [PYERITE, 'Pyerite', 466_667, 10.2, 'harvested', 3002],
        [ISOGEN, 'Isogen', 23_334, 118, 'imported', 3004],
        [ZYDRINE, 'Zydrine', 778, null, 'imported'],
        [MEGACYTE, 'Megacyte', 389, null, null],
    ],
})

/** Minerals spiked: building loses ISK. */
export const build_loss_making: ProductBuild = make_build({
    ...build_hurricane,
    sell_price: 41_000_000,
    materials: [
        [TRITANIUM, 'Tritanium', 2_333_334, 9.8, 'harvested', 3001],
        [PYERITE, 'Pyerite', 466_667, 24, 'harvested', 3002],
        [MEXALLON, 'Mexallon', 116_667, 190, 'produced', 3003],
        [ISOGEN, 'Isogen', 23_334, 260, 'imported', 3004],
        [NOCXIUM, 'Nocxium', 3_889, 1_480, 'imported', 3005],
        [ZYDRINE, 'Zydrine', 778, 3_100, 'imported'],
    ],
})

/** A batch product: one run makes 100 units. */
export const build_batch: ProductBuild = make_build({
    product_id: 4004,
    type_id: 28668,
    blueprint_type_id: 28669,
    activity: 'manufacturing',
    products_per_run: 100,
    sell_price: 1_850,
    time_seconds: 25 * 60,
    materials: [
        [TRITANIUM, 'Tritanium', 1_500, 4.1, 'harvested', 3001],
        [PYERITE, 'Pyerite', 380, 10.2, 'harvested', 3002],
        [MEXALLON, 'Mexallon', 40, 72.5, 'produced', 3003],
    ],
})

/** A blueprint with an empty bill of materials (SDE gap). */
export const build_no_materials: ProductBuild = make_build({
    product_id: 4005,
    type_id: 11999,
    blueprint_type_id: 12000,
    activity: 'manufacturing',
    sell_price: null,
    materials: [],
})

// ---------------------------------------------------------------------------
// Product insights: ProductBuildQueue
// ---------------------------------------------------------------------------
const order_line = (
    order_id: number,
    code: string,
    who: { id: number; name: string } | null,
    over: Partial<ProductOrderLine>,
): ProductOrderLine => ({
    order_id,
    public_short_code: code,
    character_id: who?.id ?? null,
    character_name: who?.name ?? '',
    created_at: iso_from_now(-6 * DAY),
    needed_by: day_from_now(5),
    fulfilled_at: null,
    quantity: 10,
    assigned: 0,
    delivered: 0,
    ...over,
})

const running_job = (who: { id: number; name: string }, corporation_name: string, units: number, ends_in: number): ProductRunningJob => ({
    character_id: who.id,
    character_name: who.name,
    corporation_name,
    units,
    ends_at: iso_from_now(ends_in),
})

const insights_base = (orders: ProductOrderLine[], running: ProductRunningJob[]): ProductInsights => {
    const open = orders.filter(order => !order.fulfilled_at)
    const open_units = open.reduce((sum, order) => sum + order.quantity, 0)
    const open_assigned_units = open.reduce((sum, order) => sum + order.assigned, 0)
    const open_delivered_units = open.reduce((sum, order) => sum + order.delivered, 0)
    const running_units = running.reduce((sum, job) => sum + job.units, 0)
    return {
        ready: true,
        generated_at: iso_from_now(-35 * 60_000),
        is_ship: true,
        window_days: 90,
        recent_days: 30,
        unit_price: 71_400_000,
        built: {
            units_30d: 58,
            units_90d: 171,
            jobs_90d: 38,
            builders_90d: 5,
            running_units,
            running_jobs: running.length,
            last_built_at: iso_from_now(-9 * HOUR),
        },
        builders: [],
        corporations: [],
        running,
        orders: {
            open_orders: open.length,
            open_units,
            open_assigned_units,
            open_delivered_units,
            ordered_units_90d: 240,
            recent: orders,
        },
        sales: {
            market_units_30d: 12,
            market_units_90d: 31,
            contract_units_30d: 44,
            contract_units_90d: 120,
            listed_units: 18,
            lowest_listed_price: 69_900_000,
            outstanding_contracts: 3,
            locations: [],
        },
        hangars: null,
        losses: null,
        weekly: [],
    }
}

/** Open orders at every stage, plus a fulfilled one the queue leaves out, and four jobs in progress. */
export const insights_busy: ProductInsights = insights_base(
    [
        order_line(8412, 'KX4T9', kel, { quantity: 20, assigned: 0, delivered: 0, needed_by: day_from_now(3) }),
        order_line(8409, 'M27PQ', rattini, { quantity: 15, assigned: 10, delivered: 5, needed_by: day_from_now(6) }),
        order_line(8397, 'B8WZ2', amamake, { quantity: 30, assigned: 30, delivered: 12, needed_by: day_from_now(1) }),
        order_line(8391, 'R5N3D', hek, { quantity: 8, assigned: 2, delivered: 0, needed_by: null }),
        order_line(8350, 'Q9L1C', null, { quantity: 12, assigned: 12, delivered: 12, fulfilled_at: iso_from_now(-2 * DAY), needed_by: day_from_now(-3) }),
    ],
    [
        running_job(rattini, 'Rattini Tribe', 5, 14 * HOUR),
        running_job(amamake, 'Rattini Tribe', 1, 2 * HOUR),
        running_job(auga, 'Snuff Out', 12, 2 * DAY + 3 * HOUR),
        running_job(vard, 'Pulse Tech', 4, 31 * HOUR),
    ],
)

/** No open orders and nothing in production. */
export const insights_idle: ProductInsights = insights_base(
    [order_line(8350, 'Q9L1C', kel, { quantity: 12, assigned: 12, delivered: 12, fulfilled_at: iso_from_now(-2 * DAY) })],
    [],
)

/** Every open unit already has a builder: no "without a builder" count, buttons read View. */
export const insights_all_claimed: ProductInsights = insights_base(
    [
        order_line(8409, 'M27PQ', rattini, { quantity: 15, assigned: 15, delivered: 5 }),
        order_line(8397, 'B8WZ2', amamake, { quantity: 30, assigned: 30, delivered: 12 }),
    ],
    [running_job(rattini, 'Rattini Tribe', 1, 5 * HOUR)],
)

// ---------------------------------------------------------------------------
// Orders: OrderItem, OrdersTable
// ---------------------------------------------------------------------------
const AMAMAKE_STATION = { location_id: 1048961010402, location_name: 'Amamake - Rattini Tribe Freeport' }
const RENS_STATION = { location_id: 60004588, location_name: 'Rens VI - Moon 8 - Brutor Tribe Treasury' }
const AUGA_STATION = { location_id: 1049237464210, location_name: 'Auga - Pulse Tech Citadel' }

const order_ui = (over: Partial<IndustryOrderUI> & Pick<IndustryOrderUI, 'id' | 'items'>): IndustryOrderUI => ({
    created_at: iso_from_now(-5 * DAY),
    needed_by: day_from_now(6),
    fulfilled_at: null,
    public_short_code: `A${String(over.id).padStart(4, '0')}`,
    character_id: kel.id,
    character_name: kel.name,
    location: AMAMAKE_STATION,
    assigned_to: [],
    ...over,
})

/** A fresh order with nobody on it yet. */
export const order_unclaimed: IndustryOrderUI = order_ui({
    id: 8412,
    items: [{ eve_type_id: 24702, eve_type_name: 'Hurricane', quantity: 20, target_unit_price: '68000000', estimated_profit_per_unit: 4_200_000, fitting_included: false }],
    created_at: iso_from_now(-1 * DAY),
    needed_by: day_from_now(9),
})

/** Several hulls, two builders, due soon. */
export const order_in_progress: IndustryOrderUI = order_ui({
    id: 8409,
    character_id: rattini.id,
    character_name: rattini.name,
    items: [
        { eve_type_id: 24702, eve_type_name: 'Hurricane', quantity: 15, target_unit_price: '68000000', estimated_profit_per_unit: 4_200_000, fitting_included: false },
        { eve_type_id: 12015, eve_type_name: 'Muninn', quantity: 5, target_unit_price: '112000000', estimated_profit_per_unit: 7_900_000, fitting_included: false },
        { eve_type_id: 11978, eve_type_name: 'Scimitar', quantity: 4, target_unit_price: '98000000', estimated_profit_per_unit: null, fitting_included: false },
    ],
    assigned_to: [
        { id: amamake.id, name: amamake.name, total_value_isk: 1_020_000_000 },
        { id: auga.id, name: auga.name, total_value_isk: 340_000_000 },
    ],
    needed_by: day_from_now(2),
})

/** Past its deadline and still open. */
export const order_overdue: IndustryOrderUI = order_ui({
    id: 8344,
    character_id: hek.id,
    character_name: hek.name,
    items: [{ eve_type_id: 622, eve_type_name: 'Stabber', quantity: 40, target_unit_price: '8900000', estimated_profit_per_unit: 650_000, fitting_included: false }],
    assigned_to: [{ id: vard.id, name: vard.name, total_value_isk: 120_000_000 }],
    created_at: iso_from_now(-12 * DAY),
    needed_by: day_from_now(-3),
    location: RENS_STATION,
})

/** Delivered; the row says when it was completed. */
export const order_fulfilled: IndustryOrderUI = order_ui({
    id: 8301,
    character_id: amamake.id,
    character_name: amamake.name,
    items: [{ eve_type_id: 11999, eve_type_name: 'Vagabond', quantity: 6, target_unit_price: '61000000', estimated_profit_per_unit: 3_500_000, fitting_included: false }],
    assigned_to: [{ id: kel.id, name: kel.name, total_value_isk: 366_000_000 }],
    created_at: iso_from_now(-14 * DAY),
    needed_by: day_from_now(-2),
    fulfilled_at: iso_from_now(-3 * DAY),
})

/** An unusually long item list and a very long pilot name, to check wrapping. */
export const order_long: IndustryOrderUI = order_ui({
    id: 8433,
    character_name: "Kel'dar Atram the Third of the Rattini Tribe Freeport Logistics Wing",
    items: [
        { eve_type_id: 587, eve_type_name: 'Rifter', quantity: 60, target_unit_price: '520000', estimated_profit_per_unit: 40_000, fitting_included: false },
        { eve_type_id: 17713, eve_type_name: 'Stabber Fleet Issue', quantity: 12, target_unit_price: '42000000', estimated_profit_per_unit: 2_100_000, fitting_included: false },
        { eve_type_id: 33157, eve_type_name: 'Hurricane Fleet Issue', quantity: 10, target_unit_price: '88000000', estimated_profit_per_unit: 5_300_000, fitting_included: false },
        { eve_type_id: 17720, eve_type_name: 'Cynabal', quantity: 3, target_unit_price: '121000000', estimated_profit_per_unit: 8_800_000, fitting_included: false },
        { eve_type_id: 17812, eve_type_name: 'Republic Fleet Firetail', quantity: 30, target_unit_price: '9800000', estimated_profit_per_unit: 400_000, fitting_included: false },
        { eve_type_id: 34562, eve_type_name: 'Svipul', quantity: 16, target_unit_price: '34000000', estimated_profit_per_unit: 1_900_000, fitting_included: false },
        { eve_type_id: 28665, eve_type_name: 'Vargur', quantity: 2, target_unit_price: '1480000000', estimated_profit_per_unit: 96_000_000, fitting_included: false },
    ],
    assigned_to: builders.slice(1).map((pilot, index) => ({ id: pilot.id, name: pilot.name, total_value_isk: (index + 1) * 180_000_000 })),
})

const busy_hulls: [number, string, number, string][] = [
    [587, 'Rifter', 80, '520000'],
    [622, 'Stabber', 30, '8900000'],
    [24702, 'Hurricane', 20, '68000000'],
    [16231, 'Cyclone', 14, '19500000'],
    [11999, 'Vagabond', 6, '61000000'],
    [12015, 'Muninn', 8, '112000000'],
    [11978, 'Scimitar', 5, '98000000'],
    [17713, 'Stabber Fleet Issue', 10, '42000000'],
    [34562, 'Svipul', 12, '34000000'],
    [629, 'Rupture', 18, '11200000'],
    [644, 'Typhoon', 6, '78000000'],
    [11196, 'Claw', 25, '14800000'],
]

/** A busy location: a dozen orders from different pilots at every stage. */
export const orders_busy: IndustryOrderUI[] = busy_hulls.map(([type_id, name, quantity, price], index) => {
    const requester = builders[index % builders.length]
    const assigned = index % 3 === 0 ? [] : builders.slice(index % 5, (index % 5) + 1 + (index % 2)).map(pilot => ({
        id: pilot.id,
        name: pilot.name,
        total_value_isk: (index + 2) * 90_000_000,
    }))
    return order_ui({
        id: 8300 + index * 7,
        character_id: requester.id,
        character_name: requester.name,
        items: [{ eve_type_id: type_id, eve_type_name: name, quantity, target_unit_price: price, estimated_profit_per_unit: Math.round(Number(price) * 0.06), fitting_included: false }],
        assigned_to: assigned,
        created_at: iso_from_now(-(3 + index) * DAY),
        needed_by: day_from_now(index - 2),
    })
})

export const location_amamake_busy: OrderLocation = { ...AMAMAKE_STATION, orders: orders_busy }
export const location_amamake_single: OrderLocation = { ...AMAMAKE_STATION, orders: [order_unclaimed] }
export const location_amamake_empty: OrderLocation = { ...AMAMAKE_STATION, orders: [] }
export const location_rens: OrderLocation = { ...RENS_STATION, orders: [order_overdue, order_ui({ id: 8350, items: [{ eve_type_id: 587, eve_type_name: 'Rifter', quantity: 50, target_unit_price: '520000', estimated_profit_per_unit: 40_000, fitting_included: false }], location: RENS_STATION })] }
export const location_auga: OrderLocation = { ...AUGA_STATION, orders: [order_in_progress] }

// ---------------------------------------------------------------------------
// Contracts: BuybackHistoryTable, FreightContractsTable
// ---------------------------------------------------------------------------
const date_from_now = (ms: number) => new Date(Date.now() + ms)

const buyback = (id: number, over: Partial<BuybackHistoryRow>): BuybackHistoryRow => ({
    kind: 'sell',
    source: 'contract',
    id: 190_000_000 + id,
    status: 'outstanding',
    created_at: iso_from_now(-3 * HOUR),
    pilot_id: kel.id,
    pilot_name: kel.name,
    pilot_is_corporation: false,
    location_name: 'Amo',
    volume: 12_400,
    price: 184_500_000,
    accepted_by_id: null,
    accepted_by_name: '',
    order: null,
    ...over,
})

export const buyback_order = buyback(0, {
    kind: 'buy',
    source: 'order',
    id: 57,
    status: 'pending',
    pilot_id: rattini.id,
    pilot_name: rattini.name,
    volume: 9_160,
    price: 184_200_000,
    order: {
        id: 57,
        status: 'pending',
        source: 'stockpile',
        created_by_user_id: 1,
        character_id: rattini.id,
        character_name: rattini.name,
        contract_total: 184_200_000,
        sell_price_basis: 'jita_split',
        sell_markup: 0,
        janice_tsv: 'Nanites\t6000',
        created_at: iso_from_now(-3 * HOUR),
        completed_at: null,
        discord_thread_id: 1_300,
        discord_thread_url: 'https://discord.com/channels/1/1300000000000000000',
        lines: [{ type_id: 2463, name: 'Nanites', quantity: 6_000, unit_price: 30_700, line_total: 184_200_000, fill_source: 'exact' }],
    },
})

export const buyback_outstanding: BuybackHistoryRow[] = [buyback(1, {}), buyback_order]

export const buyback_finished: BuybackHistoryRow[] = [
    buyback(2, {
        kind: 'buy',
        status: 'finished',
        pilot_id: hek.id,
        pilot_name: hek.name,
        price: 152_000_000,
        volume: 5_540,
        accepted_by_id: amamake.id,
        accepted_by_name: amamake.name,
    }),
    buyback(3, {
        kind: 'buy',
        source: 'market',
        status: 'finished',
        pilot_id: null,
        pilot_name: '',
        price: 740_250_000,
        volume: 31_050,
    }),
    buyback(4, { status: 'finished', price: 56_000_000, volume: 640, accepted_by_id: kel.id, accepted_by_name: kel.name }),
]

const freight = (id: number, over: Partial<FreightContract>): FreightContract => ({
    kind: 'standard',
    contract_id: 195_000_000 + id,
    status: 'outstanding',
    start_location_name: 'Jita IV - Moon 4 - Caldari Navy Assembly Plant',
    end_location_name: 'Amamake - Rattini Tribe Freeport',
    volume: 310_000,
    collateral: 2_500_000_000,
    reward: 38_000_000,
    date_issued: iso_from_now(-5 * HOUR),
    date_completed: null,
    date_expired: null,
    issuer_id: kel.id,
    issuer_character_name: kel.name,
    issuer_name: kel.name,
    completed_by_id: null,
    completed_by_character_name: null,
    updated_at: iso_from_now(-HOUR),
    reward_check: null,
    expected_reward: null,
    ...over,
})

export const freight_mixed: FreightContract[] = [
    freight(1, {}),
    freight(2, {
        kind: 'corporation',
        status: 'in_progress',
        issuer_id: rattini.id,
        issuer_character_name: rattini.name,
        volume: 118_000,
        collateral: 900_000_000,
        reward: 14_500_000,
        start_location_name: 'Rens VI - Moon 8 - Brutor Tribe Treasury',
        date_issued: iso_from_now(-1 * DAY),
        completed_by_id: auga.id,
        completed_by_character_name: auga.name,
    }),
    freight(3, {
        kind: 'express',
        status: 'finished',
        issuer_id: hek.id,
        issuer_character_name: hek.name,
        end_location_name: 'Auga - Pulse Tech Citadel',
        volume: 12_500,
        collateral: 140_000_000,
        reward: 2_400_000,
        date_issued: iso_from_now(-3 * DAY),
        date_completed: iso_from_now(-3 * DAY + 20 * HOUR),
        completed_by_id: auga.id,
        completed_by_character_name: auga.name,
    }),
]

/** An Urgent corporation haul: tinted red and tagged. */
export const freight_urgent: FreightContract = freight(4, {
    kind: 'urgent',
    issuer_id: rattini.id,
    issuer_character_name: rattini.name,
    start_location_name: 'Huola - Bombeldo\'s Freeport Factory',
    end_location_name: 'Assah VI - Paragon Fulfillment Center',
    volume: 290_000,
    reward: 41_000_000,
})

/** Waiting for a hauler: one expires within 6 hours, one within a day, one later. */
export const freight_expiring: FreightContract[] = [
    freight(5, { date_issued: iso_from_now(-68 * HOUR), date_expired: iso_from_now(4 * HOUR) }),
    freight(6, { date_issued: iso_from_now(-56 * HOUR), date_expired: iso_from_now(16 * HOUR) }),
    freight(7, { date_issued: iso_from_now(-2 * HOUR), date_expired: iso_from_now(70 * HOUR) }),
]

/** As a hauler sees the list: each reward against the calculator's quote. */
export const freight_reward_checks: FreightContract[] = [
    freight(8, { reward_check: 'correct', expected_reward: 38_000_000 }),
    freight(9, { reward_check: 'underpaid', reward: 25_000_000, expected_reward: 38_000_000 }),
    freight(10, { reward_check: 'above', reward: 45_000_000, expected_reward: 38_000_000 }),
    freight(11, { reward_check: 'unchecked' }),
]

/** Finished contracts as a hauler gets them. */
export const freight_history: FreightContract[] = Array.from({ length: 12 }, (_, index) => freight(100 + index, {
    status: 'finished',
    issuer_id: builders[index % builders.length].id,
    issuer_character_name: builders[index % builders.length].name,
    volume: 8_000 + index * 21_000,
    collateral: 100_000_000 + index * 180_000_000,
    reward: 1_800_000 + index * 3_100_000,
    date_issued: iso_from_now(-(index + 2) * DAY),
    date_completed: iso_from_now(-(index + 2) * DAY + (12 + index) * HOUR),
    completed_by_id: vard.id,
    completed_by_character_name: vard.name,
    reward_check: 'correct',
    expected_reward: 1_800_000 + index * 3_100_000,
}))

/** The same as the API sends them to anyone else: no amounts, and no route or delivery on a finished one. */
export const without_freight_details = (contracts: FreightContract[]): FreightContract[] => contracts.map((contract) => ({
    ...contract,
    reward: null,
    collateral: null,
    reward_check: null,
    expected_reward: null,
    ...(contract.status === 'finished' ? { start_location_name: null, end_location_name: null, date_completed: null, updated_at: null } : {}),
}))

// ---------------------------------------------------------------------------
// Products: ProductItem, ProductsList
// ---------------------------------------------------------------------------
const product = (over: Partial<Product> & Pick<Product, 'id' | 'type_id' | 'name' | 'strategy'>): Product => ({
    blueprint_or_reaction_type_id: null,
    character_producers: [],
    corporation_producers: [],
    supplied_for: [],
    supplies: [],
    volume: null,
    ...over,
})

export const product_final_hull: Product = product({
    id: 4002,
    type_id: 24702,
    name: 'Hurricane',
    strategy: 'produced',
    blueprint_or_reaction_type_id: 24703,
    volume: 15_000,
})

export const product_mineral: Product = product({
    id: 3001,
    type_id: TRITANIUM,
    name: 'Tritanium',
    strategy: 'harvested',
    volume: 0.01,
    supplied_for: [
        { id: 4001, type_id: 587, name: 'Rifter' },
        { id: 4002, type_id: 24702, name: 'Hurricane' },
        { id: 4003, type_id: 11371, name: 'Wolf' },
    ],
})

export const product_imported_many_parents: Product = product({
    id: 3004,
    type_id: ISOGEN,
    name: 'Isogen',
    strategy: 'imported',
    volume: 0.01,
    supplied_for: [
        { id: 4001, type_id: 587, name: 'Rifter' },
        { id: 4002, type_id: 24702, name: 'Hurricane' },
        { id: 4003, type_id: 11371, name: 'Wolf' },
        { id: 4006, type_id: 622, name: 'Stabber' },
        { id: 4007, type_id: 16231, name: 'Cyclone' },
        { id: 4008, type_id: 12015, name: 'Muninn' },
        { id: 4009, type_id: 11999, name: 'Vagabond' },
        { id: 4010, type_id: 629, name: 'Rupture' },
    ],
})

export const products_list: Product[] = [
    product_final_hull,
    product({ id: 4001, type_id: 587, name: 'Rifter', strategy: 'produced', blueprint_or_reaction_type_id: 691, supplied_for: [{ id: 4003, type_id: 11371, name: 'Wolf' }] }),
    product({ id: 4003, type_id: 11371, name: 'Wolf', strategy: 'produced', blueprint_or_reaction_type_id: 11372 }),
    product({ id: 4006, type_id: 622, name: 'Stabber', strategy: 'produced', blueprint_or_reaction_type_id: 692 }),
    product_mineral,
    product({ id: 3002, type_id: PYERITE, name: 'Pyerite', strategy: 'harvested', supplied_for: [{ id: 4001, type_id: 587, name: 'Rifter' }, { id: 4002, type_id: 24702, name: 'Hurricane' }] }),
    product({ id: 3003, type_id: MEXALLON, name: 'Mexallon', strategy: 'produced', supplied_for: [{ id: 4002, type_id: 24702, name: 'Hurricane' }] }),
    product_imported_many_parents,
    product({ id: 3005, type_id: NOCXIUM, name: 'Nocxium', strategy: 'imported', supplied_for: [{ id: 4002, type_id: 24702, name: 'Hurricane' }] }),
]

// ---------------------------------------------------------------------------
// Cargo: CargoHold
// ---------------------------------------------------------------------------
export const cargo_fleet_fit: CargoItem[] = [
    { id: 2889, name: '200mm AutoCannon II', amount: 6 },
    { id: 519, name: 'Gyrostabilizer II', amount: 4 },
    { id: 2048, name: 'Damage Control II', amount: 2 },
    { id: 440, name: '5MN Microwarpdrive II', amount: 2 },
    { id: 448, name: 'Warp Scrambler II', amount: 3 },
    { id: 28668, name: 'Nanite Repair Paste', amount: 150 },
]
export const cargo_single: CargoItem[] = [{ id: 28668, name: 'Nanite Repair Paste', amount: 300 }]
export const cargo_no_amounts: CargoItem[] = [
    { id: 28668, name: 'Nanite Repair Paste' },
    { id: 587, name: 'Rifter' },
]

// ---------------------------------------------------------------------------
// Order fittings: OrderFitting ("Fitting included" on an order line, #3557)

const fleet_rifter_eft = [
    '[Rifter, Fleet Rifter]',
    'Gyrostabilizer II',
    'Damage Control II',
    '',
    '5MN Microwarpdrive II',
    'Warp Scrambler II',
    '',
    '200mm AutoCannon II, Barrage S',
    '200mm AutoCannon II, Barrage S',
    '200mm AutoCannon II, Barrage S',
    '',
    'Hobgoblin II x2',
    '',
    'Nanite Repair Paste x50',
].join('\n')

/** A full fitting: modules, a loaded charge, drones and cargo. */
export const order_fitting_full: OrderFitting = {
    fit_name: 'Fleet Rifter',
    eft: fleet_rifter_eft,
    volume_m3: 52.5,
}

/** One module, for one ship. */
export const order_fitting_one_module: OrderFitting = {
    fit_name: '',
    eft: '[Rifter]\nDamage Control II',
    volume_m3: 5,
}

// ---------------------------------------------------------------------------
// LP store: Tribal Liberation Force offers with prices of December 2026
// ---------------------------------------------------------------------------
type LoyaltyOfferCase = Pick<LoyaltyOffer, 'offer_id' | 'type_id' | 'type_name' | 'lp_cost' | 'quantity' | 'jita_buy' | 'conversion_isk_per_lp_buy' | 'volume_7d' | 'volume_30d'>
    & { items: LoyaltyOffer['required_items'], items_isk: number, tax: number, courier: number }

function loyalty_offer({ items, items_isk, tax, courier, ...offer }: LoyaltyOfferCase): LoyaltyOffer {
    const isk_cost = offer.lp_cost * 1000
    return {
        ...offer,
        corporation_id: 1000182,
        currency_name: 'Tribal Liberation Force',
        isk_cost,
        ak_cost: 0,
        required_items_summary: items.map((item) => `${item.name} x${item.quantity}`).join(', '),
        required_items: items,
        other_cost: items_isk,
        input_cost_isk: isk_cost + items_isk,
        input_freight_isk: 0,
        jita_sell: null,
        jita_avg_7d: null,
        conversion_isk_per_lp_sell: null,
        conversion_isk_per_lp_avg_7d: null,
        conversion_costs: offer.jita_buy == null ? {} : {
            buy: { sales_tax_isk_per_lp: tax, input_freight_isk_per_lp: 0, output_freight_isk_per_lp: courier },
        },
        volume_1d: null,
        kind: 'input',
        updated_at: iso_from_now(-HOUR),
    }
}

export const loyalty_offers: LoyaltyOffer[] = [
    loyalty_offer({
        offer_id: 1, type_id: 31977, type_name: 'High-grade Jackal Epsilon', lp_cost: 30_000, quantity: 1,
        items: [{ type_id: 9956, name: 'Social Adaptation Chip - Basic', quantity: 1 }], items_isk: 4_750_000,
        jita_buy: 72_000_000, conversion_isk_per_lp_buy: 1084, tax: 81, courier: 77, volume_7d: 5, volume_30d: 36,
    }),
    loyalty_offer({
        offer_id: 2, type_id: 32006, type_name: 'Navy Cap Booster 400', lp_cost: 1000, quantity: 20,
        items: [{ type_id: 32005, name: 'Cap Booster 400', quantity: 20 }], items_isk: 126_720,
        jita_buy: 101_000, conversion_isk_per_lp_buy: 761, tax: 68, courier: 64, volume_7d: 248_502, volume_30d: 1_418_277,
    }),
    loyalty_offer({
        offer_id: 3, type_id: 41490, type_name: 'Navy Cap Booster 3200', lp_cost: 8000, quantity: 20,
        items: [{ type_id: 41489, name: 'Cap Booster 3200', quantity: 20 }], items_isk: 183_580,
        jita_buy: 751_700, conversion_isk_per_lp_buy: 736, tax: 63, courier: 57, volume_7d: 76_624, volume_30d: 481_397,
    }),
    loyalty_offer({
        offer_id: 4, type_id: 32014, type_name: 'Navy Cap Booster 800', lp_cost: 2000, quantity: 20,
        items: [{ type_id: 11289, name: 'Cap Booster 800', quantity: 20 }], items_isk: 143_500,
        jita_buy: 192_100, conversion_isk_per_lp_buy: 725, tax: 65, courier: 60, volume_7d: 144_227, volume_30d: 760_988,
    }),
    loyalty_offer({
        offer_id: 5, type_id: 28213, type_name: 'Republic Fleet Berserker', lp_cost: 5000, quantity: 5,
        items: [], items_isk: 0,
        jita_buy: null, conversion_isk_per_lp_buy: null, tax: 0, courier: 0, volume_7d: 4300, volume_30d: null,
    }),
]

export const loyalty_currency: LoyaltyCurrency = {
    id: 1,
    corporation_id: 1000182,
    name: 'Tribal Liberation Force',
    allow_sell: true,
    allow_buy: false,
    default_isk_per_lp: 700,
    sell_isk_per_lp: 750,
    volume_discounts: [{ from_lp: 5_000_000, isk_per_lp: 740 }, { from_lp: 10_000_000, isk_per_lp: 725 }],
    express_isk_per_lp: null,
    conversion_fee_percent: 10,
    is_active: true,
}

/** Selling LP to us and buying it from us (components/blocks/loyalty/). */
export const loyalty_trade_currency: LoyaltyCurrency = { ...loyalty_currency, allow_buy: true }
export const loyalty_sale: LoyaltyMarketOrder = {
    id: 4180,
    loyalty_point_id: loyalty_currency.id,
    loyalty_point_name: loyalty_currency.name,
    corporation_id: loyalty_currency.corporation_id,
    side: 'sell',
    tier: 'standard',
    quantity: 1_800_000,
    quantity_claimed: 0,
    quantity_remaining: 1_800_000,
    isk_per_lp: 700,
    status: 'open',
    express_due_at: null,
    created_by_user_id: 7,
    created_by_name: 'Arda Vell',
    created_by_character_id: 634915984,
    claimed_by_user_id: null,
    claimed_by_name: null,
    claimed_by_character_id: null,
    seller_character_id: 634915984,
    seller_character_name: 'Arda Vell',
    destination_character_name: '',
    discord_thread_id: null,
    notes: '',
    claims: [],
    created_at: '2026-12-22T10:00:00Z',
    updated_at: '2026-12-22T10:00:00Z',
    completed_at: null,
}
/** The same sale with a buyer: the pilot sends the LP next. */
export const loyalty_sale_with_buyer: LoyaltyMarketOrder = {
    ...loyalty_sale,
    status: 'awaiting_lp',
    quantity_claimed: 1_800_000,
    quantity_remaining: 0,
    destination_character_name: 'Quiet Harbour Holdings',
    claims: [{
        id: 1,
        amount: 1_800_000,
        claimed_by_user_id: 9,
        claimed_by_name: null,
        claimed_by_character_id: null,
        destination_character_name: 'Quiet Harbour Holdings',
        destination_corporation_name: 'Quiet Harbour Holdings',
        destination_corporation_id: 98429201,
        created_at: '2026-12-22T14:00:00Z',
    }],
}
export const loyalty_buy_options: LoyaltyBuyOptions = {
    needs_ticket: false,
    has_discord: true,
    corporations: [{ id: 98429201, name: 'Boreal Foundry' }],
    characters: [{ id: 634915984, name: 'Arda Vell' }],
    ships: [
        { type_id: 17732, name: 'Tempest Fleet Issue', lp_cost: 100_000, isk_cost: 20_000_000 },
        { type_id: 33157, name: 'Hurricane Fleet Issue', lp_cost: 40_000, isk_cost: 10_000_000 },
        { type_id: 17713, name: 'Stabber Fleet Issue', lp_cost: 18_000, isk_cost: 5_000_000 },
        { type_id: 17812, name: 'Republic Fleet Firetail', lp_cost: 4_000, isk_cost: 2_000_000 },
    ],
}
export const loyalty_purchase: LoyaltyPurchase = {
    id: 4182,
    reference: 'LP 4182',
    loyalty_point_id: loyalty_currency.id,
    corporation_id: loyalty_currency.corporation_id,
    status: 'awaiting_isk',
    delivery: 'lp',
    quantity: 810_000,
    isk_per_lp: 700,
    conversion_fee_percent: 10,
    store_isk: 0,
    fee_isk: 0,
    total_isk: 567_000_000,
    send_to_id: 98429201,
    send_to_name: 'Boreal Foundry',
    contract_to: 'Harbour Conversion Desk',
    items: [],
    buyer_character_id: 634915984,
    buyer_character_name: 'Arda Vell',
    buyer_corporation_name: 'Boreal Foundry',
    uses_ticket: false,
    ticket_url: '',
    created_at: '2026-12-22T10:00:00Z',
    status_changed_at: '2026-12-22T10:00:00Z',
}

// ---------------------------------------------------------------------------
// Build planner: 20 Sabres, as the design has them, and lists
// ---------------------------------------------------------------------------
const M = 1_000_000
const build_location = (key: string, system_name: string, [materials, jobs, freight]: number[], sale: number): BuildLocation => {
    const cost = materials + jobs + freight
    return {
        key,
        system_name,
        cost_isk: cost * M,
        materials_isk: materials * M,
        jobs_and_tax_isk: jobs * M,
        blueprint_isk: 0,
        freight_isk: freight * M,
        profit_isk: (sale - cost) * M,
        margin_percent: Math.round((sale - cost) / sale * 1000) / 10,
        structures: [
            { name: `${system_name} Freeport`, type_id: 35827, location_id: 1035000000004 },
            { name: `${system_name} Reactions`, type_id: 35836, location_id: 1035000000005 },
        ],
        unpriced: [],
        ore: {},
        refine_rate: null,
        stock_isk: 0,
    }
}

const build_market = (key: BuildMarketChoice['key'], unit_price: number | null, profit: number, margin_percent: number, picked = false): BuildMarketChoice => ({
    key, picked, margin_percent,
    system_name: key === 'staging' ? 'Amamake' : null,
    usual: picked,
    can_sell: true,
    unit_price_isk: unit_price === null ? null : unit_price * M,
    days_to_sell: null,
    profit_isk: profit * M,
})

const build_item: BuildItem = {
    type_id: 22456,
    name: 'Sabre',
    is_ship: true,
    is_reaction: false,
    is_invented: true,
    quantity: 20,
    quantity_step: 1,
    month_quantity: null,
    market: { key: 'staging', system_name: 'Amamake', unit_price_isk: 48.1 * M, sold: 27, days_to_sell: 21, fees_percent: 5 },
    here: {
        cost_isk: 647 * M,
        profit_isk: 267 * M,
        margin_percent: 29.2,
        blueprint_me: 2,
        blueprint_te: 4,
        own_blueprint: false,
        invention: { source_type_id: 16241, decryptor_type_id: 34201, decryptor_name: 'Accelerant Decryptor', chance: 0.41, runs_per_copy: 2 },
        build_type_ids: [16670, 11532],
    },
}

const build_part = (type_id: number, name: string, is_reaction: boolean, saving: number, margin_percent: number): BuildPart => ({
    type_id, name, is_reaction, margin_percent,
    quantity: 1200,
    build: saving > 0,
    can_build: true,
    can_buy: true,
    saving_isk: saving * M,
})

/** 20 Sabres, 3 weeks of sales. */
export const build_profit: BuildProfit = {
    items: [build_item],
    location: 'amamake',
    locations: [
        build_location('amamake', 'Amamake', [471, 149, 27], 914),
        build_location('resbroko', 'Resbroko', [497, 105, 47], 914),
        build_location('auner', 'Auner', [580, 142, 47], 914),
        build_location('gukarla', 'Gukarla', [520, 163, 176], 914),
    ],
    markets: [build_market('staging', 48.1, 267, 29.2, true), build_market('jita', 44, 112, 13.4), build_market('jita_buy', 39.6, 41, 5.4)],
    parts: [
        build_part(16670, 'Crystalline Carbonide', true, 9.5, 18),
        build_part(16673, 'Fernite Carbide', true, 4.1, 11),
        build_part(16683, 'Ferrogel', true, -2.3, -4),
        build_part(11532, 'Ion Thruster', false, 21, 24),
        build_part(11542, 'Fernite Carbide Composite Armor Plate', false, 12, 17),
        build_part(11549, 'Nanoelectrical Microprocessor', false, -1.2, -3),
    ],
    inventions: [],
    refiner: null,
    refiners: null,
}
/** What the address asks for: 20 Sabres, everything else as the planner picks. */
export const build_choice: BuildChoice = {
    items: [{ type_id: 22456, quantity: 20, blueprint: '' }],
    location: '',
    open: '',
    tab: 'where',
    build: [],
    buy: [],
    refiner: null,
    adding: false,
    plan: null,
}

/** Answered on the Invention tab: the decryptors, best profit first. */
export const build_invention: BuildProfit = {
    ...build_profit,
    inventions: [{
        type_id: 22456,
        name: 'Sabre',
        own_copies: null,
        decryptors: [
            { source_type_id: 16241, decryptor_type_id: 34201, decryptor_name: 'Accelerant Decryptor', chance: 0.41, runs_per_copy: 2, profit_isk: 267 * M, margin_percent: 29.2 },
            { source_type_id: 16241, decryptor_type_id: 34202, decryptor_name: 'Attainment Decryptor', chance: 0.61, runs_per_copy: 5, profit_isk: 251 * M, margin_percent: 27.5 },
            { source_type_id: 16241, decryptor_type_id: null, decryptor_name: 'No decryptor', chance: 0.34, runs_per_copy: 1, profit_isk: 128 * M, margin_percent: 14 },
        ],
    }],
}

/** The pilot has a dozen copies in EVE, and half the materials in Amamake. */
export const build_own: BuildProfit = {
    ...build_invention,
    items: [{ ...build_item, here: { ...build_item.here!, blueprint_me: 5, blueprint_te: 14, own_blueprint: true, invention: null } }],
    locations: build_profit.locations.map((location, index) => index > 0 ? location : {
        ...location, materials_isk: 231 * M, stock_isk: 240 * M, cost_isk: 407 * M, profit_isk: 507 * M, margin_percent: 55.5,
    }),
    inventions: build_invention.inventions.map((invention) => ({ ...invention, own_copies: { me: 5, te: 14 } })),
}

/** Three items, one of them more than the market takes. */
export const build_list: BuildProfit = {
    ...build_profit,
    items: [
        build_item,
        {
            ...build_item, type_id: 24702, name: 'Hurricane', is_invented: false, quantity: 10, month_quantity: 6,
            market: { ...build_item.market, sold: 6, days_to_sell: 47 },
            here: { ...build_item.here!, profit_isk: 120 * M, margin_percent: 15, blueprint_me: 10, blueprint_te: 20, invention: null, build_type_ids: [] },
        },
        {
            ...build_item, type_id: 644, name: 'Typhoon', is_invented: false, quantity: 260, month_quantity: 32,
            market: { ...build_item.market, sold: 32, days_to_sell: 228 },
            here: { ...build_item.here!, profit_isk: -40 * M, margin_percent: -2, blueprint_me: 10, blueprint_te: 20, invention: null, build_type_ids: [57478] },
        },
    ],
    markets: [build_market('staging', null, 267, 29.2, true), build_market('jita', null, 112, 13.4), build_market('jita_buy', null, 41, 5.4)],
}
export const build_list_choice: BuildChoice = {
    ...build_choice,
    items: build_list.items.map(({ type_id, quantity }) => ({ type_id, quantity, blueprint: '' })),
}

/** Too dear to make anywhere, and one material without a price. */
export const build_loss: BuildProfit = {
    items: [{
        ...build_item,
        type_id: 28668,
        name: 'Nanite Repair Paste',
        is_ship: false,
        is_invented: false,
        quantity: 10_000,
        quantity_step: 10,
        market: { ...build_item.market, sold: 280_000, days_to_sell: 1 },
        here: { cost_isk: 289 * M, profit_isk: -18 * M, margin_percent: -6.6, blueprint_me: 10, blueprint_te: 20, own_blueprint: false, invention: null, build_type_ids: [] },
    }],
    location: 'amamake',
    locations: [
        { ...build_location('amamake', 'Amamake', [245, 20, 24], 271), unpriced: ['Gel-Matrix Biopaste'] },
        build_location('gukarla', 'Gukarla', [240, 20, 171], 271),
    ],
    markets: [build_market('staging', 0.0285, -18, -6.6, true), build_market('jita', 0.0271, -32, -12.4), build_market('jita_buy', 0.0244, -53, -22.4)],
    parts: [],
    inventions: [],
    refiner: null,
    refiners: null,
}

/** A reaction: it sells in Jita. */
export const build_reaction: BuildProfit = {
    ...build_loss,
    items: [{
        ...build_loss.items[0],
        type_id: 33362,
        name: 'Plasmonic Metamaterials',
        is_reaction: true,
        quantity: 100_000,
        quantity_step: 200,
        market: { key: 'jita', system_name: null, unit_price_isk: 14_500, sold: null, days_to_sell: null, fees_percent: 5 },
        here: { cost_isk: 1210 * M, profit_isk: 168 * M, margin_percent: 12.2, blueprint_me: 0, blueprint_te: 0, own_blueprint: false, invention: null, build_type_ids: [] },
    }],
    locations: [build_location('amamake', 'Amamake', [1100, 60, 50], 1378)],
    markets: [
        { ...build_market('staging', null, 0, 0), can_sell: false, profit_isk: null, margin_percent: null },
        build_market('jita', 0.0145, 168, 12.2, true),
        build_market('jita_buy', 0.0138, 122, 9.2),
    ],
}

export const build_ideas: BuildIdea[] = [
    { type_id: 24702, name: 'Hurricane', profit_each_isk: 12 * M, margin_percent: 24, sold: 39, market_name: 'Amamake' },
    { type_id: 22456, name: 'Sabre', profit_each_isk: 13 * M, margin_percent: 29, sold: 35, market_name: 'Amamake' },
    { type_id: 644, name: 'Typhoon', profit_each_isk: 8 * M, margin_percent: 6, sold: 32, market_name: 'Amamake' },
]

const ore = { 'Compressed Veldspar': 11_400_000, 'Compressed Plagioclase': 3_700_000, 'Compressed Zeolites': 325_000 }
const own_refiner = (character_id: number, character_name: string, refine_rate: number, profit: number, [reprocessing, efficiency, simple, moon]: number[]) => ({
    character_id, character_name, refine_rate,
    profit_isk: profit * M,
    margin_percent: profit / 16.6,
    reprocessing_level: reprocessing,
    reprocessing_efficiency_level: efficiency,
    simple_ore_processing_level: simple,
    ubiquitous_moon_ore_processing_level: moon,
    implant_bonus: 0,
    helps_others: false,
})

/** 10 Maelstroms on the Refining tab: three characters with few skills, and two members who help. */
export const build_refining: BuildProfit = {
    ...build_profit,
    items: [{ ...build_item, type_id: 24694, name: 'Maelstrom', is_invented: false, quantity: 10, here: { ...build_item.here!, invention: null } }],
    locations: [{ ...build_location('amamake', 'Amamake', [1350, 229, 51], 1862), ore, refine_rate: 0.66 }],
    refiner: { character_id: kel.id, character_name: kel.name, is_own: true, implant_bonus: 0 },
    refiners: {
        characters: [
            own_refiner(kel.id, kel.name, 0.66, 232, [3, 1, 0, 0]),
            own_refiner(rattini.id, rattini.name, 0.61, 156, [2, 0, 0, 0]),
        ],
        helpers: [
            { character_id: hek.id, character_name: hek.name, refine_rate: 0.86, profit_isk: 451 * M, margin_percent: 24, ore: { ...ore, 'Compressed Veldspar': 8_700_000 } },
            { character_id: amamake.id, character_name: amamake.name, refine_rate: 0.81, profit_isk: 408 * M, margin_percent: 22, ore },
        ],
        can_ask: true,
    },
}
export const build_refining_choice: BuildChoice = { ...build_choice, items: [{ type_id: 24694, quantity: 10, blueprint: '' }], tab: 'refining' }

/** 25 Sabres leave less over than 20. */
export const build_sizes: BuildImprovements = {
    sizes: [
        { quantity: 16, wasted_isk: 22 * M, each_isk: 13.6 * M, profit_isk: 218 * M, margin_percent: 29 },
        { quantity: 20, wasted_isk: 38 * M, each_isk: 13.3 * M, profit_isk: 267 * M, margin_percent: 28 },
        { quantity: 24, wasted_isk: 35 * M, each_isk: 13.9 * M, profit_isk: 334 * M, margin_percent: 30 },
        { quantity: 25, wasted_isk: 26 * M, each_isk: 14.3 * M, profit_isk: 358 * M, margin_percent: 31 },
        { quantity: 32, wasted_isk: 29 * M, each_isk: 14.7 * M, profit_isk: 470 * M, margin_percent: 32 },
    ],
    suggested: 25,
    help_isk: null,
}
/** Nothing to gain from another size, much from better skills. */
export const build_help: BuildImprovements = { sizes: [], suggested: null, help_isk: 220 * M }

/** Around now, so a story always shows jobs that run. */
const from_now = (hours: number): string => new Date(Date.now() + hours * HOUR).toISOString()
const lines = (...rows: [number, string, number][]): PlanStage['lines'] => rows.map(([type_id, name, quantity]) => ({ type_id, name, quantity }))
const reactions: [number, string, number, number][] = [[16673, 'Fernite Carbide', 5, 15], [16670, 'Crystalline Carbonide', 1, 14], [16683, 'Ferrogel', 4, 17]]
const plan_jobs = (rows: [number, string, number, number][], activity_id = 11) => rows.map(([type_id, name, jobs, runs]) => ({ type_id, name, activity_id, jobs, runs }))

const empty_stage: Omit<PlanStage, 'kind' | 'number'> = {
    structures: [], lines: [], stock: [], copies: [], destination: null, volume_m3: 0, collateral_isk: 0, reward_isk: null,
    ore: [], refiners: [], refiner: null, is_helper: false, minerals: [], short: [], shares: [], running: null, selling: [],
}
const plan_stages: SavedPlan['stages'] = [
    { kind: 'buy', count: 32 }, { kind: 'ship', count: 0 }, { kind: 'refine', count: 3 }, { kind: 'invent', count: 5 },
    { kind: 'react', count: 22 }, { kind: 'build', count: 14 }, { kind: 'build', count: 2 }, { kind: 'sell', count: 0 },
]
const plan_at = (number: number, stage: Partial<PlanStage>): SavedPlan => ({
    id: 7,
    items: [{ type_id: 22456, name: 'Sabre', is_ship: true, quantity: 20, sells_in: 'Amamake', market: 'staging', days_to_sell: 21 }],
    system_name: 'Amamake',
    cost_isk: 619 * M,
    profit_isk: 267 * M,
    margin_percent: 28,
    stage: number,
    stages: plan_stages,
    ready_at: stage.running?.ready_at ?? null,
    seconds_left: 8 * 24 * 3600,
    choice: { items: [{ type_id: 22456, quantity: 20, decryptor: 'auto', me: null, te: null, use_own: true }], build: [], buy: [], location: 'amamake', refiner: null },
    ping_on_discord: true,
    fees_percent: 5,
    current: { ...empty_stage, kind: plan_stages[number].kind, number, ...stage },
})
const refinery = { name: 'Reactions & Reprocessing', type_id: 35836, location_id: null }
const plan_ore = lines([62516, 'Compressed Veldspar', 451_400], [62528, 'Compressed Plagioclase', 158_700], [62463, 'Compressed Zeolites', 5_100])
const refiners = [
    { character_id: kel.id, character_name: kel.name, refine_rate: 0.66 },
    { character_id: rattini.id, character_name: rattini.name, refine_rate: 0.61 },
]
const run = ({ id, name }: { id: number, name: string }, jobs: number, hours: number) =>
    ({ character_id: id, character_name: name, jobs, started_at: from_now(-10), ready_at: from_now(hours) })

/** A saved plan for 20 Sabres, at each of its steps. */
export const plan_buy = plan_at(0, {
    lines: lines(
        [62516, 'Compressed Veldspar', 451_400], [62528, 'Compressed Plagioclase', 158_700], [62463, 'Compressed Zeolites', 5_100],
        ...Array.from({ length: 29 }, (_, index): [number, string, number] => [16633 + index, `Moon material ${index + 1}`, 1_200 + index]),
    ),
})
/** Part of it, or all, was in the pilot's hangar. */
export const plan_stock = plan_at(0, { ...plan_buy.current, stock: lines([34, 'Tritanium', 4_200_000], [35, 'Pyerite', 850_000]) })
export const plan_all_stock: SavedPlan = {
    ...plan_at(0, { stock: plan_stock.current.stock }),
    stages: plan_stages.map((stage) => stage.kind === 'buy' ? { ...stage, count: 0 } : stage),
}
export const plan_ship = plan_at(1, { destination: 'Amamake', volume_m3: 13_881, collateral_isk: 442_909_084, reward_isk: 26_643_636 })
export const plan_refine = plan_at(2, { structures: [refinery], ore: plan_ore, refiners, refiner: refiners[0] })
/** Another member refines, a bit worse than the plan counted on. */
export const plan_helper = plan_at(2, {
    structures: [refinery],
    ore: plan_ore,
    refiners,
    refiner: { character_id: hek.id, character_name: hek.name, refine_rate: 0.86 },
    is_helper: true,
    minerals: lines([34, 'Tritanium', 44_571_384], [35, 'Pyerite', 22_285_692], [36, 'Mexallon', 3_342_854]),
    short: lines([36, 'Mexallon', 12_400]),
})
export const plan_invent = plan_at(3, {
    structures: [{ ...refinery, name: 'Police Weapons Facility', type_id: 35827 }],
    copies: [{ name: 'Sabre', copies: 5, runs: null }],
    shares: [{ character_id: null, character_name: '', job_count: 9, jobs: [...plan_jobs([[16243, 'Thrasher Blueprint', 1, 8]], 5), ...plan_jobs([[22457, 'Sabre Blueprint', 8, 1]], 8)] }],
})
export const plan_react = plan_at(4, {
    structures: [refinery],
    shares: [
        { character_id: kel.id, character_name: kel.name, job_count: 10, jobs: plan_jobs(reactions) },
        { character_id: rattini.id, character_name: rattini.name, job_count: 12, jobs: plan_jobs([[16679, 'Fullerides', 12, 9]]) },
    ],
})
const runs = [run(kel, 10, 14), run(rattini, 12, 5)]
export const plan_waiting = plan_at(4, { running: { started_at: from_now(-10), ready_at: from_now(14), runs, seen: false } })
export const plan_ready = plan_at(4, { running: { started_at: from_now(-10), ready_at: from_now(-1), runs: [run(kel, 10, -1)], seen: true } })
export const plan_sell = plan_at(7, {
    selling: [{ type_id: 22456, name: 'Sabre', quantity: 20, system_name: 'Amamake', unit_price_isk: 48_090_000, after_fees_isk: 914 * M }],
})
export const saved_plans: SavedPlanSummary[] = [
    plan_buy,
    { ...plan_sell, id: 8, items: [{ ...plan_sell.items[0], type_id: 24702, name: 'Hurricane' }], profit_isk: 237 * M },
    { ...plan_waiting, id: 9, items: [{ ...plan_waiting.items[0], type_id: 11978, name: 'Scimitar', quantity: 5 }], profit_isk: 78 * M, margin_percent: 14 },
]
