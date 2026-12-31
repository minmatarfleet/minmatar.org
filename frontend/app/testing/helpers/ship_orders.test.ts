import { afterAll, beforeAll, describe, expect, test, vi } from 'vitest'

import { i18n } from '@helpers/i18n'
import { order_steps, order_title, read_ship_picks, supply_problem, supply_steps } from '@helpers/ship_orders'
import { buying, ordered, ready, to_contract, TODAY, wrong_price } from '../../rust/fixtures/features/ship-orders'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const { t } = i18n(new URL('https://my.minmatar.org/market/ship-orders/'))

test('picks are read from pairs, and anything else is dropped', () => {
    expect(read_ship_picks(['11:5', '12:0', '13', 'x:2', '14:-1', '15:2'])).toEqual({ 11: 5, 15: 2 })
})

test('an order says where it goes, then that it is ready', () => {
    expect(order_title(ordered, t)).toBe('12 ships to Amamake')
    expect(order_title(ready, t)).toBe('12 ships ready in Amamake')
    expect(order_title({ ...ready, ship_count: 1 }, t)).toBe('1 ship ready in Amamake')
})

describe('the steps of an order', () => {
    const steps = (order: typeof ordered, today = TODAY) => order_steps(order, t, 'en', today).map(({ note, state }) => [state, note])

    test('each step has its day', () => {
        expect(steps(ordered)).toEqual([['now', 'Today'], ['todo', 'Sat 26 Dec'], ['todo', 'Sun 27 Dec'], ['todo', 'Wed 30 Dec']])
        expect(steps(buying)[0]).toEqual(['done', 'Wed 23 Dec'])
        expect(steps(buying)[1]).toEqual(['now', 'Today'])
    })

    test('a late order says so and shows no day that went by', () => {
        expect(steps(buying, '2026-12-31').slice(2)).toEqual([['todo', ''], ['todo', 'Late']])
    })
})

test('a supplier has one step at a time', () => {
    expect(supply_steps('buying')).toEqual(['now', 'todo', 'todo'])
    expect(supply_steps('bought')).toEqual(['done', 'now', 'todo'])
    expect(supply_steps('sent')).toEqual(['done', 'done', 'now'])
    // The contract is up and waits for the buyer.
    expect(supply_steps('ready')).toEqual(['done', 'done', 'now'])
})

test('a wrong contract says what to change', () => {
    expect(supply_problem(to_contract, t)).toBe('')
    expect(supply_problem(wrong_price, t)).toBe('Your contract asks 3,000,000,000 ISK. The price is 2,723,000,000 ISK.')
    expect(supply_problem({ ...wrong_price, problem: 'place' }, t)).toContain('Amamake - Freeport')
})
