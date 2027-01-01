import { describe, expect, test } from 'vitest'
import { bar_times, fleet_log_path, log_bars, log_chips, log_view, named, open_log } from '@helpers/fleet_combat_log'
import { brawler_log, logistics_log, quiet_log, shared_logs } from '../../rust/fixtures/features/combat_logs'

// The Combat log tab on a fleet (#4246, docs/fleets/share-the-fight.md).

const tick = (name: string, over = {}) => ({ ...brawler_log.times[0], name, damage_to: 0, damage_from: 0, reps_to: 0, ...over })

describe('whose log opens', () => {
    test('the one a link names, else your newest, else the first', () => {
        expect(open_log(shared_logs, 5501, 4)?.id).toBe(5501)
        expect(open_log(shared_logs, NaN, 4)?.id).toBe(5503)
        expect(open_log(shared_logs, 999, 77)?.id).toBe(5501)
        expect(open_log([], 5501, 4)).toBeNull()
    })

    test('a second log of one pilot is numbered, and a face only stands by its own name', () => {
        const [main, alt, again] = log_chips([
            { ...shared_logs[0], character_name: shared_logs[0].logger.character_name },
            ...shared_logs.slice(1),
        ])
        expect(main.character_id).toBe(shared_logs[0].logger.character_id)
        expect([alt.name, alt.character_id, again.name]).toEqual(['Tor Aldrik', 0, 'Tor Aldrik 2'])
    })

    test('its address names the log and the tab', () => {
        expect(fleet_log_path(3794, 12)).toBe('/fleets/history/3794/?log=12#combat-log')
    })
})

test.each([
    ['Rhea Castell[TICK](Maller)', 'Rhea Castell', 'Maller'],
    ['Rhea Castell (Omen Navy Issue)', 'Rhea Castell', 'Omen Navy Issue'],
    ['Scythe [NANO] [ABC]  [Big Duck] -', 'Big Duck', 'Scythe'],
    ['Big Duck - Tankface', 'Big Duck - Tankface', ''],
    ['[P-1]Bad Guy', '[P-1]Bad Guy', ''],
    ['Guristas Anarchist', 'Guristas Anarchist', ''],
])('%s is read as a pilot and a ship', (entity, name, ship) => {
    expect(named(entity)).toEqual({ name, ship })
})

describe('the numbers', () => {
    test('damage: who was hit, the hardest hits, weapons by what they did', () => {
        const view = log_view(brawler_log)
        expect([view.repairs, view.done, view.taken, view.done_to, view.taken_from]).toEqual([false, 43160, 9205, 2, 3])
        expect(view.hardest).toEqual({ damage: 689, name: 'Rhea Castell', ship: 'Maller' })
        expect(view.pilots.map(({ name }) => name)).toEqual(['Rhea Castell', 'Oren Ferrow', 'Yven Thane'])
        expect(view.weapons.map(({ name, done }) => [name, done])).toEqual([
            ['425mm AutoCannon II', true], ['Hammerhead II', true], ['Heavy Pulse Laser II', false],
        ])
    })

    test('a logistics pilot sees repairs in place of damage done', () => {
        const view = log_view(logistics_log)
        expect([view.repairs, view.done, view.done_to, view.hardest]).toEqual([true, 29728, 2, null])
        expect(view.pilots.map(({ name, ship, times }) => [name, ship, times.done])).toEqual([['Bren Hakkar', 'Hurricane', 1], ['Ida Renko', 'Rupture', 29]])
        expect(view.bars.some(({ done }) => done > 0)).toBe(true)
    })

    test('a log without a shot has nothing to draw', () => {
        expect(log_view(quiet_log)).toMatchObject({ done: 0, taken: 0, bars: [], peak: 0, hardest: null, hardest_taken: null })
    })
})

describe('the fight over time', () => {
    test('quiet moments keep their place', () => {
        const bars = log_bars([tick('2026.12.01 23:59:50', { damage_to: 5 }), tick('2026.12.02 00:00:20', { damage_from: 7 })], false)
        expect(bars.map(({ done, taken }) => [done, taken])).toEqual([[5, 0], [0, 0], [0, 0], [0, 7]])
        expect(bars[0].clock).toBe('23:59')
    })

    test('a long session fits, and loses no damage', () => {
        const hours = Array.from({ length: 300 }, (_, index) => tick(`2026.12.01 ${String(Math.floor(index / 60) + 12).padStart(2, '0')}:${String(index % 60).padStart(2, '0')}:00`, { damage_to: 10 }))
        const bars = log_bars(hours, false)
        expect(bars.length).toBeLessThanOrEqual(90)
        expect(bars.reduce((sum, { done }) => sum + done, 0)).toBe(3000)
    })

    test('a line with no time is left out', () => {
        expect(log_bars([tick('nonsense', { damage_to: 5 })], false)).toEqual([])
    })

    test('five times under it, none of them twice', () => {
        expect(bar_times(log_view(brawler_log).bars)).toHaveLength(5)
        expect(bar_times([{ clock: '19:24', done: 1, taken: 0 }, { clock: '19:24', done: 1, taken: 0 }, { clock: '19:25', done: 1, taken: 0 }])).toEqual(['19:24', '19:25'])
        expect(bar_times([])).toEqual([])
    })
})
