import { describe, expect, test } from 'vitest'
import { countdown_units, days_from_today, timer_own_name, timer_place, timer_sections, type BoardTimer } from '@helpers/timer_board'

const NOW = Date.parse('2026-12-27T20:00:00Z')
const timer = (id: number, at: string, repair_ends = at, over: Partial<BoardTimer> = {}): BoardTimer => ({
    id, at, repair_ends, name: 'Rusty Anvil', structure_type: 'raitaru', type_name: 'Raitaru', system: 'Brannek', state: 'armor', repair_known: true, ...over,
})
const HOUR = 3_600_000

describe('timer_sections', () => {
    test('active first by repair, then EVE days; repaired timers are gone', () => {
        const sections = timer_sections([
            timer(1, '2026-12-28T00:00:00Z'),
            timer(2, '2026-12-27T19:50:00Z', '2026-12-27T20:50:00Z'),
            timer(3, '2026-12-27T19:55:00Z', '2026-12-27T20:10:00Z'),
            timer(4, '2026-12-27T19:00:00Z', '2026-12-27T20:00:00Z'),
            timer(5, '2026-12-27T23:59:59Z'),
            timer(6, '2026-12-27T21:00:00Z'),
        ], NOW)
        expect(sections.map(({ id, timers }) => [id, timers.map((row) => row.id)])).toEqual([
            ['active', [3, 2]],
            ['2026-12-27', [6, 5]],
            ['2026-12-28', [1]],
        ])
    })

    test('a repair time we only guess comes after the ones we know', () => {
        const [active] = timer_sections([
            timer(1, '2026-12-27T19:50:00Z', '2026-12-27T20:05:00Z', { repair_known: false }),
            timer(2, '2026-12-27T19:50:00Z', '2026-12-27T20:20:00Z'),
        ], NOW)
        expect(active.timers.map(({ id }) => id)).toEqual([2, 1])
    })

    test('days are counted in EVE time', () => {
        expect(days_from_today('2026-12-27', NOW)).toBe(0)
        expect(days_from_today('2026-12-28', Date.parse('2026-12-27T23:59:59Z'))).toBe(1)
        expect(days_from_today('2027-01-02', NOW)).toBe(6)
    })
})

describe('what a row says', () => {
    const skyhook = (name: string) => timer(1, '2026-12-27T21:00:00Z', undefined, { name, structure_type: 'orbital_skyhook', system: 'G-5EN2' })

    test('a Skyhook is its planet, and an older one its system', () => {
        expect(timer_place(skyhook('Orbital Skyhook (G-5EN2 VI)'))).toBe('G-5EN2 VI')
        expect(timer_place(skyhook('Orbital Skyhook'))).toBe('G-5EN2')
        expect(timer_place(skyhook('Orbital Skyhook (ours)'))).toBe('G-5EN2')
        expect(timer_own_name(skyhook('Orbital Skyhook (G-5EN2 VI)'))).toBe('')
    })

    test('a structure is its system, then its own name', () => {
        expect(timer_place(timer(1, '', '', { name: 'Home (Brannek II)' }))).toBe('Brannek')
        expect(timer_own_name(timer(1, '', '', { name: 'Brannek - Rusty Anvil' }))).toBe('Rusty Anvil')
        expect(timer_own_name(timer(1, ''))).toBe('Rusty Anvil')
    })
})

describe('countdown_units', () => {
    const text = (...args: Parameters<typeof countdown_units>) => countdown_units(...args).map(([number, unit]) => `${number}${unit}`).join(' ')

    test('minutes and seconds while active, a whole hour too', () => {
        expect(text(213_000, { active: true })).toBe('3m 33s')
        expect(text(HOUR, { active: true })).toBe('60m 0s')
        expect(text(-5, { active: true })).toBe('0m 0s')
    })

    test('hours and minutes up to 48 hours, then days and hours', () => {
        expect(text(39 * 60_000)).toBe('39m')
        expect(text(48 * HOUR - 1)).toBe('47h 59m')
        expect(text(48 * HOUR)).toBe('2d 0h')
        expect(text(97 * HOUR)).toBe('4d 1h')
    })

    test('the next timer has seconds until it is days away', () => {
        expect(text(HOUR + 61_000, { seconds: true })).toBe('1h 1m 1s')
        expect(text(49 * HOUR, { seconds: true })).toBe('2d 1h')
    })
})
