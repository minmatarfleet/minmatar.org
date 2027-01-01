/** Combat logs on their fleet: a brawler's, a logistics pilot's, and one without a shot. Everyone is invented. */
import type { CombatLog, CombatLogItem, Repairs } from '@dtypes/api.minmatar.org'
import type { FleetCombatLog } from '@dtypes/layout_components'
import { combat_log } from './fleets'

const at = (seconds: number) => `2026.12.01 ${new Date(Date.UTC(2026, 11, 1, 19, 24) + seconds * 1000).toISOString().slice(11, 19)}`

const row = (name: string, over: Partial<CombatLogItem>): CombatLogItem => ({
    name, category: 'Enemy', volleys_from: 0, damage_from: 0, max_from: 0, avg_from: 0,
    volleys_to: 0, damage_to: 0, reps_to: 0, max_to: 0, avg_to: 0,
    first: new Date('2026-12-01T19:24:00Z'), last: new Date('2026-12-01T19:38:00Z'), ...over,
})

/** Three bursts over fourteen minutes. */
const times = (given: 'damage_to' | 'reps_to') => [0, 10, 20, 40, 60, 300, 310, 330, 350, 700, 720, 760, 800, 840]
    .map((seconds, index) => row(at(seconds), { category: 'TimeBucket', [given]: 1200 + index * 310, damage_from: index % 3 === 0 ? 1450 : 0 }))

const base = {
    logged_events: 480, damage_done: 0, damage_taken: 9205, start: new Date('2026-12-01T19:24:00Z'), end: new Date('2026-12-01T19:38:00Z'),
    db_id: 5501, user_id: 3, fitting_id: 0, fleet_id: 3794, character_name: 'Tarsus Rennir', armor_repaired: 0, shield_repaired: 0,
    repairs: [], rep_modules: [],
}
const hit = (damage: number, entity: string) => ({ event_time: at(20), damage, direction: 'to' as const, entity, weapon: '425mm AutoCannon II', outcome: 'Wrecks', location: 'Huola', text: '' })

export const brawler_log: CombatLog = {
    ...base,
    damage_done: 43160,
    enemies: [
        row('Oren Ferrow[TEST](Harbinger)', { damage_to: 9973, volleys_to: 36, damage_from: 1138, volleys_from: 4 }),
        row('Rhea Castell[TEST](Maller)', { damage_to: 33187, volleys_to: 33, damage_from: 7161, volleys_from: 1 }),
        row('Yven Thane[TEST](Coercer)', { damage_from: 906, volleys_from: 3 }),
    ],
    weapons: [
        row('Heavy Pulse Laser II', { category: 'Weapon', damage_from: 9205, avg_from: 253 }),
        row('425mm AutoCannon II', { category: 'Weapon', damage_to: 39616, avg_to: 445 }),
        row('Hammerhead II', { category: 'Weapon', damage_to: 3544, avg_to: 81 }),
    ],
    times: times('damage_to'),
    max_to: hit(689, 'Rhea Castell[TEST](Maller)'),
    max_from: hit(406, 'Oren Ferrow[TEST](Harbinger)'),
}

/** More pilots than show at first. */
export const big_fight_log: CombatLog = {
    ...brawler_log,
    enemies: Array.from({ length: 24 }, (_, index) => row(`Pilot Number ${index + 1}[TEST](Omen)`, { damage_to: 9000 - index * 300, volleys_to: 30 - index })),
}

const repaired = (name: string, repairs_to: number, cycles_to: number): Repairs => ({
    name, category: 'Entity', rep_type: 'armor', cycles_to, repairs_to, max_to: 384, avg_to: 350,
    first: new Date('2026-12-01T19:24:00Z'), last: new Date('2026-12-01T19:38:00Z'),
})

export const logistics_log: CombatLog = {
    ...base,
    db_id: 5502,
    user_id: 4,
    character_name: 'Tor Aldrik',
    damage_taken: 8514,
    armor_repaired: 29728,
    repairs: [repaired('Rupture [TEST] [Ida Renko] -', 10167, 29), repaired('Hurricane [TEST] [Bren Hakkar] -', 19561, 1)],
    enemies: [row('Yven Thane[TEST](Coercer)', { damage_from: 8514, volleys_from: 34 })],
    weapons: [row('Scorch M', { category: 'Weapon', damage_from: 8514, avg_from: 251 })],
    times: times('reps_to'),
    max_to: null as unknown as CombatLog['max_to'],
    max_from: hit(405, 'Yven Thane[TEST](Coercer)'),
}

export const quiet_log: CombatLog = {
    ...base, damage_taken: 0, enemies: [], weapons: [], times: [],
    max_to: null as unknown as CombatLog['max_to'], max_from: null as unknown as CombatLog['max_from'],
}

/** What a Fleet Commander may read: the last pilot sent two. */
export const shared_logs: FleetCombatLog[] = [
    combat_log,
    { ...combat_log, id: 5502, user_id: 4, character_name: 'Tor Aldrik' },
    { ...combat_log, id: 5503, user_id: 4, character_name: 'Tor Aldrik' },
]
