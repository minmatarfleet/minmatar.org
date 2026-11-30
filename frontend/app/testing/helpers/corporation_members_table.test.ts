import { describe, expect, it } from 'vitest'
import type { CorporationMemberDetails } from '@dtypes/api.minmatar.org'
import {
    build_member_roster,
    corporation_member_attention,
    corporation_member_in_view,
    corporation_member_lowest_standing,
    corporation_members_csv,
    parse_member_params,
    corporation_member_characters,
    corporation_member_primary,
    filter_corporation_member_rows,
    group_corporation_members,
    paginate_corporation_member_rows,
    sort_corporation_member_rows,
    member_columns,
} from '@helpers/corporations/detail'

function member(overrides: Partial<CorporationMemberDetails> & Pick<CorporationMemberDetails, 'character_id' | 'character_name'>): CorporationMemberDetails {
    return {
        user_name: null,
        primary_character_id: null,
        primary_character_name: null,
        registered: false,
        exempt: false,
        esi_suspended: false,
        needs_readd: false,
        token_count: 0,
        token_level: '',
        minmatar_standing: null,
        fleets_90d: 0,
        kills_90d: 0,
        voice_hours_90d: 0,
        timezone: { brackets: [], secondary: [], weekend: [], source: null },
        community_status: null,
        corp_joined_at: null,
        last_fleet_at: null,
        person_fleets_90d: null,
        weekly_fleets: [],
        top_hull_id: null,
        top_hull_name: null,
        // Mining and buyback (#3266): null for viewers without the figures.
        last_mined_at: null,
        mined_m3_90d: null,
        weekly_mined_m3: null,
        mining_days_90d: null,
        mining_fleets_90d: null,
        last_mining_fleet_at: null,
        mining_scope: false,
        buyback_contracts_90d: null,
        buyback_isk_90d: null,
        buyback_m3_90d: null,
        weekly_buyback_isk: null,
        last_buyback_at: null,
        last_active_at: null,
        tribe_groups: [],
        status_history: [],
        trial_ready: false,
        trial_reason: null,
        has_alliance_history: false,
        characters_hidden: false,
        hidden_character_count: 0,
        last_mined_at: null,
        mined_m3_90d: 0,
        weekly_mined_m3: [],
        mining_days_90d: 0,
        mining_fleets_90d: 0,
        last_mining_fleet_at: null,
        mining_scope: false,
        buyback_contracts_90d: 0,
        buyback_isk_90d: 0,
        buyback_m3_90d: 0,
        weekly_buyback_isk: [],
        last_buyback_at: null,
        last_active_at: null,
        ...overrides,
    }
}

describe('corporation member table', () => {
    it('groups alts under the primary character', () => {
        const rows = group_corporation_members([
            member({
                character_id: 2,
                character_name: 'Alt Ace',
                user_name: 'dan',
                primary_character_id: 1,
                primary_character_name: 'Director Dan',
                fleets_90d: 4,
                registered: true,
                timezone: { brackets: ['EUTZ'], source: 'activity', secondary: [], weekend: [] },
            }),
            member({
                character_id: 1,
                character_name: 'Director Dan',
                user_name: 'dan',
                primary_character_id: 1,
                primary_character_name: 'Director Dan',
                fleets_90d: 1,
                token_count: 1,
                timezone: { brackets: ['EUTZ'], source: 'activity', secondary: [], weekend: [] },
            }),
            member({
                character_id: 9,
                character_name: 'Solo Pilot',
                fleets_90d: 2,
            }),
        ])

        expect(rows).toHaveLength(2)
        const grouped = rows.find((row) => row.character_name === 'Director Dan')
        expect(grouped?.alts.map((alt) => alt.character_name)).toEqual(['Alt Ace'])
        expect(grouped?.fleets_90d).toBe(5)
        expect(grouped?.token_count).toBe(1)
        expect(grouped?.registered).toBe(true)
        expect(grouped?.primary).toBeNull()
        expect(corporation_member_primary(grouped!).character_name).toBe('Director Dan')
        expect(corporation_member_characters(grouped!).map((alt) => alt.character_name)).toEqual(['Alt Ace'])
        expect(rows.some((row) => row.character_name === 'Solo Pilot')).toBe(true)
    })

    it('shows the main when only an alt is in the corporation', () => {
        const [row] = group_corporation_members([
            member({
                character_id: 2,
                character_name: 'Alt Ace',
                primary_character_id: 1,
                primary_character_name: 'Director Dan',
                timezone: { brackets: ['EUTZ'], source: 'activity', secondary: [], weekend: [] },
            }),
            member({
                character_id: 3,
                character_name: 'Alt Bee',
                primary_character_id: 1,
                primary_character_name: 'Director Dan',
            }),
        ])

        expect(corporation_member_primary(row).character_name).toBe('Director Dan')
        expect(corporation_member_characters(row).map((alt) => alt.character_name)).toEqual(['Alt Ace', 'Alt Bee'])
        expect(filter_corporation_member_rows([row], {
            registered_only: false,
            query: 'bee',
        })).toHaveLength(1)
        expect(filter_corporation_member_rows([row], {
            registered_only: false,
            query: 'director',
        })).toHaveLength(1)
    })

    it('sorts timezone by bracket order and paginates', () => {
        const grouped = group_corporation_members([
            member({
                character_id: 1,
                character_name: 'Ann',
                timezone: { brackets: ['EUTZ'], source: 'activity', secondary: [], weekend: [] },
            }),
            member({
                character_id: 2,
                character_name: 'Zed',
                timezone: { brackets: ['USTZ+'], source: 'declared', secondary: [], weekend: [] },
            }),
            member({
                character_id: 3,
                character_name: 'Mia',
                timezone: { brackets: [], source: null, secondary: [], weekend: [] },
            }),
        ])
        const sorted = sort_corporation_member_rows(grouped, 'timezone')
        expect(sorted.map((row) => row.character_name)).toEqual(['Zed', 'Ann', 'Mia'])

        const page = paginate_corporation_member_rows(sorted, 2, 2)
        expect(page.page).toBe(2)
        expect(page.total_pages).toBe(2)
        expect(page.rows.map((row) => row.character_name)).toEqual(['Mia'])
    })

    it('filters by name, alt, and registration', () => {
        const grouped = group_corporation_members([
            member({
                character_id: 1,
                character_name: 'Director Dan',
                user_name: 'dan',
                primary_character_id: 1,
                primary_character_name: 'Director Dan',
                registered: false,
            }),
            member({
                character_id: 2,
                character_name: 'Alt Ace',
                user_name: 'dan',
                primary_character_id: 1,
                primary_character_name: 'Director Dan',
                registered: true,
            }),
        ])
        expect(filter_corporation_member_rows(grouped, {
            registered_only: true,
            query: '',
        })).toHaveLength(1)
        expect(filter_corporation_member_rows(grouped, {
            registered_only: false,
            query: 'ace',
        }).map((row) => row.character_name)).toEqual(['Director Dan'])
    })

    it('filters by timezone and community status, searching alts too', () => {
        const rows = group_corporation_members([
            member({ character_id: 1, character_name: 'Director Dan', user_name: 'dan', primary_character_id: 1, primary_character_name: 'Director Dan', timezone: { brackets: ['EUTZ'], source: 'activity', secondary: [], weekend: [] }, community_status: 'active' }),
            member({ character_id: 2, character_name: 'Alt Ace', user_name: 'dan', primary_character_id: 1, primary_character_name: 'Director Dan' }),
            member({ character_id: 3, character_name: 'Trial Tom', user_name: 'tom', primary_character_id: 3, primary_character_name: 'Trial Tom', timezone: { brackets: ['USTZ+'], source: 'declared', secondary: [], weekend: [] }, community_status: 'trial' }),
            member({ character_id: 4, character_name: 'Quiet Quinn', user_name: 'quinn', primary_character_id: 4, primary_character_name: 'Quiet Quinn' }),
        ])
        const names = (filters: Parameters<typeof filter_corporation_member_rows>[1]) =>
            filter_corporation_member_rows(rows, filters).map((row) => corporation_member_primary(row).character_name).sort()

        expect(names({ query: 'ace' })).toEqual(['Director Dan'])
        expect(names({ query: '', timezone: 'EUTZ' })).toEqual(['Director Dan'])
        // A base filter takes in the late bracket too.
        expect(names({ query: '', timezone: 'USTZ' })).toEqual(['Trial Tom'])
        expect(names({ query: '', timezone: 'none' })).toEqual(['Quiet Quinn'])
        expect(names({ query: '', status: 'trial' })).toEqual(['Trial Tom'])
        expect(names({ query: '', status: 'none' })).toEqual(['Quiet Quinn'])
        expect(names({ query: 'ace', status: 'trial' })).toEqual([])
    })

    it('keeps the person timezone from whichever character carries it', () => {
        const [row] = group_corporation_members([
            member({ character_id: 5, character_name: 'Main', user_name: 'd', primary_character_id: 5, timezone: { brackets: [], source: null, secondary: [], weekend: [] } }),
            member({ character_id: 6, character_name: 'Alt', user_name: 'd', primary_character_id: 5, timezone: { brackets: ['AUTZ'], source: 'declared', secondary: [], weekend: [] } }),
        ])
        expect(row.timezone).toEqual({ brackets: ['AUTZ'], source: 'declared', secondary: [], weekend: [] })
    })

    it('parses only known timezone filters from the URL', () => {
        expect(parse_member_params(new URLSearchParams('tz=EUTZ')).timezone).toBe('EUTZ')
        expect(parse_member_params(new URLSearchParams('tz=EU')).timezone).toBeNull()
    })
})

describe('rows with hidden characters', () => {
    it('stay linked and keep only a count of characters', () => {
        const rows = group_corporation_members([
            member({ character_id: 1, character_name: 'Visible Main', primary_character_id: 1, primary_character_name: 'Visible Main', characters_hidden: true, hidden_character_count: 2 }),
            member({ character_id: 9, character_name: 'Unlinked Pilot' }),
        ])
        const linked = filter_corporation_member_rows(rows, { query: '', account: 'linked' })
        expect(linked.map((row) => row.character_name)).toEqual(['Visible Main'])
        expect(linked[0].hidden_character_count).toBe(2)
        expect(corporation_member_characters(linked[0])).toEqual([])
        expect(filter_corporation_member_rows(rows, { query: '', account: 'unlinked' }).map((row) => row.character_name)).toEqual(['Unlinked Pilot'])
    })
})

describe('roster views, attention and export', () => {
    const now = new Date('2026-09-21T00:00:00Z')
    const linked = (overrides: Partial<CorporationMemberDetails> & Pick<CorporationMemberDetails, 'character_id' | 'character_name'>) =>
        member({ user_name: overrides.character_name.toLowerCase(), registered: true, token_level: 'Basic', ...overrides })

    it('picks one attention flag per person, most urgent first', () => {
        const rows = group_corporation_members([
            linked({ character_id: 1, character_name: 'Suspended', esi_suspended: true, trial_ready: true }),
            member({ character_id: 2, character_name: 'Stranger' }),
            linked({ character_id: 3, character_name: 'Main', primary_character_id: 3, primary_character_name: 'Main' }),
            member({ character_id: 4, character_name: 'Loose Alt', user_name: 'main', primary_character_id: 3, primary_character_name: 'Main', registered: false }),
            linked({ character_id: 5, character_name: 'Ready', trial_ready: true, trial_reason: '4 fleets' }),
        ])
        const by_name = Object.fromEntries(rows.map((row) => [row.character_name, corporation_member_attention(row)]))
        expect(by_name).toEqual({
            Suspended: 'esi_suspended',
            Stranger: 'no_account',
            Main: 'token_missing',
            Ready: 'trial_ready',
        })
    })

    it('filters by view against people, not characters', () => {
        const rows = group_corporation_members([
            linked({ character_id: 1, character_name: 'Flyer', fleets_90d: 5, corp_joined_at: '2024-01-01T00:00:00Z' }),
            linked({ character_id: 2, character_name: 'Quiet', fleets_90d: 0, corp_joined_at: '2023-01-01T00:00:00Z' }),
            linked({ character_id: 3, character_name: 'Rookie', fleets_90d: 1, corp_joined_at: '2026-08-01T00:00:00Z' }),
            member({ character_id: 4, character_name: 'Stranger' }),
        ])
        const names = (view: Parameters<typeof corporation_member_in_view>[1]) =>
            rows.filter((row) => corporation_member_in_view(row, view, now)).map((row) => row.character_name).sort()
        expect(names('all')).toEqual(['Flyer', 'Quiet', 'Rookie'])
        expect(names('flying')).toEqual(['Flyer'])
        expect(names('quiet')).toEqual(['Quiet'])
        expect(names('new')).toEqual(['Rookie'])
        expect(names('unlinked')).toEqual(['Stranger'])
    })

    it('counts a fleet once per person and merges alt dates', () => {
        const [row] = group_corporation_members([
            linked({ character_id: 1, character_name: 'Main', primary_character_id: 1, primary_character_name: 'Main', fleets_90d: 3, person_fleets_90d: 4, weekly_fleets: [0, 1, 3], corp_joined_at: '2024-05-01T00:00:00Z', last_fleet_at: '2026-09-01T00:00:00Z' }),
            linked({ character_id: 2, character_name: 'Alt', user_name: 'main', primary_character_id: 1, primary_character_name: 'Main', fleets_90d: 3, person_fleets_90d: 4, weekly_fleets: [0, 1, 3], corp_joined_at: '2023-05-01T00:00:00Z', last_fleet_at: '2026-09-10T00:00:00Z' }),
        ])
        expect(row.fleets_90d).toBe(4)
        expect(row.weekly_fleets).toEqual([0, 1, 3])
        expect(row.corp_joined_at).toBe('2023-05-01T00:00:00Z')
        expect(row.last_fleet_at).toBe('2026-09-10T00:00:00Z')
    })

    it('parses params, sorts, keeps picked rows and writes CSV', () => {
        const params = parse_member_params(new URLSearchParams('view=bogus&sort=joined&ids=2,x,3'))
        expect(params.view).toBe('all')
        expect(params.sort).toBe('joined')
        expect(params.ids).toEqual([2, 3])
        const rows = group_corporation_members([
            linked({ character_id: 1, character_name: 'Old', corp_joined_at: '2022-01-01T00:00:00Z' }),
            linked({ character_id: 2, character_name: 'New, "Bob"', corp_joined_at: '2026-01-01T00:00:00Z' }),
            linked({ character_id: 3, character_name: 'Mid', corp_joined_at: '2024-01-01T00:00:00Z' }),
        ])
        const roster = build_member_roster(rows, params)
        expect(roster.map((row) => row.character_id)).toEqual([3, 2])
        const csv = corporation_members_csv(roster).split('\n')
        expect(csv[0]).toMatch(/^Pilot,Alts,Status/)
        expect(csv[2]).toMatch(/^"New, ""Bob""",/)
    })

    describe('sorting', () => {
        const person = (overrides: Partial<CorporationMemberDetails> & Pick<CorporationMemberDetails, 'character_id' | 'character_name'>) =>
            member({ user_name: `user-${overrides.character_id}`, primary_character_id: overrides.character_id, ...overrides })
        const rows = group_corporation_members([
            person({ character_id: 1, character_name: 'Ann', fleets_90d: 5, voice_hours_90d: 2, community_status: 'active', corp_joined_at: '2022-01-01T00:00:00Z', last_fleet_at: '2026-10-01T00:00:00Z' }),
            person({ character_id: 2, character_name: 'bob', fleets_90d: 1, voice_hours_90d: 9, community_status: 'trial', corp_joined_at: '2026-09-01T00:00:00Z' }),
            person({ character_id: 3, character_name: 'Cy', fleets_90d: 3, voice_hours_90d: 0, community_status: 'on_leave', last_fleet_at: '2026-10-20T00:00:00Z' }),
        ])
        const names = (metric: Parameters<typeof sort_corporation_member_rows>[1], direction?: 'asc' | 'desc') =>
            sort_corporation_member_rows(rows, metric, direction).map((row) => row.character_name)

        it('sorts every column in its default direction', () => {
            expect(names('fleets')).toEqual(['Ann', 'Cy', 'bob'])
            expect(names('voice')).toEqual(['bob', 'Ann', 'Cy'])
            expect(names('name')).toEqual(['Ann', 'bob', 'Cy'])
            expect(names('status')).toEqual(['bob', 'Ann', 'Cy'])
            expect(names('joined')).toEqual(['Ann', 'bob', 'Cy'])
            expect(names('last')).toEqual(['Cy', 'Ann', 'bob'])
        })

        it('reverses, keeping rows without a value at the bottom', () => {
            expect(names('fleets', 'asc')).toEqual(['bob', 'Cy', 'Ann'])
            expect(names('name', 'desc')).toEqual(['Cy', 'bob', 'Ann'])
            expect(names('joined', 'asc')).toEqual(['bob', 'Ann', 'Cy'])
            expect(names('last', 'asc')).toEqual(['Ann', 'Cy', 'bob'])
        })

        it('reads the direction from the URL, defaulting per column', () => {
            expect(parse_member_params(new URLSearchParams('sort=name')).direction).toBe('asc')
            expect(parse_member_params(new URLSearchParams('sort=kills')).direction).toBe('desc')
            expect(parse_member_params(new URLSearchParams('sort=voice&dir=asc'))).toMatchObject({ sort: 'voice', direction: 'asc' })
            expect(parse_member_params(new URLSearchParams('sort=status&dir=sideways')).direction).toBe('asc')
        })
    })
})

describe('Minmatar standing (#3191)', () => {
    it('flags a person when any character is below 0', () => {
        const [row] = group_corporation_members([
            member({ character_id: 1, character_name: 'Main', user_name: 'p', primary_character_id: 1, minmatar_standing: 2 }),
            member({ character_id: 2, character_name: 'Alt', user_name: 'p', primary_character_id: 1, minmatar_standing: -0.5 }),
            member({ character_id: 3, character_name: 'New', user_name: 'p', primary_character_id: 1 }),
        ])
        expect(row.minmatar_standing).toBe(2)
        expect(corporation_member_lowest_standing(row)).toBe(-0.5)
        expect(corporation_member_in_view(row, 'standing')).toBe(true)
    })

    it('does not flag 0 or unread standings', () => {
        const [zero, unread] = group_corporation_members([
            member({ character_id: 4, character_name: 'Zero', user_name: 'z', minmatar_standing: 0 }),
            member({ character_id: 5, character_name: 'Unread', user_name: 'u' }),
        ])
        expect(corporation_member_in_view(zero, 'standing')).toBe(false)
        expect(corporation_member_lowest_standing(unread)).toBeNull()
        expect(corporation_member_in_view(unread, 'standing')).toBe(false)
    })
})

describe('Minmatar standing with the main outside the corporation', () => {
    it('keeps each character with its own standing', () => {
        const [row] = group_corporation_members([
            member({ character_id: 7, character_name: 'In Corp', user_name: 'q', primary_character_id: 99, primary_character_name: 'Main Elsewhere', minmatar_standing: -2 }),
        ])
        expect(row.primary?.character_name).toBe('Main Elsewhere')
        const in_corp = corporation_member_characters(row).find((character) => character.character_id === 7)
        expect(in_corp?.minmatar_standing).toBe(-2)

describe('mining and buyback on the Members tab (#3266)', () => {
    const miner = (id: number, name: string, extra: Partial<CorporationMemberDetails>) =>
        member({ character_id: id, character_name: name, user_name: name.toLowerCase(), ...extra })

    it('keeps the PvP columns as they were, and swaps in mining columns for mining corporations', () => {
        expect(member_columns('pvp')).toEqual(['joined', 'fleets', 'last', 'kills', 'voice', 'timezone'])
        expect(member_columns('mining')).toContain('mined')
        expect(member_columns('mining')).not.toContain('kills')
        expect(member_columns('both')).toContain('kills')
        expect(member_columns('both')).toContain('buyback')
        expect(member_columns('both')).toContain('last_active')
        expect(member_columns('both')).not.toContain('last')
    })

    it('sorts by buyback ISK, most first', () => {
        const rows = group_corporation_members([
            miner(1, 'Small', { buyback_isk_90d: 20_000_000 }),
            miner(2, 'Big', { buyback_isk_90d: 50_000_000 }),
        ])
        expect(sort_corporation_member_rows(rows, 'buyback').map((row) => row.character_name)).toEqual(['Big', 'Small'])
    })

    it('puts pilots who never mined last when sorting by last mined', () => {
        const rows = group_corporation_members([
            miner(1, 'Never', { last_mined_at: null }),
            miner(2, 'Recent', { last_mined_at: '2026-09-20' }),
            miner(3, 'Older', { last_mined_at: '2026-08-01' }),
        ])
        const names = (dir: 'asc' | 'desc') => sort_corporation_member_rows(rows, 'last_mined', dir).map((row) => row.character_name)
        expect(names('desc')).toEqual(['Recent', 'Older', 'Never'])
        expect(names('asc')).toEqual(['Older', 'Recent', 'Never'])
    })

    it('opens a mining corporation sorted by mined, and filters pilots without mining access', () => {
        expect(parse_member_params(new URLSearchParams(), 'mining').sort).toBe('mined')
        expect(parse_member_params(new URLSearchParams()).sort).toBe('fleets')
        const [scoped, blind] = group_corporation_members([
            miner(1, 'Scoped', { mining_scope: true }),
            miner(2, 'Blind', { mining_scope: false }),
        ])
        expect(corporation_member_in_view(scoped, 'no_mining')).toBe(false)
        expect(corporation_member_in_view(blind, 'no_mining')).toBe(true)
    })

    it('folds the person values of alts', () => {
        const [row] = group_corporation_members([
            miner(1, 'Main', { primary_character_id: 1, mined_m3_90d: 175, mining_scope: false, last_mined_at: '2026-09-18' }),
            miner(2, 'Alt', { primary_character_id: 1, user_name: 'main', mined_m3_90d: 175, mining_scope: true, last_mined_at: '2026-09-11' }),
        ])
        expect(row.mined_m3_90d).toBe(175)
        expect(row.mining_scope).toBe(true)
        expect(row.last_mined_at).toBe('2026-09-18')
    })
})

