// Fixtures for Freight › Ships and its settings. Made-up pilots.
import type { MyShipBooking, ShipBooking, ShipHaulingOverview, ShipOfferOptions, ShipRun, ShipsState } from '@dtypes/api.minmatar.org'

export const TODAY = '2026-12-23'
const LEAVES = '2026-12-27'
const AMAMAKE = { location_id: 1001, name: 'Amamake' }
const HUOLA = { location_id: 1002, name: 'Huola' }
const OUT = { origin: AMAMAKE, destination: HUOLA }
const BACK = { origin: HUOLA, destination: AMAMAKE }

const ship = (item_id: number, type_id: number, name: string, value: number, m3: number, location_id = AMAMAKE.location_id) => ({
    item_id, type_id, name, value, m3, fee: m3 * 50, location_id, character_name: 'Arna Kvist',
})

const ships = [
    ship(1, 17920, 'Bhaalgorn', 1_180_000_000, 486_000),
    ship(2, 17738, 'Machariel', 890_000_000, 595_000),
    ship(3, 17740, 'Vindicator', 1_020_000_000, 486_000),
    ship(4, 29990, 'Loki', 510_000_000, 80_000),
    ship(5, 12015, 'Muninn', 320_000_000, 96_000),
    ship(6, 24702, 'Hurricane', 95_000_000, 216_000),
    ship(7, 17736, 'Nightmare', 940_000_000, 486_000),
    ship(8, 641, 'Megathron', 410_000_000, 486_000),
    ship(9, 24702, 'Hurricane', 95_000_000, 216_000, HUOLA.location_id),
]

const run = (run_id: number, character_name: string, ship_name: string, ship_type_id: number, room_value: number, leaves_on: string, delivered: number): ShipsState['runs'][number] => ({
    run_id, character_id: 90000100 + run_id, character_name, ship_name, ship_type_id, leaves_on, delivered,
    origin_id: AMAMAKE.location_id, destination_id: HUOLA.location_id, room_value, room_m3: 1_500_000,
})

export const picking: ShipsState = {
    can_book: true,
    assets_seen: true,
    has_capital: true,
    program_limit: 10_000_000_000,
    program_room: 4_370_000_000,
    deliver_days: 3,
    routes: [OUT, BACK],
    ships,
    runs: [
        run(1, 'Maeve Kestrel', 'Nidhoggur', 24483, 2_600_000_000, LEAVES, 41),
        run(2, 'Torvald Enn', 'Lif', 37606, 1_400_000_000, '2026-12-29', 0),
    ],
    bookings: [],
    run: null,
    waiting_for_room: false,
    waiting_routes: [],
}

export const run_on_second_route: ShipsState = { ...picking, routes: [{ origin: AMAMAKE, destination: { location_id: 1003, name: 'Kourmonen' } }, OUT] }
export const nobody_heading: ShipsState = { ...picking, runs: [] }
export const waiting_for_hauler: ShipsState = { ...nobody_heading, waiting_routes: [OUT] }
export const no_room: ShipsState = { ...picking, program_room: 0 }
export const no_ships: ShipsState = { ...picking, ships: [] }

export const offer_options: ShipOfferOptions = {
    capitals: [
        { character_id: 90000001, character_name: 'Arna Kvist', type_id: 24483, name: 'Nidhoggur', bay_m3: 1_000_000, needs_access: false },
        { character_id: 90000001, character_name: 'Arna Kvist', type_id: 37606, name: 'Lif', bay_m3: 2_000_000, needs_access: false },
    ],
    routes: [OUT, BACK],
    limit: 2_000_000_000,
    needs_check: true,
}
export const offer_without_access: ShipOfferOptions = {
    ...offer_options,
    capitals: offer_options.capitals.map((capital) => ({ ...capital, needs_access: true })),
}

const own_booking: MyShipBooking = {
    ...OUT,
    booking_id: 11,
    status: 'booked',
    character_id: 90000001,
    character_name: 'Arna Kvist',
    ships: [{ type_id: 17920, name: 'Bhaalgorn', fee: 24_300_000 }, { type_id: 17738, name: 'Machariel', fee: 29_750_000 }],
    value: 2_070_000_000,
    fee: 54_050_000,
    title: 'Arna Kvist - Huola',
    problem: '',
    problem_detail: '',
    contract_checked: false,
    hauler_id: 90000101,
    hauler_name: 'Maeve Kestrel',
    leaves_on: LEAVES,
    send_by: '2026-12-26',
    due_on: '2026-12-30',
    days_late: 0,
    help_asked: false,
    ticket_url: '',
}
export const booked = own_booking
export const booked_wrong_price: MyShipBooking = { ...own_booking, status: 'sent', contract_checked: true, problem: 'price', problem_detail: '5,000,000' }
export const booked_moving: MyShipBooking = { ...own_booking, status: 'on_board' }
export const booked_late: MyShipBooking = { ...own_booking, status: 'on_board', days_late: 2 }
export const booked_arrived: MyShipBooking = { ...own_booking, status: 'returned' }

const row = (booking_id: number, character_name: string, status: string, names: [number, string][], value: number, more: Partial<ShipBooking> = {}): ShipBooking => ({
    booking_id, status, character_name, character_id: 90000200 + booking_id,
    ships: names.map(([type_id, name]) => ({ type_id, name, fee: 10_000_000 })),
    value, fee: names.length * 10_000_000, title: `${character_name} - Huola`,
    problem: '', problem_detail: '', contract_checked: status !== 'booked', ...more,
})

export const run_waiting: ShipRun = {
    ...OUT,
    run_id: 1,
    status: 'checking',
    character_id: 90000101,
    character_name: 'Maeve Kestrel',
    ship_type_id: 24483,
    ship_name: 'Nidhoggur',
    leaves_on: LEAVES,
    due_on: '2026-12-30',
    limit: 2_000_000_000,
    value: 0,
    bay_m3: 2_000_000,
    m3: 0,
    earns: 0,
    bookings: [],
}
export const run_empty: ShipRun = { ...run_waiting, status: 'open' }
export const run_loading: ShipRun = {
    ...run_empty,
    value: 1_980_000_000,
    m3: 1_216_400,
    earns: 60_820_000,
    bookings: [
        row(1, 'Arna Kvist', 'on_board', [[17738, 'Machariel']], 890_000_000),
        row(2, 'Bryn Solvei', 'sent', [[29990, 'Loki'], [12015, 'Muninn']], 830_000_000),
        row(3, 'Eirik Vos', 'sent', [[24702, 'Hurricane']], 95_000_000, { problem: 'ships', problem_detail: 'Rifter' }),
        row(4, 'Halla Brekk', 'booked', [[12015, 'Muninn']], 320_000_000),
    ],
}
export const run_delivering: ShipRun = {
    ...run_loading,
    status: 'arrived',
    bookings: [
        row(1, 'Arna Kvist', 'delivered', [[17738, 'Machariel']], 890_000_000),
        row(2, 'Bryn Solvei', 'on_board', [[29990, 'Loki'], [12015, 'Muninn']], 830_000_000),
        row(3, 'Eirik Vos', 'returned', [[24702, 'Hurricane']], 95_000_000),
    ],
}

export const hauling_overview: ShipHaulingOverview = {
    on_the_way: 5_630_000_000,
    settings: { hauler_limit: 2_000_000_000, program_limit: 10_000_000_000, fee_per_m3: 50, deliver_days: 3 },
    checks: [{
        user_id: 5, character_id: 90000005, character_name: 'Halla Brekk', ship_name: 'Nidhoggur', leaves_on: LEAVES,
        origin: 'Amamake', destination: 'Huola', alliance_days: 440, fleets: 31, capitals: ['Nidhoggur', 'Naglfar'], delivered: 0,
    }],
    haulers: [
        { user_id: 6, character_id: 90000006, character_name: 'Maeve Kestrel', delivered: 41, days_late: 0, value: 1_980_000_000, limit: 4_000_000_000, removed: false, on_board: [] },
        { user_id: 7, character_id: 90000007, character_name: 'Torvald Enn', delivered: 12, days_late: 2, value: 1_650_000_000, limit: 2_000_000_000, removed: false, on_board: [{ booking_id: 21, character_name: 'Bryn Solvei', ships: ['Loki', 'Muninn'] }] },
    ],
}
export const hauling_removed: ShipHaulingOverview = {
    ...hauling_overview,
    haulers: [{ ...hauling_overview.haulers[1], days_late: 0, removed: true }],
}
export const hauling_nothing: ShipHaulingOverview = { ...hauling_overview, on_the_way: 0, checks: [], haulers: [] }
