import type { FleetScouting, ScoutOption, ScoutReport, ScoutRequest } from '@helpers/api.minmatar.org/fleets'

/** What an FC asked Recon to watch (docs/fleets/scouting.md). Pilots and counts are invented; the groups are real, for their logos. */
const RURIK = { character_id: 634915984, character_name: 'Rurik Holt' }
const ILKA = { character_id: 92532650, character_name: 'Ilka Danesh of the Very Long Watch' }

/** EVE times on the bars stay put; "min ago" is counted from now. */
export const minutes_ago = (minutes: number): string => new Date(Date.now() - minutes * 60_000).toISOString()

const nothing = { alliance_id: null, type_id: null, type_name: '', timer_state: '', timer_at: null }
const FORTIZAR = { ...nothing, type_id: 35833, type_name: 'Fortizar', timer_state: 'armor', timer_at: '2026-12-23T18:45:00Z' }
const ASTRAHUS = { ...nothing, type_id: 35832, type_name: 'Astrahus' }
const GROUPS = [
    { id: 99003581, name: 'Fraternity.' },
    { id: 1900696668, name: 'The Initiative.' },
    { id: 99005338, name: 'Pandemic Horde' },
    { id: 498125261, name: 'Test Alliance Please Ignore' },
]

const location = (key: string, name: string, why: Partial<ScoutOption>): ScoutOption => ({ key, name, form_up: false, count_capitals: false, ...nothing, ...why })
const request = (id: number, name: string, fields: Partial<ScoutRequest> = {}): ScoutRequest => ({
    id, name, ...nothing, scout: null, taken: false, mine: false, report: null, systems: [], history: [], count_capitals: false, capitals: null, ...fields,
})
const report = (id: number, fields: Partial<ScoutReport>): ScoutReport => ({
    id, created_at: minutes_ago(4), scout: RURIK, system_name: 'Siseide', note: '', pilots: 0, resolved: true, hostile: 0, neutral: 0, friendly: 0, groups: [], ...fields,
})
const counts = (...values: number[]) => values.map((count, index) => ({ kind: 'alliance' as const, id: GROUPS[index].id, name: GROUPS[index].name, count }))

const siseide = request(1, 'Siseide', {
    ...FORTIZAR, scout: RURIK, taken: true,
    report: report(1, { pilots: 231, hostile: 212, neutral: 11, friendly: 8, note: 'Two dreads logged in on the Fortizar.', groups: counts(138, 41, 22, 11) }),
    history: [{ at: '2026-12-23T18:02:00Z', count: 64, fleet_id: null }, { at: '2026-12-23T18:14:00Z', count: 143, fleet_id: null }, { at: '2026-12-23T18:26:00Z', count: 212, fleet_id: null }],
})
const auga = request(2, 'Auga', {
    ...ASTRAHUS, scout: ILKA, taken: true,
    report: report(2, { created_at: minutes_ago(18), scout: ILKA, system_name: 'Auga', pilots: 19, hostile: 7, neutral: 2, friendly: 10, groups: counts(4, 3) }),
    history: [{ at: '2026-12-23T18:12:00Z', count: 7, fleet_id: null }],
})
const fraternity = request(3, 'Fraternity.', {
    alliance_id: GROUPS[0].id, scout: RURIK, taken: true,
    report: report(3, { pilots: 231, hostile: 138 }),
    systems: [{ system_name: 'Siseide', count: 138, at: minutes_ago(4), fleet_id: null }, { system_name: 'Auga', count: 4, at: minutes_ago(18), fleet_id: null }],
    history: [{ at: '2026-12-23T18:02:00Z', count: 31, fleet_id: null }, { at: '2026-12-23T18:14:00Z', count: 96, fleet_id: null }, { at: '2026-12-23T18:26:00Z', count: 142, fleet_id: null }],
})
const amamake = request(4, 'Amamake')
const horde = request(5, 'Pandemic Horde', { alliance_id: GROUPS[2].id })

export const nothing_asked: FleetScouting = {
    fleet_id: 3871, can_ask: true, can_scout: false, over: false, silence: '', requests: [],
    locations: [
        location('timer:1', 'Siseide', FORTIZAR),
        location('target:2', 'Auga', ASTRAHUS),
        location('form_up', 'Amamake', { form_up: true }),
    ],
    groups: GROUPS.map(({ id, name }) => location(`alliance:${id}`, name, { alliance_id: id })),
    capital_groups: GROUPS.slice(0, 2).map(({ id, name }) => location(`capitals:${id}`, name, { alliance_id: id, count_capitals: true })),
}
export const just_asked: FleetScouting = {
    ...nothing_asked,
    requests: [
        request(1, 'Siseide', { ...FORTIZAR, scout: RURIK, taken: true }),
        request(2, 'Auga', ASTRAHUS), amamake,
        request(3, 'Fraternity.', { alliance_id: GROUPS[0].id }),
    ],
}
export const fc_reads: FleetScouting = { ...nothing_asked, requests: [siseide, auga, fraternity, amamake] }
export const recon_opens: FleetScouting = { ...just_asked, can_ask: false, can_scout: true, locations: [], groups: [], capital_groups: [] }
export const recon_reports: FleetScouting = {
    ...recon_opens,
    requests: [
        request(1, 'Siseide', { ...FORTIZAR, scout: RURIK, taken: true, mine: true }),
        request(3, 'Fraternity.', { alliance_id: GROUPS[0].id, scout: RURIK, taken: true, mine: true }),
        amamake, horde,
    ],
}
export const recon_sent: FleetScouting = { ...recon_opens, requests: [{ ...siseide, mine: true }, amamake] }
export const nobody_there: FleetScouting = {
    ...nothing_asked,
    requests: [
        request(1, 'Siseide', { ...FORTIZAR, scout: RURIK, taken: true, report: report(1, {}) }),
        request(2, 'Auga', { scout: ILKA, taken: true, report: report(2, { pilots: 43, resolved: false }) }),
        request(3, 'Fraternity.', { alliance_id: GROUPS[0].id, report: report(3, { scout: null, system_name: '' }) }),
        request(4, 'Pandemic Horde', { alliance_id: GROUPS[2].id, report: report(4, { pilots: 40, resolved: false }) }),
    ],
}
const SYSTEMS = ['Siseide', 'Auga', 'Amamake', 'Dal', 'Huola', 'Kourmonen', 'Kamela', 'Sosala', 'Vard', 'Lantorn', 'Ezzara', 'Bosena']
export const many_asked: FleetScouting = {
    ...nothing_asked,
    requests: [
        ...SYSTEMS.map((name, index) => request(index + 1, name, index === 0 ? { ...FORTIZAR, scout: ILKA, taken: true } : {})),
        horde,
    ].map((row, index) => ({ ...row, id: index + 1 })),
}
const capitals = request(20, 'Fraternity.', {
    alliance_id: GROUPS[0].id, count_capitals: true,
    capitals: { count: 11, system_name: 'Siseide', at: '2026-12-29T19:10:00Z', active: 101, fleet_id: 3811, fleet_name: 'Clear the Siseide plex', hulls: [{ group_id: 485, count: 8 }, { group_id: 547, count: 4 }, { group_id: 1538, count: 2 }] },
    history: [{ at: '2026-12-21T18:30:00Z', count: 9, fleet_id: null }, { at: '2026-12-27T20:00:00Z', count: 6, fleet_id: null }, { at: '2026-12-29T19:10:00Z', count: 11, fleet_id: null }],
})
export const capitals_asked: FleetScouting = { ...nothing_asked, requests: [capitals] }
export const capitals_open: FleetScouting = { ...recon_opens, requests: [capitals] }
export const capitals_taken: FleetScouting = { ...recon_opens, requests: [{ ...capitals, scout: RURIK, taken: true, mine: true }] }
export const capitals_counted: FleetScouting = {
    ...nothing_asked,
    requests: [siseide, {
        ...capitals, scout: RURIK, taken: true,
        report: report(20, { pilots: 64, hostile: 58, note: 'Cyno alt logged in on the Fortizar.' }),
        capitals: { count: 14, system_name: 'Siseide', at: minutes_ago(4), active: 104, fleet_id: 3871, fleet_name: 'Hold the Fortizar', hulls: [{ group_id: 485, count: 9 }, { group_id: 547, count: 5 }, { group_id: 1538, count: 3 }, { group_id: 659, count: 1 }] },
        history: [...capitals.history, { at: minutes_ago(4), count: 14, fleet_id: null }],
    }],
}
export const no_channel: FleetScouting = { ...just_asked, silence: 'no_channel' }
