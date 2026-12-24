import type { PilotAchievements, PilotDeploymentDetail } from '@dtypes/api.minmatar.org'

/** A pilot with every kind of stamp. Names and numbers are invented. */
export const veteran: PilotAchievements = {
    character_id: 123456,
    character_name: 'Test Pilot',
    corporation: { corporation_id: 98000001, name: 'Cinder Vanguard' },
    since: '2024-03-10T18:00:00Z',
    is_fleet_commander: true,
    positions: [
        { kind: 'strategic_fc', name: '', tribe: '' },
        { kind: 'tribe_chief', name: 'Pulse', tribe: 'pulse' },
        { kind: 'group_chief', name: 'Newbeans', tribe: 'support' },
    ],
    deployments: [
        { code: 'providence-2nd-war', name: 'Second Providence War', days: 74, rank: 14, pilots: 210 },
        { code: 'siege-of-auga', name: 'Siege of Auga', days: 6, rank: 2, pilots: 200 },
        { code: 'etherium-reach', name: 'Etherium Reach', days: 61, rank: 27, pilots: 180 },
    ],
    awards: [
        { code: 'plexer', label: 'Plexer', deployment: 'aldodan-yc128', deployment_name: 'Aldodan' },
    ],
    roles: [
        { role: 'fleet-command', fleets: 52, paper: 'gold' },
        { role: 'damage', fleets: 240, paper: 'platinum' },
        { role: 'logi', fleets: 28, paper: 'silver' },
        { role: 'capacitor', fleets: 1, paper: 'first' },
    ],
    weekly_tops: [
        { code: 'solo', wins: 3 },
        { code: 'fleet', wins: 1 },
    ],
    current_deployment: { code: 'providence-2nd-war', name: 'Second Providence War' },
}

const nothing = { positions: [], deployments: [], awards: [], roles: [], weekly_tops: [], is_fleet_commander: false }

export const few_stamps: PilotAchievements = {
    ...veteran,
    ...nothing,
    deployments: [{ code: 'providence-2nd-war', name: 'Second Providence War', days: 3, rank: 88, pilots: 210 }],
    roles: [{ role: 'damage', fleets: 1, paper: 'first' }],
}

export const new_pilot: PilotAchievements = { ...veteran, ...nothing, since: null }

export const deployment_detail: PilotDeploymentDetail = {
    code: 'siege-of-auga',
    name: 'Siege of Auga',
    start: '2026-06-24T11:00:00Z',
    end: '2026-07-01T11:00:00Z',
    path: '/campaigns/auga/',
    days: 6,
    total_days: 7,
    fleets: 9,
    total_fleets: 21,
    kills: 41,
    rank: 2,
    top: ['Vessa Korder', 'Test Pilot', 'Teo Harrowind', 'Ash Corvalis', 'Member Pilot', 'Rook Tallow', 'Ines Varga'].map((character_name, index) => ({
        character_id: 123455 + index,
        character_name,
        rank: index + 1,
        days: 7 - index || 1,
    })),
}
