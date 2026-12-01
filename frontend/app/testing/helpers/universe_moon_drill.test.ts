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
            },
            metenox_kills: [{ killed_at: '2026-02-01T12:00:00Z' }],
        })).toBe('current')
    })

    it('returns destroyed when a kill is newer than the drill report', () => {
        expect(moon_drill_state({
            drill: {
                reported_at: '2026-02-01T12:00:00Z',
            },
            metenox_kills: [{ killed_at: '2026-03-01T12:00:00Z' }],
        })).toBe('destroyed')
    })

    it('returns current when a kill is older than last_confirmed_at', () => {
        expect(moon_drill_state({
            has_drill: true,
            drill: {
                reported_at: '2026-02-01T12:00:00Z',
                last_confirmed_at: '2026-03-15T12:00:00Z',
            },
            metenox_kills: [{ killed_at: '2026-03-01T12:00:00Z' }],
        })).toBe('current')
    })

    it('returns destroyed when a kill is newer than last_confirmed_at', () => {
        expect(moon_drill_state({
            has_drill: true,
            drill: {
                reported_at: '2026-02-01T12:00:00Z',
                last_confirmed_at: '2026-03-01T12:00:00Z',
            },
            metenox_kills: [{ killed_at: '2026-03-15T12:00:00Z' }],
        })).toBe('destroyed')
    })

    it('uses has_current_drill from the API when present', () => {
        expect(moon_drill_state({ has_drill: true, has_current_drill: false, drill: {} })).toBe('destroyed')
    })
})
