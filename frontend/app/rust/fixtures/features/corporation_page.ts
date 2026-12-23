// Fixtures for a corporation's page (/alliance/corporations/<corp>/). The corporations and
// the public figures are real; the application, its dates and the monthly figures are invented.
import type { CorporationInfo, CorporationLeadershipMember, MyCorporationApplication } from '@dtypes/api.minmatar.org'
import { EVE } from '../../stories/_controls'

const zones = (...brackets: string[]) => ({ brackets, source: 'activity' as const, secondary: [], weekend: [] })
const person = (character_id: number, character_name: string, role: string, brackets: string[], extra = {}) =>
    ({ character_id, character_name, role, timezone: zones(...brackets), on_leave: false, ...extra }) as unknown as CorporationLeadershipMember

export const LEADERSHIP: CorporationLeadershipMember[] = [
    person(634915984, 'BearThatCares', 'ceo', ['USTZ', 'EUTZ']),
    person(2116401455, 'Mortarian Decala', 'director', ['USTZ']),
    person(2119930131, 'Casper Sullivan', 'director', ['USTZ', 'EUTZ+']),
    // Also a recruiter: shows once, as a director.
    person(2119930131, 'Casper Sullivan', 'recruiter', ['USTZ', 'EUTZ+']),
    person(2112625428, 'Tay Alfrir', 'recruiter', ['EUTZ']),
    person(2114794365, 'Marty Ackerman', 'recruiter', ['USTZ', 'EUTZ']),
    person(2113024536, 'Flooded', 'recruiter', ['EUTZ'], { on_leave: true }),
    person(2115754172, 'Victor Savior', 'steward', ['USTZ', 'EUTZ']),
]

const row = (character_id: number, character_name: string, value: number) => ({ character_id, character_name, value })
const slices = (counts: Record<string, number>) => Object.entries(counts).map(([key, count]) => ({ key, count }))

const CORPORATION = {
    corporation_id: EVE.corporation_id,
    corporation_name: EVE.corporation_name,
    alliance_id: EVE.alliance_id,
    alliance_name: EVE.alliance_name,
    type: 'alliance',
    active: true,
    introduction: 'Casual PvP with the same people every week.',
    human_count: 161,
    requirements: ['- Lack of space elitism', '- Sense of humor', '- At least one rat meme'],
    application_process: { acceptance_days: 1.2 },
    leadership: LEADERSHIP,
    public_summary: {
        window_days: 90,
        community: { humans: 161, slices: [] },
        fleet_participation: { fleet_instances: 123, humans: 100, slices: [] },
        fleet_ships: { pilots: 100, slices: slices({ dps: 98, support: 65, capital: 53, logistics: 52 }) },
        kills: { killmails: 7345, slices: slices({ small_gang: 47, fleet: 35, solo: 18 }) },
    },
    about: {
        founded: '2022-11-14T00:00:00Z',
        tenure: { average_days: 584, mains: 150, bands: [] },
        hulls: [
            { type_id: 644, name: 'Typhoon', pilots: 83 },
            { type_id: 17732, name: 'Tempest Fleet Issue', pilots: 62 },
            { type_id: 17726, name: 'Apocalypse Navy Issue', pilots: 46 },
            { type_id: 11987, name: 'Guardian', pilots: 44 },
            { type_id: 642, name: 'Apocalypse', pilots: 41 },
            { type_id: 72811, name: 'Thrasher Fleet Issue', pilots: 1 },
            { type_id: 587, name: 'Rifter', pilots: 1 },
        ],
        typical_month: {
            fleets: 5,
            kills: 40,
            months: [
                { month: '2026-09-01', fleets: 4, kills: 36 },
                { month: '2026-10-01', fleets: 6, kills: 48 },
                { month: '2026-11-01', fleets: 5, kills: 36 },
            ],
        },
        leaderboards: {
            fleets: [row(2119930131, 'Casper Sullivan', 622), row(634915984, 'BearThatCares', 509)],
            kills: [row(2112625428, 'Tay Alfrir', 10389), row(2119930131, 'Casper Sullivan', 9247)],
            fleets_led: [row(634915984, 'BearThatCares', 508), row(2119930131, 'Casper Sullivan', 142)],
        },
    },
}

export const corporation_page = (overrides: object = {}) => ({ ...CORPORATION, ...overrides }) as unknown as CorporationInfo

const SOLTECH = { corporation_id: 98586180, corporation_name: 'Soltech Armada' }

/** The pilot's application, in one of its states, as if today were December 22, 2026. */
export const applied = (state: MyCorporationApplication['state'], overrides: Partial<MyCorporationApplication> = {}): MyCorporationApplication => {
    const elsewhere = state === 'open_elsewhere'
    return {
        state,
        application_id: state === 'none' ? null : 4412,
        corporation_id: elsewhere ? SOLTECH.corporation_id : EVE.corporation_id,
        corporation_name: elsewhere ? SOLTECH.corporation_name : EVE.corporation_name,
        sent_at: elsewhere ? '2026-12-21T15:04:00Z' : '2026-12-22T15:04:00Z',
        reminded_at: null,
        discord_thread_url: 'https://discord.com/channels/1/2',
        can_move: elsewhere,
        suggestions: state === 'rejected'
            ? [
                { ...SOLTECH, tagline: 'Lowsec PvP', timezones: ['EU', 'US'] },
                { corporation_id: 98685730, corporation_name: 'Minmatar Fleet Academy', tagline: '', timezones: [] },
            ]
            : [],
        ...overrides,
    }
}
