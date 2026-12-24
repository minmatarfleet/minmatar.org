// Fixtures for the Ship orders tabs. Made-up pilots and prices.
import type { MyShipOrder, ShipOrderCatalog, SupplyOrder } from '@dtypes/api.minmatar.org'

export const TODAY = '2026-12-24'
const AMAMAKE = { location_id: 1001, name: 'Amamake' }
const HUOLA = { location_id: 1002, name: 'Huola' }

const fit = (fitting_id: number, ship_id: number, name: string, ship_name: string, price: number | null, m3: number, doctrine_ids = [1], on_contract = 0) =>
    ({ fitting_id, ship_id, name, ship_name, price, parts_isk: price && Math.round(price * 0.8), m3, doctrine_ids, on_contract })

export const catalog: ShipOrderCatalog = {
    can_order: true,
    destinations: [AMAMAKE, HUOLA],
    destination: AMAMAKE,
    doctrines: [{ id: 1, name: 'Typhoons' }, { id: 2, name: 'Frigates' }],
    fits: [
        fit(11, 644, 'Torpedo Typhoon', 'Typhoon', 325_000_000, 50_400),
        fit(12, 11987, '10mn Guardian', 'Guardian', 306_000_000, 10_300, [1], 2),
        fit(13, 640, 'Scorpion', 'Scorpion', 263_000_000, 50_300),
        fit(14, 634, '10mn Exequror', 'Exequror', 45_000_000, 10_200),
        fit(15, 12017, 'Devoter', 'Devoter', null, 10_400),
        fit(16, 587, 'Arty Rifter', 'Rifter', 12_000_000, 2_600, [2]),
    ],
    max_ships: 50,
    minimum_fee: 20_000_000,
    minimum_m3: 50_000,
    contract_isk: 10_000_000_000,
    ready_on: '2026-12-30',
}
export const no_contract_access: ShipOrderCatalog = { ...catalog, can_order: false }

const line = (fitting_id: number, ship_id: number, name: string, quantity: number, parts: number, price: number) =>
    ({ fitting_id, ship_id, name, quantity, parts_isk: parts * quantity, price: price * quantity })
const ships = [
    line(11, 644, 'Torpedo Typhoon', 5, 260_000_000, 325_000_000),
    line(12, 11987, '10mn Guardian', 3, 268_000_000, 306_000_000),
    line(14, 634, '10mn Exequror', 4, 34_000_000, 45_000_000),
]

export const ordered: MyShipOrder = {
    id: 1,
    status: 'open',
    destination: AMAMAKE,
    location_name: 'Amamake - Freeport',
    buyer: { character_id: 90000101, character_name: 'Mara Oske' },
    supplier: null,
    ships,
    ship_count: 12,
    price: 2_723_000_000,
    ordered_on: TODAY,
    buying_on: '2026-12-26',
    sent_on: '2026-12-27',
    ready_on: '2026-12-30',
    accept_by: null,
    missing: '',
    late: false,
    can_cancel: true,
}
const kara = { character_id: 90000102, character_name: 'Kara Voss' }
export const buying: MyShipOrder = { ...ordered, id: 2, status: 'buying', supplier: kara, ordered_on: '2026-12-23', buying_on: TODAY, can_cancel: false }
export const ready: MyShipOrder = {
    ...buying, id: 3, status: 'ready', accept_by: '2026-12-31T12:00:00Z', missing: '2 × Large Core Defense Field Extender I',
}

export const open_order: SupplyOrder = {
    ...ordered,
    can_cancel: undefined,
    parts_isk: 2_240_000_000,
    freight_isk: 235_000_000,
    required_isk: 2_475_000_000,
    you_make: 248_000_000,
    volume_m3: 323_700,
    freight_contracts: 1,
    contract_m3: 323_700,
    contract_collateral: 2_240_000_000,
    contract_reward: 235_000_000,
    fitting_order_id: null,
    accept_days: 7,
    problem: '',
    problem_detail: '',
} as SupplyOrder
export const second_order: SupplyOrder = {
    ...open_order, id: 5, destination: HUOLA, location_name: 'Huola - Hub', ships: ships.slice(1), ship_count: 7, you_make: 180_000_000,
    buyer: { character_id: 90000103, character_name: 'Tovil Harn' },
}
export const to_buy: SupplyOrder = { ...open_order, status: 'buying', supplier: kara, fitting_order_id: 57 }
export const to_send: SupplyOrder = { ...to_buy, status: 'bought', freight_contracts: 2, contract_m3: 161_850, contract_collateral: 1_120_000_000, contract_reward: 117_500_000 }
export const to_contract: SupplyOrder = { ...to_buy, status: 'sent' }
export const wrong_price: SupplyOrder = { ...to_contract, problem: 'price', problem_detail: '3,000,000,000' }
export const contract_up: SupplyOrder = { ...to_buy, status: 'ready', accept_by: '2026-12-31T12:00:00Z' }
