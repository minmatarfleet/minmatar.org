/** Mock data for a finished fleet and its after action report. Invented pilots, real shapes. */
import type { FleetAar, FleetFightRound, FleetFights, FleetKills, FleetParticipants } from '@helpers/api.minmatar.org/fleets'

const time = (clock: string) => `2026-12-22T${clock}:00Z`

const round = (start: string, end: string, minutes: number, system: string, destroyed: [number, number], lost: [number, number], kind = 'round') => ({
    kind, minutes, start: time(start), end: time(end),
    systems: [{ id: 30002537, name: system }],
    hostiles: [{ id: 99003581, name: 'Hostile Alliance', kind: 'alliance', pilots: 40 }],
    ships_destroyed: destroyed[0], isk_destroyed: destroyed[1],
    ships_lost: lost[0], isk_lost: lost[1],
    mails: destroyed[0] + lost[0],
    links: {}, killmails: [], biggest: [], hulls_killed: [], hulls_lost: [], split_gaps: [], merge_edit_ids: [], split_edit_ids: [],
}) as unknown as FleetFightRound

export const rounds: FleetFightRound[] = [
    round('19:22', '19:51', 29, 'Siseide', [38, 14.9e9], [12, 5.1e9]),
    round('20:10', '20:31', 21, 'Amamake', [19, 7.6e9], [8, 3.9e9]),
    round('20:48', '20:49', 1, 'Amamake', [4, 1.6e9], [0, 0]),
]

export const fights = {
    fleet_id: 501, status: 'ready', live: false, can_edit: true, rounds, events: [], edits: [],
    chart: {
        start: time('19:00'), end: time('21:10'), bin_minutes: 5,
        bins: [[0, 0], [0, 0], [0, 0], [0, 0], [9, 2], [12, 4], [10, 3], [5, 2], [2, 1], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0], [6, 3], [7, 2], [4, 2], [2, 1], [0, 0], [0, 0], [0, 0], [4, 0], [0, 0], [0, 0], [0, 0], [0, 0]],
        systems: [],
    },
} as unknown as FleetFights

export const outcome = { isk_destroyed: 24.1e9, isk_lost: 9.8e9, ships_destroyed: 61, ships_lost: 20, pods_destroyed: 12, pods_lost: 4 }

const kill = (killmail_id: number, victim_ship_type_id: number, victim_ship_name: string, isk_value: number, outcome = 'kill') =>
    ({ killmail_id, victim_ship_type_id, victim_ship_name, isk_value, outcome, is_capsule: false })

export const fleet_kills = {
    ...outcome,
    killmails: [
        kill(1, 24694, 'Maelstrom', 1.2e9),
        kill(2, 626, 'Vexor', 180e6),
        kill(3, 32311, 'Typhoon Fleet Issue', 940e6),
        kill(4, 37481, 'Pontifex', 610e6),
        kill(5, 587, 'Rifter', 2e6),
        kill(6, 11987, 'Guardian', 2e9, 'loss'),
    ],
} as unknown as FleetKills

export const battle_report = {
    slug: 'Ab3dE6gH', title: 'Battle in Siseide and Amamake', systems: ['Siseide', 'Amamake'],
    groups: [{ id: 99003581, name: 'Hostile Alliance', kind: 'alliance' }],
} as unknown as NonNullable<FleetAar['battle_report']>

/** What the FC sees first: the times, places and numbers are in. */
export const draft: FleetAar = {
    fleet_id: 501,
    title: '2026-12-22 Defend the Amamake ihub',
    prologue: '',
    moments: [
        { at: '', time: '19:00', label: 'Amo, 214 pilots formed', text: '', auto: true },
        { at: time('19:22'), time: '19:22', label: 'Siseide, 38 killed, 12 lost', text: '', auto: true },
        { at: time('20:10'), time: '20:10', label: 'Amamake, 19 killed, 8 lost', text: '', auto: true },
    ],
    went_well: [], next_time: [], closing: '', images: [], mentions: [],
    battle_report: null,
    pilots: [{ character_id: 2001, character_name: 'Ilka Danesh' }, { character_id: 2002, character_name: 'Rurik Holt' }],
    totals: { isk_destroyed: 24.1e9, isk_lost: 9.8e9, ships_destroyed: 61, ships_lost: 20 },
    posted_at: null, updated_at: null, discord: '', site_only: '', saved_in: '', can_edit: true, can_add_screenshots: true,
}

export const posted: FleetAar = {
    ...draft,
    prologue: 'The ihub was coming out at 21:00, so we formed early and brought the **big ones**.',
    moments: [
        draft.moments[0],
        { ...draft.moments[1], text: 'Caught their first wave on the gate. @Ilka Danesh had the bubble up first.' },
        { ...draft.moments[2], text: 'They came back with Guardians of their own and we bled for it.' },
    ],
    went_well: ['@Rurik Holt kept logi alive in every fight.'],
    next_time: ['Two more Devoters.', "Broadcast only when you're being shot."],
    closing: 'Good fights to everyone who came, on both sides.',
    battle_report,
    mentions: ['Ilka Danesh', 'Rurik Holt'],
    posted_at: time('21:40'), updated_at: time('21:40'), can_edit: false,
}

const pilot = (id: number, name: string, ship: [number, string], kills: number, losses: number) => ({
    character_id: id, character_name: name, registered: true, joined: time('19:00'), kills, losses,
    characters: [{
        character_id: id, character_name: name, joined: time('19:00'), left: time('21:10'), kills, losses,
        lost_at: losses ? [time('20:15')] : [],
        ship_type_id: ship[0], ship_name: ship[1],
        ships: [{ ship_type_id: ship[0], ship_name: ship[1], start: time('19:00'), end: time('21:10') }],
    }],
})

export const participants = {
    pilots: 3, people: 3, characters: 3, hidden_pilots: 0, on_killmail: 3, peak: 3, peak_at: time('19:30'),
    in_fleet: [{ at: time('19:00'), count: 3 }, { at: time('21:10'), count: 0 }],
    phases: [{
        start: time('19:00'), end: time('21:10'),
        hulls: [
            { ship_type_id: 11987, ship_name: 'Guardian', count: 1, pilots: [{ character_id: 2002 }] },
            { ship_type_id: 17726, ship_name: 'Apocalypse Navy Issue', count: 1, pilots: [{ character_id: 2003 }] },
            { ship_type_id: 12017, ship_name: 'Devoter', count: 1, pilots: [{ character_id: 2001 }] },
        ],
    }],
    roles_flown: [
        { role: 'logi', label: 'Logi', count: 1, hulls: [], pilots: [{ character_id: 2002, character_name: 'Rurik Holt', ship_name: 'Guardian' }] },
        { role: 'bubbles', label: 'Bubbles', count: 1, hulls: [], pilots: [{ character_id: 2001, character_name: 'Ilka Danesh', ship_name: 'Devoter' }] },
    ],
    logi_fc: [],
    roster: [
        pilot(2001, 'Ilka Danesh', [12017, 'Devoter'], 31, 0),
        pilot(2002, 'Rurik Holt', [11987, 'Guardian'], 0, 0),
        pilot(2003, 'Halla Brenn', [17726, 'Apocalypse Navy Issue'], 44, 1),
    ],
    signed_up: null, no_shows: null,
} as unknown as FleetParticipants
