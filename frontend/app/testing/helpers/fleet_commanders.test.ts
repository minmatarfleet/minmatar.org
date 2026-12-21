import { describe, expect, it } from 'vitest'
import type { FleetCommander } from '@dtypes/api.minmatar.org'
import {
    commander_filters,
    commander_tiers,
    commander_timezone_filters,
    is_commanders_view,
    is_fleet_commanders_group,
} from '@helpers/fleet_commanders'

function fc(user_id: number, overrides: Partial<FleetCommander> = {}): FleetCommander {
    return {
        user_id,
        primary_character_id: 1000 + user_id,
        primary_character_name: `FC ${user_id}`,
        corporation_id: null,
        corporation_name: null,
        rank_name: null,
        rank_order: null,
        fleets_total: 0,
        fleets_this_month: 0,
        last_led: null,
        timezone: { brackets: [], secondary: [], source: 'calculated', weekend: [] },
        ...overrides,
    }
}

const tz = (...brackets: string[]) => ({ brackets, secondary: [], source: 'calculated' as const, weekend: [] })

describe('is_fleet_commanders_group', () => {
    it('is only the Fleet Commanders group', () => {
        expect(is_fleet_commanders_group('pulse.fleet-commanders')).toBe(true)
        expect(is_fleet_commanders_group('combat.carriers')).toBe(false)
        expect(is_fleet_commanders_group('')).toBe(false)
        expect(is_fleet_commanders_group(null)).toBe(false)
        expect(is_fleet_commanders_group(undefined)).toBe(false)
    })
})

describe('is_commanders_view', () => {
    it('reads view=commanders from the partial query', () => {
        expect(is_commanders_view(new URLSearchParams('tribe_id=7&group_id=18&view=commanders'))).toBe(true)
        expect(is_commanders_view(new URLSearchParams('tribe_id=7&group_id=18'))).toBe(false)
        expect(is_commanders_view(new URLSearchParams('view=members'))).toBe(false)
    })
})

describe('commander_tiers', () => {
    it('orders tiers by rank with the unranked tier last, most fleets first inside each', () => {
        const tiers = commander_tiers([
            fc(1, { fleets_total: 3 }),
            fc(2, { rank_name: 'Skirmish FC', rank_order: 2, fleets_total: 10 }),
            fc(3, { rank_name: 'Strategic FC', rank_order: 1, fleets_total: 5 }),
            fc(4, { rank_name: 'Strategic FC', rank_order: 1, fleets_total: 50 }),
            fc(5, { fleets_total: 9 }),
        ], 'FC')
        expect(tiers.map((t) => t.title)).toEqual(['Strategic FC', 'Skirmish FC', 'FC'])
        expect(tiers[0].commanders.map((c) => c.user_id)).toEqual([4, 3])
        expect(tiers[2].commanders.map((c) => c.user_id)).toEqual([5, 1])
    })

    it('breaks a tie in fleets led by who led most recently', () => {
        const tiers = commander_tiers([
            fc(1, { fleets_total: 4, last_led: '2026-12-01T20:00:00Z' }),
            fc(2, { fleets_total: 4, last_led: '2026-12-19T20:00:00Z' }),
            fc(3, { fleets_total: 4 }),
        ], 'FC')
        expect(tiers[0].commanders.map((c) => c.user_id)).toEqual([2, 1, 3])
    })

    it('puts a rank without an order after the ordered ranks but above the unranked tier', () => {
        const tiers = commander_tiers([
            fc(1),
            fc(2, { rank_name: 'Mystery', rank_order: null }),
            fc(3, { rank_name: 'Skirmish FC', rank_order: 2 }),
        ], 'FC')
        expect(tiers.map((t) => t.title)).toEqual(['Skirmish FC', 'Mystery', 'FC'])
    })

    it('counts each tier per timezone filter', () => {
        const [tier] = commander_tiers([
            fc(1, { timezone: tz('USTZ', 'EUTZ+') }),
            fc(2, { timezone: tz('EUTZ') }),
            fc(3),
        ], 'FC')
        expect(tier.counts).toEqual({ all: 3, USTZ: 1, EUTZ: 2, none: 1 })
    })

    it('is empty for no commanders', () => {
        expect(commander_tiers([], 'FC')).toEqual([])
    })
})

describe('commander_filters', () => {
    it('folds a + bracket into its timezone and lists each once', () => {
        expect(commander_filters(fc(1, { timezone: tz('EUTZ', 'EUTZ+', 'AUTZ') }))).toEqual(['EUTZ', 'AUTZ'])
    })

    it('is No TZ yet without brackets', () => {
        expect(commander_filters(fc(1))).toEqual(['none'])
        expect(commander_filters(fc(1, { timezone: undefined }))).toEqual(['none'])
    })
})

describe('commander_timezone_filters', () => {
    it('lists All, then each timezone someone plays in, with counts', () => {
        const filters = commander_timezone_filters([
            fc(1, { timezone: tz('USTZ') }),
            fc(2, { timezone: tz('EUTZ', 'EUTZ+') }),
            fc(3, { timezone: tz('USTZ+', 'EUTZ') }),
        ])
        expect(filters).toEqual([
            { id: 'all', count: 3 },
            { id: 'USTZ', count: 2 },
            { id: 'EUTZ', count: 2 },
        ])
    })

    it('adds No TZ yet for commanders without a timezone', () => {
        const ids = commander_timezone_filters([fc(1, { timezone: tz('AUTZ') }), fc(2)]).map((f) => f.id)
        expect(ids).toEqual(['all', 'AUTZ', 'none'])
    })

    it('shows no chips when every filter would show everyone', () => {
        expect(commander_timezone_filters([fc(1, { timezone: tz('EUTZ') }), fc(2, { timezone: tz('EUTZ+') })])).toEqual([])
        expect(commander_timezone_filters([])).toEqual([])
    })
})
