import { afterEach, describe, expect, it, vi } from 'vitest'

import * as fixtures from '../../rust/fixtures/features/jump_planner'
import { format_minutes, format_red, jump_map, jump_query, load_jump_page, parse_fatigue, parse_jump_choice, plan_label, swap_stop } from '@helpers/jump_planner'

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

describe('load_jump_page', () => {
    const asked: URL[] = []
    const load = (query: string, ships = fixtures.ships) => {
        asked.length = 0
        vi.stubGlobal('fetch', vi.fn(async (input: string | URL | Request) => {
            const url = new URL(input instanceof Request ? input.url : String(input), 'http://api.test')
            asked.push(url)
            const body = url.pathname.endsWith('/ships') ? ships : fixtures.route
            return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
        }))
        return load_jump_page('token', new URLSearchParams(query))
    }
    const route_query = () => Object.fromEntries(asked[1].searchParams)
    afterEach(() => vi.unstubAllGlobals())

    it('starts with the first capital, where it is', async () => {
        const { choice, route } = await load('')
        expect(choice).toMatchObject({ ship: 19722, pilot: 634915984, from: 1 })
        expect(route?.stops).toHaveLength(3)
        expect(route_query()).toEqual({ ship_type_id: '19722', character_id: '634915984', from_system_id: '1' })
    })

    it('asks for no route while there is no ship', async () => {
        expect((await load('try=1')).route).toBeNull()
        expect((await load('', { ...fixtures.ships, owned: [] })).route).toBeNull()
        expect(asked).toHaveLength(1)
    })

    it('leaves another pilot out of their link', async () => {
        const { choice } = await load('ship=19722&pilot=77&from=1&to=4&at=19:20&fatigue=40&plan=rest_all')
        expect(choice.pilot).toBe(0)
        expect(route_query()).toEqual({ ship_type_id: '19722', from_system_id: '1', to_system_id: '4', leaving: '19:20', fatigue: '40', plan: 'rest_all' })
    })

    it('forgets stops that were picked again, and a stop that is gone', async () => {
        expect((await load('ship=19722&stops=2,3&open=1')).choice).toMatchObject({ stops: [2, 3], open: 1 })
        expect((await load('ship=19722&stops=8,9&open=7')).choice).toMatchObject({ stops: [], open: -1 })
    })
})
