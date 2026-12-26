// Fixtures for Market seeding. Amounts are Amamake's, December 2026; the pilots are made up.
import type { SeedingFit, SeedingItem, SeedingOrder, SeedingQuote, SeedingReport } from '@dtypes/api.minmatar.org'

const item = (type_id: number, item_name: string, facts: Partial<SeedingItem> = {}): SeedingItem => ({
    type_id,
    item_name,
    item_type: 'low_slot',
    tech: 't2',
    isk_30d: 0,
    markup_30d: null,
    listed: 0,
    days_left: 0,
    overpriced: false,
    loses_isk: false,
    wanted: null,
    to_bring: true,
    ...facts,
})

export const seeding_items: SeedingItem[] = [
    item(519, 'Gyrostabilizer II', { isk_30d: 3_934_000_000, markup_30d: 28, listed: 880, days_left: 6 }),
    item(3057, 'Heavy Pulse Laser II', { item_type: 'high_slot', isk_30d: 3_700_000_000, markup_30d: 20, listed: 93, days_left: 2 }),
    item(17634, 'Caracal Navy Issue', { item_type: 'hull', tech: 'faction', isk_30d: 3_600_000_000, markup_30d: 31, listed: 4, days_left: 2 }),
    item(2281, 'Multispectrum Coating II', { isk_30d: 77_000_000, markup_30d: null, overpriced: true }),
    item(9944, 'Magnetic Field Stabilizer II', { isk_30d: 1_400_000_000, markup_30d: -4, listed: 75, days_left: 1, loses_isk: true }),
]

const fit = (fitting_id: number, fitting_name: string, ship_id: number, facts: Partial<SeedingFit> = {}): SeedingFit => ({
    fitting_id,
    fitting_name,
    ship_id,
    doctrines: ['TFIs'],
    isk_30d: 0,
    markup_30d: null,
    sold_30d: 0,
    listed: 0,
    days_left: 0,
    wanted: 1,
    missing: true,
    mismatched: 0,
    match_low: null,
    match_high: null,
    ...facts,
})

export const seeding_fits: SeedingFit[] = [
    fit(12, '[FL33T] AC Wolf', 11371, { isk_30d: 610_000_000, markup_30d: 40, sold_30d: 19 }),
    fit(13, '[FL33T] Tackle Slasher', 585, { isk_30d: 21_000_000, markup_30d: 50, sold_30d: 3 }),
    fit(14, '[FL33T] Bhaalgorn', 17920),
]

export const seeding_quote: SeedingQuote = {
    lines: [
        { type_id: 17634, fitting_id: null, name: 'Caracal Navy Issue', icon_type_id: 17634, quantity: 2, chance: 'high', sell_at: 47_000_000, makes: 10_100_000 },
        { type_id: 519, fitting_id: null, name: 'Gyrostabilizer II', icon_type_id: 519, quantity: 100, chance: 'medium', sell_at: 840_000, makes: 10_400_000 },
        { type_id: null, fitting_id: 12, name: 'AC Wolf', icon_type_id: 11371, quantity: 1, chance: 'high', sell_at: 32_000_000, makes: 5_200_000 },
    ],
    volume_m3: 22_500,
    buy: 281_000_000,
    freight: 24_000_000,
    makes_by_freight: 1_700_000,
    makes_by_self: 25_700_000,
    jita_list: 'Caracal Navy Issue 2\nGyrostabilizer II 100',
}

/** The minimum freight fee is more than the order makes. */
export const seeding_quote_small: SeedingQuote = { ...seeding_quote, buy: 81_000_000, freight: 21_200_000, makes_by_freight: -8_200_000, makes_by_self: 13_000_000 }

const order = (id: number, character_name: string, facts: Partial<SeedingOrder> = {}): SeedingOrder => ({
    id,
    is_mine: false,
    character_id: 0,
    character_name,
    expires_at: new Date(Date.now() + 1.5 * 86_400_000).toISOString(),
    lines: [
        { type_id: 9944, fitting_id: null, name: 'Magnetic Field Stabilizer II', icon_type_id: 9944, quantity: 25 },
        { type_id: 2205, fitting_id: null, name: 'Acolyte II', icon_type_id: 2205, quantity: 100 },
    ],
    haul: null,
    quote: null,
    ...facts,
})

export const seeding_orders: SeedingOrder[] = [order(7, 'Kara Voss')]
export const seeding_own_order: SeedingOrder = order(8, 'Member Pilot', {
    is_mine: true,
    lines: seeding_quote.lines.map(({ type_id, fitting_id, name, icon_type_id, quantity }) => ({ type_id, fitting_id, name, icon_type_id, quantity })),
    haul: 'freight',
    quote: seeding_quote,
})

export const seeding_report: SeedingReport = {
    location_name: 'Amamake',
    isk: 1_330_000_000_000,
    markup: 18,
    days: Array.from({ length: 30 }, (_, index) => ({
        date: new Date(Date.UTC(2026, 10, 23 + index)).toISOString().slice(0, 10),
        isk: index === 22 ? 71_000_000_000 : 35_000_000_000 + (index * 7 % 13) * 2_000_000_000,
        missing_data: index === 16,
    })),
    by_type: [
        { item_type: 'ships', isk: 420_000_000_000 },
        { item_type: 'modules', isk: 350_000_000_000 },
        { item_type: 'injectors', isk: 70_000_000_000 },
    ],
    top_items: [
        { type_id: 40520, item_name: 'Large Skill Injector', isk: 40_000_000_000 },
        { type_id: 35683, item_name: 'Hecate', isk: 25_000_000_000 },
    ],
}
