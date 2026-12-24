// Fixtures for the Assets pages. Made-up pilots, places and prices.
import type { AssetAsk, AssetGroup, AssetHangar, AssetOffer, AssetOrganizer, AssetPilot, AssetSaleContract, AssetShip, AssetsOverview, AssetStaging, AssetToBring, ExportOffer, Exports, IdleAssets, NeededItems } from '@dtypes/api.minmatar.org'

const MILLION = 1_000_000
const MIRA = { character_id: 2112625428, character_name: 'Mira Tash' }

const HEK = { location_id: 60005686, system_name: 'Hek', station: 'Boundless Creation Factory' }
const DAL = { location_id: 60004588, system_name: 'Dal', station: 'Brutor Tribe Bureau' }
const FRARN_FORT = { location_id: 1022167642190, system_name: 'Frarn', station: 'Winter Solstice' }
const UNREADABLE = { location_id: 1038800000009, system_name: null, station: null }

const REVELATION = { type_id: 19720, type_name: 'Revelation' }
const TYPHOON = { type_id: 644, type_name: 'Typhoon' }
const DRAKE = { type_id: 24698, type_name: 'Drake' }
const RIFTER = { type_id: 587, type_name: 'Rifter' }
const STABBER = { type_id: 622, type_name: 'Stabber' }

const to_bring = (ship: Partial<AssetToBring>): AssetToBring => ({
    ...MIRA,
    ...TYPHOON,
    count: 1,
    from_system_id: 30002053,
    from_system: 'Hek',
    to_location_id: 1022167642188,
    to_system_id: 30002537,
    to_system: 'Amamake',
    is_capital: false,
    last_used: null,
    m3: 50_000,
    worth: 210 * MILLION,
    ...ship,
})

export const revelation_to_bring = to_bring({ ...REVELATION, is_capital: true, last_used: '2026-03-04', from_system_id: 30002512, from_system: 'Frarn', m3: 1_300_000, worth: 3_100 * MILLION })
export const typhoons_to_bring = to_bring({ count: 2, m3: 100_000, worth: 420 * MILLION })
export const drake_to_bring = to_bring({ ...DRAKE, from_system_id: 30002526, from_system: 'Dal', m3: 15_000, worth: 62 * MILLION })

export const many_to_bring: AssetToBring[] = [
    revelation_to_bring,
    typhoons_to_bring,
    drake_to_bring,
    ...['Stabber', 'Rifter', 'Hurricane'].map((type_name, index) => to_bring({ type_id: [622, 587, 24702][index], type_name, worth: 14 * MILLION })),
]

const hangar = (fields: Partial<AssetHangar>): AssetHangar => ({
    place: HEK,
    kinds: [{ ...DRAKE, count: 1 }],
    ships: 1,
    worth: 62 * MILLION,
    offer: null,
    sale: [],
    ...fields,
})

export const idle_assets: IdleAssets = {
    assets_seen: true,
    private: false,
    organizers: 3,
    asks: [],
    bring: [revelation_to_bring, typhoons_to_bring, drake_to_bring],
    items: [
        { type_id: 12271, type_name: 'Heavy Energy Neutralizer II', have: 18, need: 60, isk: 64.8 * MILLION },
        { type_id: 2446, type_name: 'Ogre II', have: 40, need: 25, isk: 22.5 * MILLION },
    ],
    item_contracts: [{
        ...MIRA,
        buyer_id: 2112625434,
        buyer_name: 'Vyra Kell',
        station: 'Hek VIII - Moon 12 - Boundless Creation Factory',
        items: [{ type_id: 12271, type_name: 'Heavy Energy Neutralizer II', count: 18 }, { type_id: 2446, type_name: 'Ogre II', count: 25 }],
        isk: 87.3 * MILLION,
    }],
    sales: [],
    hangars: [],
}

export const nothing_idle: IdleAssets = { ...idle_assets, bring: [], items: [], item_contracts: [] }

export const revelation_ask: AssetAsk = {
    id: 1,
    kind: 'ship',
    ...REVELATION,
    count: 1,
    from_system: 'Frarn',
    to_system: 'Amamake',
    note: 'Dread fleet on Saturday. I can light the cynos.',
    asked_by_id: 2112625434,
    asked_by: 'Vyra Kell',
}
export const lasers_ask: AssetAsk = { ...revelation_ask, id: 2, kind: 'item', type_id: 3057, type_name: 'Mega Pulse Laser II', count: 210, to_system: null, note: '' }

export const stagings: AssetStaging[] = [{ location_id: 1022167642188, name: 'Amamake' }, { location_id: 1022167642189, name: 'Siseide' }]
const FRARN = 1022167642190

const pilot = (index: number, fields: Partial<AssetPilot>): AssetPilot => ({
    user_id: index + 1,
    ...REVELATION,
    location_id: FRARN,
    pilot_id: 2112625428 + index,
    pilot_name: ['Mira Tash', 'Jorn Vask', 'Sten Orlo', 'Halla Brenn', 'Doran Kett', 'Teo Harrow'][index],
    count: 1,
    system_name: 'Frarn',
    last_used: null,
    answer: null,
    ...fields,
})
export const idle_pilots: AssetPilot[] = [
    pilot(0, { count: 6 }),
    pilot(1, { count: 3, type_id: 19722, type_name: 'Naglfar', last_used: '2026-07-02' }),
    pilot(2, { count: 2, type_id: 19724, type_name: 'Moros', last_used: '2026-08-14' }),
    pilot(3, { count: 2, type_id: 19726, type_name: 'Phoenix' }),
    pilot(4, { type_id: 42124, type_name: 'Zirnitra', last_used: '2026-09-01' }),
    pilot(5, { last_used: '2026-09-02' }),
]
export const answered_pilots: AssetPilot[] = idle_pilots.slice(0, 5).map((row, index) => ({ ...row, answer: (['moving', 'selling', 'keeping', '', null] as const)[index] }))

export const needed_items: NeededItems = {
    items: [
        { type_id: 3057, type_name: 'Mega Pulse Laser II', need: 600, have: 800, worth: 2_400 * MILLION },
        { type_id: 2446, type_name: 'Ogre II', need: 300, have: 900, worth: 240 * MILLION },
    ],
}
export const organizers: AssetOrganizer[] = idle_pilots.slice(0, 3).map(({ user_id, pilot_id, pilot_name }) => ({ user_id, pilot_id, pilot_name }))

export const hek_offer: AssetOffer = {
    offer_id: 7,
    buyer_id: 2112625434,
    buyer_name: 'Vyra Kell',
    percent: 85,
    until: '2027-01-02',
    isk: 340 * MILLION,
    ships: [
        { type_id: 17738, type_name: 'Machariel', count: 1, isk: 272 * MILLION },
        { ...DRAKE, count: 1, isk: 53 * MILLION },
        { ...STABBER, count: 4, isk: 15 * MILLION },
    ],
}
export const hek_sale: AssetSaleContract = {
    character_id: MIRA.character_id,
    character_name: MIRA.character_name,
    buyer_id: 2112625434,
    buyer_name: 'Vyra Kell',
    station: 'Hek VIII - Moon 12 - Boundless Creation Factory',
    isk: 340 * MILLION,
    ships: [{ ...DRAKE, count: 1 }, { ...STABBER, count: 4 }],
    ready: false,
}
export const plain_hangar = hangar({ place: DAL })
export const offered_hangar = hangar({ offer: hek_offer })
export const sold_hangar = hangar({ sale: [hek_sale] })
export const ready_hangar = hangar({ sale: [{ ...hek_sale, ready: true }] })

const offer_summary = { offer_id: 7, system_name: 'Hek', station: 'Boundless Creation Factory', percent: 85, until: '2027-01-02', is_open: true, asked: 40, selling: 3 }
export const exports_board: Exports = {
    stations: [
        { location_id: 60005686, system_name: 'Hek', security: 0.8, station: 'Boundless Creation Factory', pilots: 40, m3: 2_000_000, worth: 10_000 * MILLION },
        { location_id: 60004588, system_name: 'Rens', security: 0.9, station: 'Brutor Tribe Treasury', pilots: 35, m3: 1_800_000, worth: 9_000 * MILLION },
        { location_id: 60008494, system_name: 'Amarr', security: 1, station: 'Emperor Family Academy', pilots: 30, m3: 1_200_000, worth: 900 * MILLION },
    ],
    offers: [offer_summary],
    sales_tax: 3.37,
}
export const export_run: ExportOffer = {
    ...offer_summary,
    budget: 2_000 * MILLION,
    pays: 1_040 * MILLION,
    m3: 241_000,
    makes: 143 * MILLION,
    sellers: [
        { pilot_id: MIRA.character_id, pilot_name: 'Mira Tash', ships: 13, m3: 92_000, isk: 340 * MILLION, state: 'ready' },
        { pilot_id: 2112625430, pilot_name: 'Jorn Vask', ships: 22, m3: 118_000, isk: 510 * MILLION, state: 'bought' },
        { pilot_id: 2112625431, pilot_name: 'Halla Brenn', ships: 1, m3: 31_000, isk: 190 * MILLION, state: 'said_yes' },
    ],
    ships: [{ ...DRAKE, count: 12 }, { ...STABBER, count: 24 }],
}

const OURS = { corporation_id: 98681714, corporation_name: 'Rattini Tribe' }
const FOSFO = { corporation_id: 98741376, corporation_name: 'Black Kite' }
const group = (fields: Partial<AssetGroup>): AssetGroup => ({
    key: MIRA.character_id,
    name: MIRA.character_name,
    detail: '',
    character_id: null,
    ...OURS,
    main_name: null,
    best: [REVELATION, TYPHOON, DRAKE],
    characters: 1,
    pilots: 1,
    ships: 23,
    worth: 3_800 * MILLION,
    ...fields,
})
const overview = (fields: Partial<AssetsOverview>): AssetsOverview => ({
    ships: 46,
    worth: 9_400 * MILLION,
    pilots: 1,
    corporations: 1,
    characters: 3,
    corporation_id: null,
    corporation_name: '',
    reasons: [
        { reason: 'wrong_place', ships: 3, worth: 3_520 * MILLION },
        { reason: 'never_used', ships: 5, worth: 120 * MILLION },
        { reason: 'not_used_lately', ships: 9, worth: 640 * MILLION },
        { reason: 'cannot_fly', ships: 2, worth: 124 * MILLION },
        { reason: 'in_safety', ships: 0, worth: 0 },
    ],
    groups: [],
    more: 0,
    read_at: '2026-12-24T09:00:00Z',
    others: [],
    ...fields,
})
export const my_overview = overview({
    groups: [
        group({ character_id: MIRA.character_id }),
        group({ key: 2112625436, name: 'Mira Hauls', character_id: 2112625436, main_name: MIRA.character_name, best: [DRAKE], ships: 3, worth: 186 * MILLION }),
    ],
    others: [
        { character_id: 2112625437, character_name: 'Mira Scouts', corporation_name: OURS.corporation_name, is_read: true, has_ships: false },
        { character_id: 2112625438, character_name: 'Mira Trades', corporation_name: OURS.corporation_name, is_read: false, has_ships: false },
    ],
})
export const alliance_overview = overview({
    ships: 65_200,
    pilots: 612,
    corporations: 2,
    characters: 1_900,
    more: 12,
    read_at: null,
    groups: [
        group({ key: OURS.corporation_id, name: OURS.corporation_name, characters: 540, pilots: 180, ships: 21_400, worth: 900_000 * MILLION }),
        group({ key: FOSFO.corporation_id, name: FOSFO.corporation_name, ...FOSFO, characters: 320, pilots: 104, ships: 11_800, worth: 510_000 * MILLION }),
    ],
})

const ship = (fields: Partial<AssetShip>): AssetShip => ({
    ...MIRA,
    ...OURS,
    ...REVELATION,
    group_name: 'Dreadnought',
    pilot_id: MIRA.character_id,
    pilot_name: MIRA.character_name,
    count: 1,
    place: FRARN_FORT,
    in_asset_safety: false,
    last_used: '2026-03-04',
    reason: 'wrong_place',
    worth: 3_100 * MILLION,
    ...fields,
})
/** One pilot's, over two characters. */
export const pilot_ships: AssetShip[] = [
    ship({ ...DRAKE, group_name: 'Combat Battlecruiser', character_id: 2112625436, character_name: 'Mira Hauls', place: DAL, count: 3, last_used: null, reason: 'never_used', worth: 186 * MILLION }),
    ship({}),
    ship({ ...RIFTER, group_name: 'Frigate', place: UNREADABLE, count: 4, last_used: '2026-12-19', reason: null, worth: 4 * MILLION }),
]
/** One hull's, over two corporations. */
export const hull_ships: AssetShip[] = [
    ship({}),
    ship({ ...FOSFO, character_id: 2112625431, character_name: 'Teo Hauls', pilot_id: 2112625433, pilot_name: 'Teo Harrow', place: HEK, last_used: null, reason: 'never_used' }),
]
