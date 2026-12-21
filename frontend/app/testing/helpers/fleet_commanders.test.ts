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

describe('is_fleet_commanders_group edge cases', () => {
    it('is case sensitive and exact', () => {
        expect(is_fleet_commanders_group('Pulse.Fleet-Commanders')).toBe(false)
        expect(is_fleet_commanders_group('pulse.fleet-commanders ')).toBe(false)
        expect(is_fleet_commanders_group('pulse.fleet-commanders.extra')).toBe(false)
        expect(is_fleet_commanders_group('fleet-commanders')).toBe(false)
    })
})

describe('is_commanders_view edge cases', () => {
    it('only matches the exact value', () => {
        expect(is_commanders_view(new URLSearchParams(''))).toBe(false)
        expect(is_commanders_view(new URLSearchParams('view='))).toBe(false)
        expect(is_commanders_view(new URLSearchParams('view=Commanders'))).toBe(false)
        expect(is_commanders_view(new URLSearchParams('view=commanders2'))).toBe(false)
        expect(is_commanders_view(new URLSearchParams('commanders=view'))).toBe(false)
    })

    it('uses the first view when repeated', () => {
        expect(is_commanders_view(new URLSearchParams('view=commanders&view=members'))).toBe(true)
        expect(is_commanders_view(new URLSearchParams('view=members&view=commanders'))).toBe(false)
    })
})

describe('commander_tiers edge cases', () => {
    it('a null fleets_total sorts as zero, after commanders who have led', () => {
        const [tier] = commander_tiers([
            fc(1, { fleets_total: null as unknown as number }),
            fc(2, { fleets_total: 1 }),
            fc(3, { fleets_total: 0 }),
        ], 'FC')
        expect(tier.commanders[0].user_id).toBe(2)
        expect(new Set(tier.commanders.slice(1).map((c) => c.user_id))).toEqual(new Set([1, 3]))
    })

    it('a null last_led loses the tie to a date', () => {
        const [tier] = commander_tiers([
            fc(1, { fleets_total: 2, last_led: null }),
            fc(2, { fleets_total: 2, last_led: '2020-01-01T00:00:00Z' }),
        ], 'FC')
        expect(tier.commanders.map((c) => c.user_id)).toEqual([2, 1])
    })

    it('does not let recency beat a higher fleet count', () => {
        const [tier] = commander_tiers([
            fc(1, { fleets_total: 2, last_led: '2026-12-19T00:00:00Z' }),
            fc(2, { fleets_total: 3, last_led: '2020-01-01T00:00:00Z' }),
        ], 'FC')
        expect(tier.commanders.map((c) => c.user_id)).toEqual([2, 1])
    })

    it('does not mutate the input', () => {
        const input = [fc(1, { fleets_total: 1 }), fc(2, { fleets_total: 9 })]
        commander_tiers(input, 'FC')
        expect(input.map((c) => c.user_id)).toEqual([1, 2])
    })

    it('a single commander gives one tier titled by their rank, or the unranked title', () => {
        const ranked = commander_tiers([fc(1, { rank_name: 'Strategic FC', rank_order: 1 })], 'FC')
        expect(ranked.map((t) => t.title)).toEqual(['Strategic FC'])
        const plain = commander_tiers([fc(1)], 'Fleet Commander')
        expect(plain.map((t) => t.title)).toEqual(['Fleet Commander'])
    })

    it('uses the unranked title it is given', () => {
        expect(commander_tiers([fc(1)], 'Pilots')[0].title).toBe('Pilots')
    })

    it('puts a rank order of zero first, not last', () => {
        const tiers = commander_tiers([
            fc(1, { rank_name: 'B', rank_order: 1 }),
            fc(2, { rank_name: 'A', rank_order: 0 }),
        ], 'FC')
        expect(tiers.map((t) => t.title)).toEqual(['A', 'B'])
    })

    it('keeps ranks with the same name and different orders from losing anyone', () => {
        const tiers = commander_tiers([
            fc(1, { rank_name: 'Skirmish FC', rank_order: 2 }),
            fc(2, { rank_name: 'Skirmish FC', rank_order: 5 }),
            fc(3, { rank_name: 'Strategic FC', rank_order: 1 }),
        ], 'FC')
        const total = tiers.reduce((sum, t) => sum + t.commanders.length, 0)
        expect(total).toBe(3)
        expect(tiers[0].title).toBe('Strategic FC')
    })

    it('puts several ranks without an order after ordered ones, above the unranked tier', () => {
        const tiers = commander_tiers([
            fc(1),
            fc(2, { rank_name: 'Zed', rank_order: null }),
            fc(3, { rank_name: 'Alpha', rank_order: null }),
            fc(4, { rank_name: 'Ordered', rank_order: 9 }),
        ], 'FC')
        expect(tiers.map((t) => t.title)[0]).toBe('Ordered')
        expect(tiers.map((t) => t.title).at(-1)).toBe('FC')
        expect(tiers.map((t) => t.title).sort()).toEqual(['Alpha', 'FC', 'Ordered', 'Zed'])
    })

    it('counts omit a zone nobody in the tier plays in', () => {
        const tiers = commander_tiers([
            fc(1, { rank_name: 'Strategic FC', rank_order: 1, timezone: tz('USTZ') }),
            fc(2, { rank_name: 'Skirmish FC', rank_order: 2, timezone: tz('AUTZ+') }),
        ], 'FC')
        expect(tiers[0].counts.EUTZ ?? 0).toBe(0)
        expect(tiers[0].counts.all).toBe(1)
        expect(tiers[0].counts.USTZ).toBe(1)
        expect(tiers[1].counts.AUTZ).toBe(1)
        expect(tiers[1].counts.USTZ ?? 0).toBe(0)
    })

    it('counts a commander in two zones once in each and once in all', () => {
        const [tier] = commander_tiers([fc(1, { timezone: tz('USTZ', 'EUTZ', 'AUTZ') })], 'FC')
        expect(tier.counts).toMatchObject({ all: 1, USTZ: 1, EUTZ: 1, AUTZ: 1 })
        expect(tier.counts.none ?? 0).toBe(0)
    })
})

describe('commander_filters edge cases', () => {
    it('matches AUTZ+ alone as AUTZ', () => {
        expect(commander_filters(fc(1, { timezone: tz('AUTZ+') }))).toEqual(['AUTZ'])
    })

    it('treats a null timezone as No TZ yet', () => {
        expect(commander_filters(fc(1, { timezone: null as unknown as undefined }))).toEqual(['none'])
    })

    it('is No TZ yet for brackets this site does not know', () => {
        expect(commander_filters(fc(1, { timezone: tz('MARS') }))).toEqual(['none'])
    })

    it('ignores brackets only in secondary (the filter looks at the main brackets)', () => {
        const commander = fc(1, { timezone: { brackets: [], secondary: ['EUTZ'], source: 'calculated', weekend: [] } })
        expect(commander_filters(commander)).toEqual(['none'])
    })

    it('lists zones in USTZ, EUTZ, AUTZ order whatever the bracket order', () => {
        expect(commander_filters(fc(1, { timezone: tz('AUTZ', 'EUTZ+', 'USTZ') }))).toEqual(['USTZ', 'EUTZ', 'AUTZ'])
    })
})

describe('commander_timezone_filters edge cases', () => {
    it('shows no chips for a single commander', () => {
        expect(commander_timezone_filters([fc(1, { timezone: tz('USTZ') })])).toEqual([])
        expect(commander_timezone_filters([fc(1)])).toEqual([])
    })

    it('shows no chips when everyone is in the same zone, in or out of the + bracket', () => {
        expect(commander_timezone_filters([fc(1, { timezone: tz('AUTZ+') }), fc(2, { timezone: tz('AUTZ') })])).toEqual([])
    })

    it('shows no chips when everyone has no timezone', () => {
        expect(commander_timezone_filters([fc(1), fc(2)])).toEqual([])
    })

    it('shows chips when one commander plays in more zones than the rest', () => {
        const filters = commander_timezone_filters([
            fc(1, { timezone: tz('USTZ', 'EUTZ') }),
            fc(2, { timezone: tz('USTZ') }),
        ])
        expect(filters).toEqual([
            { id: 'all', count: 2 },
            { id: 'USTZ', count: 2 },
            { id: 'EUTZ', count: 1 },
        ])
    })

    it('orders chips All, USTZ, EUTZ, AUTZ, No TZ yet', () => {
        const ids = commander_timezone_filters([
            fc(1),
            fc(2, { timezone: tz('AUTZ+') }),
            fc(3, { timezone: tz('EUTZ') }),
            fc(4, { timezone: tz('USTZ') }),
        ]).map((f) => f.id)
        expect(ids).toEqual(['all', 'USTZ', 'EUTZ', 'AUTZ', 'none'])
    })

    it('chip counts agree with the sum of the tier counts', () => {
        const commanders = [
            fc(1, { rank_name: 'Strategic FC', rank_order: 1, timezone: tz('USTZ') }),
            fc(2, { rank_name: 'Skirmish FC', rank_order: 2, timezone: tz('USTZ+', 'EUTZ') }),
            fc(3),
        ]
        const tiers = commander_tiers(commanders, 'FC')
        for (const filter of commander_timezone_filters(commanders))
            expect(filter.count).toBe(tiers.reduce((sum, t) => sum + (t.counts[filter.id] ?? 0), 0))
    })
})
