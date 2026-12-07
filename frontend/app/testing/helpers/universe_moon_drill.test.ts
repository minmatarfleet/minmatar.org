import { describe, expect, it } from 'vitest'

import { drill_move_needed, drill_move_warning, moon_drill_state, moon_row_can_clear_drill, moon_row_report_step, moon_row_skips_match } from '@helpers/universe_moon_drill'
import { ui } from '@i18n/ui'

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

describe('moon row report dialog', () => {
    it('opens Update drill on the match step', () => {
        expect(moon_row_report_step(true)).toBe('match')
        expect(moon_row_skips_match(true, true)).toBe(false)
    })

    it('opens Report drill on the owner step and skips match', () => {
        expect(moon_row_report_step(false)).toBe('owner')
        expect(moon_row_skips_match(true, false)).toBe(true)
    })

    it('does not skip match for the generic Report a structure flow', () => {
        expect(moon_row_skips_match(false, false)).toBe(false)
    })
})

describe('moon row clear drill', () => {
    it('lets a contents viewer remove a drill that is already there', () => {
        expect(moon_row_can_clear_drill(true, true)).toBe(true)
        expect(moon_row_report_step(true)).toBe('match')
        expect(moon_row_skips_match(true, true)).toBe(false)
    })

    it('hides removal for a member and still opens Update drill on match', () => {
        expect(moon_row_can_clear_drill(true, false)).toBe(false)
        expect(moon_row_report_step(true)).toBe('match')
        expect(moon_row_skips_match(true, true)).toBe(false)
    })

    it('does not offer removal when the moon has no drill', () => {
        expect(moon_row_can_clear_drill(false, true)).toBe(false)
        expect(moon_row_can_clear_drill(false, false)).toBe(false)
    })
})


describe('drill move warning', () => {
    it('is needed when the picked drill sits on another moon', () => {
        expect(drill_move_needed(10, 20, 'Amamake VII-3', 'Amamake VIII-2')).toBe(true)
        expect(drill_move_needed(null, 20, 'Amamake VII-3', 'Amamake VIII-2')).toBe(true)
    })

    it('is not needed when the pick is already on the named moon, or no moon is named', () => {
        expect(drill_move_needed(10, 10, 'Amamake VII-3', 'Amamake VII-3')).toBe(false)
        expect(drill_move_needed(10, null, 'Amamake VII-3', '')).toBe(false)
        expect(drill_move_needed(null, 20, '', 'Amamake VIII-2')).toBe(false)
        expect(drill_move_needed(null, null)).toBe(false)
    })

    it('builds the dialog warning from the report copy', () => {
        const text = drill_move_warning(
            ui.en['universe.report.move_drill'],
            'Amamake VII-3',
            'Amamake VIII-2',
        )
        expect(text).toBe('This drill is listed on Amamake VII-3. Reporting it here moves it to Amamake VIII-2.')
        expect(ui.en['universe.report.move_drill_confirm']).toContain('~TO')
        expect(ui.en['universe.report.move_drill_needed']).toEqual(expect.any(String))
    })
})
