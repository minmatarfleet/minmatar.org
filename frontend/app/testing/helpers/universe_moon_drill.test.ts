import { describe, expect, it } from 'vitest'

import { moon_drill_state } from '@helpers/universe_moon_drill'

describe('moon_drill_state', () => {
    it('returns none when there is no reported drill', () => {
        expect(moon_drill_state({ drill: null, metenox_kills: [] })).toBe('none')
    })

    it('returns current when the drill is newer than the latest kill', () => {
        expect(moon_drill_state({
            drill: {
                reported_at: '2026-03-01T12:00:00Z',
                corporation_name: 'A',
            },
            metenox_kills: [{ killed_at: '2026-02-01T12:00:00Z' }],
        })).toBe('current')
    })

    it('returns destroyed when a kill is newer than the drill report', () => {
        expect(moon_drill_state({
            drill: {
                reported_at: '2026-02-01T12:00:00Z',
                corporation_name: 'A',
            },
            metenox_kills: [{ killed_at: '2026-03-01T12:00:00Z' }],
        })).toBe('destroyed')
    })
})