import { describe, expect, it } from 'vitest'

import * as fixtures from '../../rust/fixtures/features/jump_planner'
import { format_minutes, format_red, jump_map, jump_query, parse_fatigue, parse_jump_choice, plan_label, swap_stop } from '@helpers/jump_planner'

const parse = (query: string) => parse_jump_choice(new URLSearchParams(query))

describe('parse_fatigue', () => {
    it.each([
        ['40', 40], ['40 min', 40], ['0:40', 40], ['1:20', 80], ['1 h 20', 80], ['2h', 120], ['5 h', 300],
        ['None', 0], ['0', 0], ['9:00', 300],
        ['', null], ['soon', null], ['-5', null], ['1:2:3', null],
    ])('reads %s', (text, minutes) => {
        expect(parse_fatigue(text)).toBe(minutes)
    })

    it('reads back what the page writes', () => {
        for (const minutes of [1, 59, 60, 76, 300]) expect(parse_fatigue(format_minutes(minutes))).toBe(minutes)
    })
})

describe('parse_jump_choice', () => {
    it('drops what it cannot use', () => {
        expect(parse('ship=x&to=-4&at=25:00&plan=fly&stops=1,,x,3&open=-2')).toEqual({
            ship: 0, pilot: 0, from: 0, to: 0, at: '', fatigue: null, stops: [1, 3], plan: '', open: -1,
        })
    })

    it.each([['19:20', '19:20'], ['1920', '19:20'], ['7:05', '07:05'], ['705', '07:05'], ['19.20', '19:20'], ['24:00', ''], ['12:60', ''], ['noon', '']])('reads %s as a time', (typed, time) => {
        expect(parse(`at=${typed}`).at).toBe(time)
    })

    it('asks EVE again when the pilot left its number alone', () => {
        expect(parse('fatigue=1+h+10&fatigue_eve=1+h+10').fatigue).toBeNull()
        expect(parse('fatigue=20&fatigue_eve=1+h+10').fatigue).toBe(20)
    })

    it('comes back from its own query', () => {
        const choice = { ...fixtures.choice, stops: [2, 3], plan: 'rest_all', open: 1 }
        expect(parse(jump_query(choice))).toEqual(choice)
    })
})

describe('the route on the page', () => {
    it('swaps one stop and leaves the destination out', () => {
        expect(swap_stop(fixtures.route.stops, 0, 5)).toEqual([5, 3])
    })

    it('writes times', () => {
        expect(format_red(408)).toBe('6:48')
        expect([15, 60, 76, 125].map(format_minutes)).toEqual(['15 min', '1 h', '1 h 16', '2 h 05'])
    })

    it('names a rest at every stop by how many there are', () => {
        const t = (key: string) => key
        const plan = fixtures.route.plans[1]
        expect(plan_label(plan, 3, t as never)).toBe('jump_planner.plan.rest_both')
        expect(plan_label(plan, 5, t as never)).toBe('jump_planner.plan.rest_all')
    })

    it('keeps every stop inside the map', () => {
        const map = jump_map(fixtures.route)
        expect(map?.nodes.map(node => node.name)).toEqual(['Halvar', 'Oskeld', 'Brennir', 'Tovrin'])
        expect(map?.legs).toHaveLength(3)
        for (const node of map?.nodes ?? []) {
            expect(node.x).toBeGreaterThan(0)
            expect(node.x).toBeLessThan(100)
        }
    })

    it('has no map without a system', () => {
        expect(jump_map({ ...fixtures.route, origin: null, destination: null, stops: [] })).toBeNull()
    })
})
