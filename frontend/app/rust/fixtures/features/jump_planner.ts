import type { JumpCynoPilot, JumpRoute, JumpShips } from '@dtypes/api.minmatar.org'
import type { JumpChoice, JumpPage } from '@helpers/jump_planner'

/** A dreadnought's jumps (docs/universe/jump-planner.md). Pilots, places and counts are invented; the groups are real, for their logos. */
const PILOT = { character_id: 634915984, character_name: 'Kael Vorstadt' }
const HALVAR = { system_id: 1, system_name: 'Halvar', x: 0, y: 0, held_by: 'minmatar' as const, closed: false }
const NAGLFAR = { type_id: 19722, type_name: 'Naglfar' }

export const choice: JumpChoice = { ship: 19722, pilot: PILOT.character_id, from: 1, to: 4, at: '19:20', fatigue: 0, stops: [], plan: '', open: -1 }

export const ships: JumpShips = {
    owned: [
        { ...NAGLFAR, ...PILOT, system: { system_id: 1, system_name: 'Halvar' }, can_undock: true },
        { type_id: 73787, type_name: 'Naglfar Fleet Issue', ...PILOT, system: { system_id: 9, system_name: 'Oskeld' }, can_undock: false },
        { type_id: 22852, type_name: 'Hel', character_id: 92532650, character_name: 'Ilka Danesh of the Very Long Watch', system: null, can_undock: true },
    ],
    others: [
        { type_id: 37604, type_name: 'Apostle' },
        NAGLFAR,
        { type_id: 24483, type_name: 'Nidhoggur' },
        { type_id: 28844, type_name: 'Rhea' },
        { type_id: 19720, type_name: 'Revelation' },
    ],
}

const at = (clock: string) => `2026-12-23T${clock}:00Z`
const nothing_lost = { capitals_lost: 0, cyno_ships_lost: [0, 0, 0, 0, 0, 0], killers: [], killer_count: 0 }
const warehouse = { name: 'Six Kin Warehouse', place: '4, Moon 2', lets_in: true, is_structure: false }

export const route: JumpRoute = {
    ship: NAGLFAR,
    origin: HALVAR,
    destination: { system_id: 4, system_name: 'Tovrin', x: 0.5, y: 11, held_by: null, closed: false },
    leaving: at('19:20'),
    fatigue: { minutes: 0, source: 'typed' },
    assumed_skills: false,
    range_ly: 7,
    needs_keepstar: false,
    stuck: false,
    watching_undock: false,
    can_ask: true,
    ask: null,
    other_ask: null,
    problem: null,
    total_ly: 14.3,
    fuel: 21500,
    fuel_name: 'Hydrogen Isotopes',
    plan: 'straight',
    plans: [
        {
            key: 'straight', rest_system_name: '', leaves: at('19:20'), takes_minutes: 15, last_red_seconds: 1756, fatigue_minutes: 300,
            timings: [
                { arrive: at('19:20'), red_seconds: 408, jump: at('19:27'), rests: false },
                { arrive: at('19:27'), red_seconds: 444, jump: at('19:34'), rests: false },
                { arrive: at('19:34'), red_seconds: 1756, jump: null, rests: false },
            ],
        },
        {
            key: 'rest_all', rest_system_name: '', leaves: at('19:20'), takes_minutes: 122, last_red_seconds: 186, fatigue_minutes: 31,
            timings: [
                { arrive: at('19:20'), red_seconds: 408, jump: at('20:18'), rests: true },
                { arrive: at('20:18'), red_seconds: 444, jump: at('21:22'), rests: true },
                { arrive: at('21:22'), red_seconds: 186, jump: null, rests: false },
            ],
        },
    ],
    stops: [
        {
            system_id: 2, system_name: 'Oskeld', x: 1.5, y: 5, held_by: 'amarr', closed: true, ly: 5.8, dock: 'held', dock_name: '',
            stations: [{ ...warehouse, name: 'Imperial Armaments Factory', lets_in: false }],
            capitals_lost: 4, cyno_ships_lost: [2, 1, 1, 4, 3, 6], killer_count: 8, cyno_pilots: 4, asked: null,
            killers: [
                { entity_id: 99003581, kind: 'alliance', name: 'Fraternity.', capitals: 3, force_recons: 0, black_ops: 0 },
                { entity_id: 1900696668, kind: 'alliance', name: 'The Initiative.', capitals: 0, force_recons: 1, black_ops: 0 },
            ],
            others: [
                { system_id: 5, system_name: 'Vesker', x: 2, y: 5.6, held_by: null, closed: false, ly_in: 6.1, ly_on: 6.6, red_seconds: 426, dock: 'nowhere', dock_name: '', capitals_lost: 0, cyno_pilots: 0 },
                { system_id: 6, system_name: 'Ildur', x: 2.4, y: 5.4, held_by: null, closed: false, ly_in: 6.2, ly_on: 6.9, red_seconds: 432, dock: 'docks', dock_name: 'Core Complexion Factory', capitals_lost: 2, cyno_pilots: 2 },
                { system_id: 7, system_name: 'Morvane', x: 1, y: 5.9, held_by: null, closed: false, ly_in: 6.4, ly_on: 5.9, red_seconds: 444, dock: 'kicks_out', dock_name: '', capitals_lost: 0, cyno_pilots: 3 },
                { system_id: 8, system_name: 'Sulen', x: 0.6, y: 5.2, held_by: null, closed: false, ly_in: 5.4, ly_on: 6.8, red_seconds: 384, dock: 'docks', dock_name: 'Six Kin Warehouse', capitals_lost: 0, cyno_pilots: 1 },
            ],
        },
        {
            system_id: 3, system_name: 'Brennir', x: -0.6, y: 9.6, held_by: null, closed: false, ly: 6.4, dock: 'docks', dock_name: warehouse.name,
            stations: [warehouse, { ...warehouse, name: 'Boundless Creation Warehouse', lets_in: false }], ...nothing_lost, cyno_pilots: 2, asked: null, others: [],
        },
        {
            system_id: 4, system_name: 'Tovrin', x: 0.5, y: 11, held_by: null, closed: false, ly: 2.1, dock: 'docks', dock_name: 'Core Complexion Factory',
            stations: [{ ...warehouse, name: 'Core Complexion Factory' }], ...nothing_lost, cyno_pilots: 12, asked: null, others: [],
        },
    ],
    map: [
        { x: 1.7, y: 4.6, held_by: 'amarr' }, { x: 2.1, y: 4.9, held_by: 'amarr' }, { x: -0.4, y: -0.6, held_by: 'minmatar' },
        { x: 0.3, y: -0.3, held_by: 'minmatar' }, { x: 4, y: 8, held_by: null }, { x: -5, y: 3, held_by: null },
    ],
}

const page = (fields: Partial<JumpRoute>, chosen: Partial<JumpChoice> = {}): JumpPage => ({ choice: { ...choice, ...chosen }, ships, route: { ...route, ...fields } })
const no_route = { stops: [], plans: [], plan: '', total_ly: 0, fuel: 0 }

export const planned = page({})
export const stop_open = page({}, { open: 0 })
export const fatigue_unseen = page({ fatigue: { minutes: 0, source: 'unknown' } }, { fatigue: null })
export const too_far = page({ ...no_route, problem: 'no_route' })
export const stuck = page({ ...no_route, ship: ships.owned[1], origin: { ...route.stops[0], system_id: 9 }, destination: null, stuck: true }, { ship: 73787, from: 9, to: 0 })
export const no_keepstar = page({
    ship: ships.owned[2], needs_keepstar: true,
    stops: route.stops.map(stop => ({ ...stop, dock: 'nowhere' as const, dock_name: '', stations: [] })),
}, { ship: 22852, pilot: 92532650 })
export const no_capital: JumpPage = { choice: { ...choice, ship: 0, pilot: 0, from: 0, to: 0 }, ships: { ...ships, owned: [] }, route: null }

const query = 'ship=19722&pilot=634915984&from=1&to=4&at=19%3A20'
const asked = { asked: 2, unanswered: 2, character_id: null, character_name: '' }
const [oskeld, brennir, tovrin] = route.stops
export const asked_for = page({
    ask: { id: 7, query },
    stops: [
        { ...oskeld, asked: { asked: 4, unanswered: 1, character_id: 92532650, character_name: 'Mara Kesh' } },
        { ...brennir, asked },
        { ...tovrin, asked: { ...asked, unanswered: 0 } },
    ],
})
export const other_ask = page({ other_ask: { id: 7, query: 'ship=19722&to=9', stops: [{ system_name: 'Haldis', at: at('18:05'), asked: { ...asked, unanswered: 1, character_id: 92532650, character_name: 'Mara Kesh' } }] } })
export const nobody_to_ask = page({ stops: route.stops.map(stop => ({ ...stop, cyno_pilots: 0 })) })
export const cannot_ask = page({ can_ask: false })
export const ask_failed = { ...planned, failed: 'That time has passed. Pick another' }
export const watching = { ...stuck, route: { ...stuck.route as JumpRoute, watching_undock: true } }

const rapier = { ship_name: 'Rapier', system_name: 'Oskeld' }
export const cyno_pilots: JumpCynoPilot[] = [
    { character_id: 92532650, character_name: 'Mara Kesh', can_be_asked: true, ships: [rapier] },
    { character_id: 634915984, character_name: 'Oden Brask', can_be_asked: true, ships: [{ ship_name: 'Arazu', system_name: 'Tovrin' }, rapier] },
    { character_id: 2112625428, character_name: 'Tivra Nohl of the Very Long Watch', can_be_asked: false, ships: [] },
]
