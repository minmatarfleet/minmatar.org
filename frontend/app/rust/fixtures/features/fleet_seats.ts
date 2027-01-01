import type { FleetInvitePilot, FleetInvites, ShipTargetProgress, TargetLineOwner, TargetLineOwners } from '@helpers/api.minmatar.org/fleets'
import { days_ago, hours_ago, in_hours } from './fleets'

export const battleships: ShipTargetProgress = { id: 1, name: 'Battleship', target: 17, have: 5, short: 12, ship_type_ids: [644], group_ids: [] }
export const logistics: ShipTargetProgress = { id: 2, name: 'Logistics', target: 6, have: 6, short: 0, ship_type_ids: [11987], group_ids: [] }

const owner = (index: number, name: string, fields: Partial<TargetLineOwner> = {}): TargetLineOwner => ({
    user_id: 100 + index,
    character_id: 2112625428 + index,
    character_name: name,
    ship_type_id: 644,
    ship_name: 'Typhoon',
    location_name: 'Rens',
    at_formup: true,
    last_flown: days_ago(index * 3 + 1).toISOString(),
    fleets_flown: Math.max(0, 14 - index * 3),
    chance: Math.max(0.1, 0.9 - index * 0.2),
    in_ten: Math.max(1, 9 - index * 2),
    blocked: null,
    free_at: null,
    ...fields,
})

export const owners: TargetLineOwners = {
    formup: 'Rens VI - Moon 8 - Brutor Tribe Treasury',
    fleets: 18,
    chances: [
        { fleets_from: 10, fleets_to: null, in_ten: 9 },
        { fleets_from: 1, fleets_to: 9, in_ten: 5 },
        { fleets_from: 0, fleets_to: 0, in_ten: 1 },
    ],
    pilots: [
        owner(0, 'Ragnar Skoll'),
        owner(1, 'Hilda Brutor', { at_formup: false, location_name: 'Amamake' }),
        owner(2, 'Vuld Edeko', { last_flown: null }),
        owner(3, 'Tarkin Vale', { blocked: 'capped', free_at: in_hours(72).toISOString() }),
        owner(4, 'Isa Krull', { blocked: 'opted_out' }),
    ],
}

const invite = (index: number, name: string, fields: Partial<FleetInvitePilot> = {}): FleetInvitePilot => ({
    invite_id: index,
    user_id: 100 + index,
    character_id: 2112625428 + index,
    character_name: name,
    corporation_name: null,
    wave: 1,
    answer: 'pending',
    answered_at: null,
    sent_at: hours_ago(3).toISOString(),
    dm_delivered: true,
    first_viewed_at: null,
    source_kind: 'pilot',
    source_name: '',
    seat_id: 1,
    ship_type_ids: [],
    ships: [],
    ...fields,
})

export const open_invites: FleetInvites = {
    fleet_id: 4201,
    title: 'Saturday roam',
    fc_name: 'Ragnar Skoll',
    start_time: in_hours(72).toISOString(),
    formup: 'Rens',
    invite_only: false,
    invites: [
        invite(1, 'Hilda Brutor', { answer: 'in', answered_at: hours_ago(1).toISOString(), ships: ['Typhoon'], ship_type_ids: [644] }),
        invite(2, 'Vuld Edeko'),
        invite(3, 'Tarkin Vale', { dm_delivered: false, seat_id: 2 }),
        invite(4, 'Isa Krull', { answer: 'out', answered_at: hours_ago(2).toISOString() }),
    ],
    totals: { invited: 4, answered_in: 1, answered_out: 1, pending: 2, characters_in: 1 },
    waves: [],
    targets: [battleships, logistics],
    sending: false,
    can_see_owners: true,
    can_see_leak_trace: false,
    can_reping: false,
    can_choose_timezones: false,
    fleet_timezones: ['EUTZ'],
    timezones_nearest: false,
    onboarding_first_week: 3,
    onboarding_first_week_in_timezone: 2,
    onboarding_more_fleets: 8,
    onboarding_more_fleets_in_timezone: 5,
    reping_available_at: null,
    thread_url: null,
}
