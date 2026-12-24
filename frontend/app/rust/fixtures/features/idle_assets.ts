// Fixtures for the Assets pages. Made-up pilots, places and prices.
import type { AllAssets, AssetHangar, AssetToBring, IdleAssets } from '@dtypes/api.minmatar.org'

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
export const all_assets: AllAssets = { assets_seen: true, private: true, hangars: many_hangars }
