// Fixtures for the Assets pages. Made-up pilots, places and prices.
import type { AllAssets, AssetAsk, AssetHangar, AssetOrganizer, AssetPilot, AssetStaging, AssetToBring, FarDoctrineShips, IdleAssets, IdleCapitals, NeededItems } from '@dtypes/api.minmatar.org'

const MILLION = 1_000_000
const MIRA = { character_id: 2112625428, character_name: 'Mira Tash' }
const OTHERS = ['Jorn Vask', 'Teo Harrow', 'Sela Kort', 'Orin Dahl', 'Vyra Kell'].map((character_name, index) => ({ character_id: 2112625430 + index, character_name }))

const HEK = { location_id: 60005686, system_name: 'Hek', station: 'Boundless Creation Factory' }
const DAL = { location_id: 60004588, system_name: 'Dal', station: 'Brutor Tribe Bureau' }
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
    m3: 50_000,
    worth: 210 * MILLION,
    ...ship,
})

export const revelation_to_bring = to_bring({ ...REVELATION, is_capital: true, from_system_id: 30002512, from_system: 'Frarn', m3: 1_300_000, worth: 3_100 * MILLION })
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
    characters: [MIRA],
    worth: 62 * MILLION,
    in_asset_safety: false,
    to_free: 0,
    ...fields,
})

export const hangars: AssetHangar[] = [
    hangar({
        kinds: [{ ...TYPHOON, count: 2 }, { ...DRAKE, count: 3 }, { ...STABBER, count: 1 }, { ...RIFTER, count: 4 }, { type_id: 24702, type_name: 'Hurricane', count: 3 }],
        ships: 13,
        characters: [MIRA, ...OTHERS],
        worth: 640 * MILLION,
    }),
    hangar({ place: DAL, kinds: [{ ...STABBER, count: 6 }], ships: 6, worth: 84 * MILLION, in_asset_safety: true, to_free: 12.6 * MILLION }),
    hangar({ place: UNREADABLE }),
]

export const many_hangars: AssetHangar[] = [
    ...hangars,
    ...['Rens', 'Pator', 'Frarn', 'Teonusude', 'Lulm', 'Evati', 'Ofstold'].map((system_name, index) =>
        hangar({ place: { location_id: 60001000 + index, system_name, station: `${system_name} Logistic Support` }, kinds: [{ ...RIFTER, count: 2 }], ships: 2, worth: MILLION })
    ),
]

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
    rest: hangars,
}

export const nothing_idle: IdleAssets = { ...idle_assets, bring: [], items: [], item_contracts: [], rest: [] }
export const all_assets: AllAssets = { assets_seen: true, private: true, organizers: 0, hangars: many_hangars }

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

const capitals_in = (system_name: string, location_id: number, [dreadnoughts, carriers, force_auxiliaries, idle]: number[]) => ({
    place: { location_id, system_name, station: null },
    dreadnoughts,
    carriers,
    force_auxiliaries,
    supers: 0,
    idle,
    total: dreadnoughts + carriers + force_auxiliaries,
})
export const idle_capitals: IdleCapitals = {
    idle: 102,
    total: 193,
    sees_supers: false,
    stagings,
    places: [
        capitals_in('Amamake', stagings[0].location_id, [60, 30, 10, 40]),
        capitals_in('Siseide', stagings[1].location_id, [30, 15, 5, 20]),
        capitals_in('Frarn', FRARN, [16, 0, 0, 14]),
        ...['Meildolf', 'Todrir', 'Lulm', 'Ennur', 'Evati', 'Dal'].map((name, index) => capitals_in(name, FRARN + 1 + index, [3, 1, 0, index === 5 ? 0 : 4])),
    ],
}

const pilot = (index: number, fields: Partial<AssetPilot>): AssetPilot => ({
    user_id: index + 1,
    ...REVELATION,
    location_id: FRARN,
    pilot_id: 2112625428 + index,
    pilot_name: ['Mira Tash', 'Jorn Vask', 'Sten Orlo', 'Halla Brenn', 'Doran Kett', 'Teo Harrow'][index],
    count: 1,
    system_name: 'Frarn',
    last_flown: null,
    answer: null,
    ...fields,
})
export const capital_pilots: AssetPilot[] = [
    pilot(0, { count: 6 }),
    pilot(1, { count: 3, type_id: 19722, type_name: 'Naglfar', last_flown: '2026-07-02' }),
    pilot(2, { count: 2, type_id: 19724, type_name: 'Moros', last_flown: '2026-08-14' }),
    pilot(3, { count: 2, type_id: 19726, type_name: 'Phoenix' }),
    pilot(4, { type_id: 42124, type_name: 'Zirnitra', last_flown: '2026-09-01' }),
    pilot(5, { last_flown: '2026-09-02' }),
]
export const answered_pilots: AssetPilot[] = capital_pilots.slice(0, 5).map((row, index) => ({ ...row, answer: (['moving', 'selling', 'keeping', '', null] as const)[index] }))

export const far_doctrine_ships: FarDoctrineShips = {
    far: 110,
    stagings,
    ships: [
        { type_id: 22456, type_name: 'Sabre', at: [40, 20], elsewhere: 60 },
        { ...TYPHOON, at: [60, 0], elsewhere: 50 },
    ],
}
export const needed_items: NeededItems = {
    items: [
        { type_id: 3057, type_name: 'Mega Pulse Laser II', need: 600, have: 800, worth: 2_400 * MILLION },
        { type_id: 2446, type_name: 'Ogre II', need: 300, have: 900, worth: 240 * MILLION },
    ],
}
export const organizers: AssetOrganizer[] = capital_pilots.slice(0, 3).map(({ user_id, pilot_id, pilot_name }) => ({ user_id, pilot_id, pilot_name }))
