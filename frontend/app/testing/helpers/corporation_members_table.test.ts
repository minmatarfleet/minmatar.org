import { describe, expect, it } from 'vitest'
import type { CorporationMemberDetails } from '@dtypes/api.minmatar.org'
import { member_labels } from '@helpers/corporations/member_labels'
import { useTranslations } from '@i18n/utils'
import {
    build_member_roster,
    corporation_member_attention,
    corporation_member_in_attention_group,
    corporation_member_in_view,
    member_attention_groups,
    member_sorts,
    tenure_parts,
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
    member_view_focus,
    corporation_members_partial_url,
    parse_member_focus,
    MEMBER_FOCUSES,
    FLYING_MIN_MINING_FLEETS,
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
        dual_citizen: null,
        status_history: [],
        trial_ready: false,
        can_promote: false,
        trial_reason: null,
        has_alliance_history: false,
        characters_hidden: false,
        hidden_character_count: 0,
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
        expect(names('attention')).toEqual(['Stranger'])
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
        expect(corporation_member_in_attention_group(row, 'standing')).toBe(true)
    })

    it('does not flag 0 or unread standings', () => {
        const [zero, unread] = group_corporation_members([
            member({ character_id: 4, character_name: 'Zero', user_name: 'z', minmatar_standing: 0 }),
            member({ character_id: 5, character_name: 'Unread', user_name: 'u' }),
        ])
        expect(corporation_member_in_attention_group(zero, 'standing')).toBe(false)
        expect(corporation_member_lowest_standing(unread)).toBeNull()
        expect(corporation_member_in_attention_group(unread, 'standing')).toBe(false)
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
    })
})

describe('mining and buyback on the Members tab (#3266)', () => {
    const miner = (id: number, name: string, extra: Partial<CorporationMemberDetails>) =>
        member({ character_id: id, character_name: name, user_name: name.toLowerCase(), ...extra })

    it('shows a third column that follows the sort (#4066)', () => {
        expect(member_columns('pvp', 'fleets')).toEqual({ main: 'fleets', third: 'kills', last: 'last', lead: 'fleets' })
        expect(member_columns('pvp', 'voice')).toEqual({ main: 'fleets', third: 'voice', last: 'last', lead: 'voice' })
        expect(member_columns('mining', 'mined')).toEqual({ main: 'mined', third: 'buyback', last: 'last_mined', lead: 'mined' })
        // Both is the combat list, with mined as a sort.
        expect(member_columns('both', 'mined')).toEqual({ main: 'fleets', third: 'mined', last: 'last', lead: 'mined' })
        // Sorted by a column that is always there, the third is its usual self.
        for (const sort of ['name', 'last'] as const)
            expect(member_columns('pvp', sort)).toMatchObject({ third: 'kills', lead: 'fleets' })
    })

    it('offers mining sorts only where the tab measures mining', () => {
        expect(member_sorts('pvp')).not.toContain('mined')
        expect(member_sorts('mining')).not.toContain('kills')
        expect(member_sorts('both')).toEqual(expect.arrayContaining(['kills', 'mined', 'buyback', 'last_active']))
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
        expect(corporation_member_in_attention_group(scoped, 'no_mining')).toBe(false)
        expect(corporation_member_in_attention_group(blind, 'no_mining')).toBe(true)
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


describe('mining figures that are null (#3266 review)', () => {
    const pilot = (id: number, name: string, extra: Partial<CorporationMemberDetails> = {}) =>
        member({ character_id: id, character_name: name, user_name: name.toLowerCase(), ...extra })

    it('gives viewers without economics access the PvP view', () => {
        expect(member_view_focus('mining', false)).toBe('pvp')
        expect(member_view_focus('both', false)).toBe('pvp')
        expect(member_view_focus('mining', true)).toBe('mining')
        expect(member_columns(member_view_focus('mining', false), 'fleets').main).toBe('fleets')
    })

    it('keeps null as null instead of 0 when no character has the figure', () => {
        const [row] = group_corporation_members([
            pilot(1, 'Main', { primary_character_id: 1 }),
            pilot(2, 'Alt', { primary_character_id: 1, user_name: 'main' }),
        ])
        expect(row.mined_m3_90d).toBeNull()
        expect(row.buyback_isk_90d).toBeNull()
        expect(row.mining_days_90d).toBeNull()
        expect(row.mining_fleets_90d).toBeNull()
    })

    it('uses the figure of the character that has it', () => {
        const [row] = group_corporation_members([
            pilot(1, 'Main', { primary_character_id: 1 }),
            pilot(2, 'Alt', { primary_character_id: 1, user_name: 'main', mined_m3_90d: 0, buyback_isk_90d: 5 }),
        ])
        expect(row.mined_m3_90d).toBe(0)
        expect(row.buyback_isk_90d).toBe(5)
    })

    it('sorts pilots without a figure last', () => {
        const rows = group_corporation_members([
            pilot(1, 'Unknown'),
            pilot(2, 'Some', { mined_m3_90d: 10 }),
            pilot(3, 'More', { mined_m3_90d: 50 }),
        ])
        expect(sort_corporation_member_rows(rows, 'mined', 'desc').map((row) => row.character_name)).toEqual(['More', 'Some', 'Unknown'])
        expect(sort_corporation_member_rows(rows, 'mined', 'asc').map((row) => row.character_name)).toEqual(['Some', 'More', 'Unknown'])
    })
})

describe('Flying and Quiet follow the Members view (#3266 review)', () => {
    const pilot = (id: number, name: string, extra: Partial<CorporationMemberDetails> = {}) =>
        member({ character_id: id, character_name: name, user_name: name.toLowerCase(), ...extra })
    const [miner, pvper, idle, unknown] = group_corporation_members([
        pilot(1, 'Miner', { mining_days_90d: 12, mining_fleets_90d: 0, fleets_90d: 0 }),
        pilot(2, 'Pvper', { mining_days_90d: 0, mining_fleets_90d: 0, fleets_90d: 9 }),
        pilot(3, 'Idle', { mining_days_90d: 0, mining_fleets_90d: 0, fleets_90d: 0 }),
        pilot(4, 'Unknown', { fleets_90d: 0 }),
    ])
    const names = (view: 'flying' | 'quiet', focus: 'pvp' | 'mining' | 'both') =>
        [miner, pvper, idle, unknown].filter((row) => corporation_member_in_view(row, view, new Date(), focus)).map((row) => row.character_name)

    it('PvP counts fleets, as before', () => {
        expect(names('flying', 'pvp')).toEqual(['Pvper'])
        expect(names('quiet', 'pvp')).toEqual(['Miner', 'Idle', 'Unknown'])
    })

    it('Mining counts mining days and mining fleets; unknown figures are neither', () => {
        expect(names('flying', 'mining')).toEqual(['Miner'])
        expect(names('quiet', 'mining')).toEqual(['Pvper', 'Idle'])
    })

    it('Both: flying by either, quiet only when idle at both', () => {
        expect(names('flying', 'both')).toEqual(['Miner', 'Pvper'])
        expect(names('quiet', 'both')).toEqual(['Idle'])
    })

    it('the roster filter passes the focus through', () => {
        const params = parse_member_params(new URLSearchParams('view=quiet'), 'mining')
        expect(build_member_roster([miner, pvper, idle], params).map((row) => row.character_name)).toEqual(['Idle', 'Pvper'])
    })
})

describe('members CSV follows the Members view (#3266 review)', () => {
    const [row] = group_corporation_members([
        member({ character_id: 1, character_name: 'Miner', user_name: 'miner', mined_m3_90d: 1234.4, mining_days_90d: 3, mining_fleets_90d: 1, last_mined_at: '2026-11-30T10:00:00Z', buyback_isk_90d: 5000000, buyback_contracts_90d: 2, mining_scope: true }),
    ])

    it('PvP keeps the old columns', () => {
        const [header] = corporation_members_csv([row]).split('\n')
        expect(header).not.toContain('Mined')
    })

    it('Mining adds the mining and buyback columns', () => {
        const [header, line] = corporation_members_csv([row], 'mining').split('\n')
        expect(header).toContain('Mined m3 (90d),Mining days (90d),Mining fleets (90d),Last mined,Buyback ISK (90d)')
        expect(line).toContain('1234,3,1,2026-11-30,5000000,2')
    })

    it('null figures are empty cells, not 0', () => {
        const [blank] = group_corporation_members([member({ character_id: 2, character_name: 'Hidden', user_name: 'h' })])
        const line = corporation_members_csv([blank], 'both').split('\n')[1]
        expect(line.endsWith(',,,,,,,yes')).toBe(true)
    })
})

describe('Members view parsing and sorting (#3284 review)', () => {
    it('parses a focus from a query or form value, PvP for anything else', () => {
        expect(MEMBER_FOCUSES).toEqual(['pvp', 'mining', 'both'])
        expect(parse_member_focus('mining')).toBe('mining')
        expect(parse_member_focus('both')).toBe('both')
        expect(parse_member_focus('industry')).toBe('pvp')
        expect(parse_member_focus(null)).toBe('pvp')
    })

    it('sorts by mining fleets, most first, unknown last', () => {
        const rows = group_corporation_members([
            member({ character_id: 1, character_name: 'Few', user_name: 'few', mining_fleets_90d: 1 }),
            member({ character_id: 2, character_name: 'Unknown', user_name: 'unknown' }),
            member({ character_id: 3, character_name: 'Many', user_name: 'many', mining_fleets_90d: 6 }),
        ])
        expect(sort_corporation_member_rows(rows, 'mining_fleets').map((row) => row.character_name)).toEqual(['Many', 'Few', 'Unknown'])
        expect(parse_member_params(new URLSearchParams('sort=mining_fleets'), 'mining').sort).toBe('mining_fleets')
    })

    it('mining fleets count toward Flying on their own threshold', () => {
        const [fleets_only] = group_corporation_members([
            member({ character_id: 1, character_name: 'Fleets', user_name: 'fleets', mining_days_90d: 0, mining_fleets_90d: FLYING_MIN_MINING_FLEETS }),
        ])
        expect(corporation_member_in_view(fleets_only, 'flying', new Date(), 'mining')).toBe(true)
    })
})

describe('members partial url', () => {
    it('leaves focus out for PvP', () => {
        const path = (value: string) => value
        expect(corporation_members_partial_url(path, 7, 'pvp')).toBe('/partials/corporation_members_table_component/?corporation_id=7')
        expect(corporation_members_partial_url(path, 7, 'mining')).toBe('/partials/corporation_members_table_component/?corporation_id=7&focus=mining')
    })
})

describe('Needs attention (#4066)', () => {
    const pilot = (id: number, name: string, extra: Partial<CorporationMemberDetails> = {}) =>
        member({ character_id: id, character_name: name, user_name: name.toLowerCase(), mining_scope: true, ...extra })
    const groups = (rows: CorporationMemberDetails[], focus: 'pvp' | 'mining' = 'pvp') =>
        Object.fromEntries(member_attention_groups(group_corporation_members(rows), focus).map(({ group, rows: found }) => [group, found.map((row) => row.character_name)]))

    it('lists a pilot under each problem, and leaves out problems nobody has', () => {
        expect(groups([
            pilot(1, 'Both', { trial_ready: true, minmatar_standing: -1 }),
            pilot(2, 'Worse', { minmatar_standing: -4 }),
            pilot(3, 'Fine'),
        ])).toEqual({ ready: ['Both'], standing: ['Worse', 'Both'] })
        expect(groups([pilot(3, 'Fine')])).toEqual({})
    })

    it('puts pilots who are away last under Log in with EVE again', () => {
        expect(groups([
            pilot(1, 'Away', { needs_readd: true, community_status: 'on_leave' }),
            pilot(2, 'Here', { needs_readd: true, community_status: 'active' }),
        ])).toEqual({ esi: ['Here', 'Away'] })
    })

    it('asks for mining access only where the tab measures mining', () => {
        const rows = [pilot(1, 'Blind', { mining_scope: false })]
        expect(groups(rows)).toEqual({})
        expect(groups(rows, 'mining')).toEqual({ no_mining: ['Blind'] })
        const [row] = group_corporation_members(rows)
        expect(corporation_member_in_view(row, 'attention', new Date(), 'pvp')).toBe(false)
        expect(corporation_member_in_view(row, 'attention', new Date(), 'mining')).toBe(true)
    })
})

describe('time in the corporation', () => {
    const at = (iso: string, now: string) => tenure_parts(iso, new Date(now))

    it('counts calendar years, months and days', () => {
        expect(at('2024-08-21T18:00:00Z', '2026-12-27T01:00:00Z')).toEqual({ years: 2, months: 4, days: 6 })
        expect(at('2026-12-27T01:00:00Z', '2026-12-27T23:00:00Z')).toEqual({ years: 0, months: 0, days: 0 })
    })

    it('ends a month on its last day when it is shorter', () => {
        expect(at('2026-01-31T00:00:00Z', '2026-02-28T00:00:00Z')).toEqual({ years: 0, months: 1, days: 0 })
        expect(at('2026-01-31T00:00:00Z', '2026-03-01T00:00:00Z')).toEqual({ years: 0, months: 1, days: 1 })
        expect(at('2026-01-31T00:00:00Z', '2026-03-30T00:00:00Z')).toEqual({ years: 0, months: 1, days: 30 })
    })

    it('is nothing without a date, and 0 for one still to come', () => {
        expect(tenure_parts(null)).toBeNull()
        expect(at('2027-01-01T00:00:00Z', '2026-12-27T00:00:00Z')).toEqual({ years: 0, months: 0, days: 0 })
    })
})

describe('dual citizens (#4232)', () => {
    const now = new Date('2027-01-01T12:00:00Z')
    const labels = member_labels(useTranslations('en'), now)
    const flagged = (linked: boolean, answered = false) => ({ linked, answered, flagged_at: '2026-12-30T10:00:00Z' })
    const pilot = (id: number, name: string, extra: Partial<CorporationMemberDetails> = {}) =>
        member({ character_id: id, character_name: name, user_name: name.toLowerCase(), registered: true, community_status: 'active', ...extra })
    const rows = group_corporation_members([
        pilot(1, 'Asked', { dual_citizen: flagged(false) }),
        pilot(2, 'Says No', { dual_citizen: flagged(false, true) }),
        pilot(3, 'Linked', { dual_citizen: flagged(true) }),
        pilot(4, 'Nobody', {}),
        pilot(5, 'Away', { dual_citizen: flagged(true), community_status: 'on_leave' }),
    ])
    const by_name = (name: string) => rows.find((row) => row.character_name === name)!

    it('says so under the name, in yellow until it is linked', () => {
        expect(labels.note(by_name('Asked'))).toEqual({ text: 'Dual citizen, not linked', tone: 'warn' })
        expect(labels.note(by_name('Linked'))).toEqual({ text: 'Dual citizen', tone: 'muted' })
        expect(labels.note(by_name('Nobody'))).toBeNull()
        // Leave matters more than a character that is already linked.
        expect(labels.note(by_name('Away'))?.text).toBe('On leave')
    })

    it('lists those still to link under Needs attention, with what they said', () => {
        const group = member_attention_groups(rows, 'pvp').find((one) => one.group === 'dual')
        expect(group?.rows.map((row) => row.character_name)).toEqual(['Asked', 'Says No'])
        expect(labels.attention_group('dual')).toBe('Dual citizens not linked')
        expect(labels.problem(by_name('Asked'), 'dual')).toBe('Flagged 2 days ago')
        expect(labels.problem(by_name('Says No'), 'dual')).toBe("Says they aren't one")
    })
})
