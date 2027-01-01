// The Invites tab's rules for seats, picks and answers (#4201).
import { describe, expect, test } from 'vitest'
import {
    first_seat, invite_status, parse_seat_pick, seat_hull, seat_picks_members, start_lines, waiting_for, with_seat,
} from '@helpers/fleet_seats'
import type { FleetInvitePilot, ShipTargetProgress } from '@helpers/api.minmatar.org/fleets'

const members = () => new Function(`return { seats: { 7: { name: 'Battleship', needed: 4, hulls: [644] } }, invited: [3], ${seat_picks_members} }`)()
const invite = (fields:Partial<FleetInvitePilot>) => ({ answer: 'pending', dm_delivered: true, seat_id: 7, ...fields }) as FleetInvitePilot
const seat = (id:number, short:number) => ({ id, short }) as ShipTargetProgress

describe('quick picks', () => {
    test('the fill pick is the number whose chances add up to the open seats', () => {
        expect(members().fill_count([0.9, 0.7, 0.5, 0.5, 0.4], 2)).toBe(3)
        expect(members().fill_count(Array(10).fill(0.1), 1)).toBe(10)
    })

    test('ten or fewer to fill it is the only quick pick', () => {
        expect(members().quick_picks(Array(30).fill(0.5), 4)).toEqual([{ count: 8, fills: true }])
    })

    test('more than ten to fill it stands beside 10 and 20', () => {
        expect(members().quick_picks(Array(30).fill(0.5), 12).map((pick:{ count:number }) => pick.count)).toEqual([10, 20, 24])
    })

    test('no fill pick when everyone together is too few, the seat is full or chances are unknown', () => {
        expect(members().quick_picks(Array(12).fill(0.5), 17)).toEqual([{ count: 10, fills: false }])
        expect(members().quick_picks(Array(5).fill(0.5), 0)).toEqual([])
        expect(members().quick_picks(Array(25).fill(null), 4).map((pick:{ fills:boolean }) => pick.fills)).toEqual([false, false])
    })

    test('says how many are likely to come, and nothing when a chance is unknown', () => {
        const tab = members()
        tab.picks = [{ seat: 7, chance: 0.9 }, { seat: 7, chance: 0.8 }, { seat: 8, chance: 0.9 }]
        expect(tab.coming(7)).toBe(2)
        tab.picks = [{ seat: 7, chance: 0.9 }, { seat: 7, chance: null }]
        expect(tab.coming(7)).toBeNull()
    })
})

describe('kept picks', () => {
    test('a pick follows its ship to the saved seat, and goes when nobody wants the ship or the pilot was invited', () => {
        const picks = [{ user: 1, seat: 2, ship: 644 }, { user: 2, seat: 2, ship: 587 }, { user: 3, seat: 2, ship: 644 }]
        expect(members().kept(picks)).toEqual([{ user: 1, seat: 7, ship: 644 }])
    })
})

describe('invites', () => {
    test('an invite Discord did not deliver is not waiting for an answer', () => {
        const invites = [invite({}), invite({ dm_delivered: false }), invite({ answer: 'in' }), invite({ seat_id: 8 })]
        expect(invites.map(invite_status)).toEqual(['pending', 'failed', 'in', 'pending'])
        expect(waiting_for(invites, 7)).toBe(1)
    })

    test('a sent pick names a pilot and a ship', () => {
        expect(parse_seat_pick('12:11987')).toEqual({ user_id: 12, ship_type_id: 11987 })
        for (const value of ['', '12', '12:', 'x:3', '0:3']) expect(parse_seat_pick(value)).toBeNull()
    })
})

describe('seats', () => {
    test('opens with the seat that misses the most, or the one asked for', () => {
        expect(first_seat([seat(1, 2), seat(2, 5), seat(3, 5)])).toBe(2)
        expect(first_seat([seat(1, 2), seat(2, 5)], 1)).toBe(1)
        expect(first_seat([seat(1, 2)], 99)).toBe(1)
        expect(first_seat([])).toBe(0)
    })

    test('a seat shows its first ship, or a ship of its first group', () => {
        const groups = new Map([[587, 25], [644, 27]])
        expect(seat_hull({ ship_type_ids: [24702] }, groups)).toBe(24702)
        expect(seat_hull({ ship_type_ids: [], group_ids: [27] }, groups)).toBe(644)
        expect(seat_hull({ ship_type_ids: [], group_ids: [99] }, groups)).toBeNull()
    })

    test('starts with the ships that got a count', () => {
        const form = new FormData()
        const fields = { rows: '3', name_0: 'Battleship', target_0: '17', ships_0: '644,639', name_1: 'Logistics', target_1: '', ships_1: '11987', name_2: 'Tackle', target_2: '0', ships_2: '587' }
        Object.entries(fields).forEach(([name, value]) => form.set(name, value))
        expect(start_lines(form)).toEqual([{ name: 'Battleship', target: 17, ship_type_ids: [644, 639], group_ids: [] }])
    })

    const seats = [
        { id: 1, name: 'Battleship', target: 17, ship_type_ids: [644, 639], group_ids: [] },
        { id: 2, name: 'Tackle', target: 5, ship_type_ids: [587], group_ids: [] },
    ]

    test('changes one seat in place, and adds, moves ships and deletes', () => {
        const tackle = { name: 'Tackle', target: 6, ship_type_ids: [587, 639], group_ids: [] }
        expect(with_seat(seats, 2, tackle)).toEqual([{ name: 'Battleship', target: 17, ship_type_ids: [644], group_ids: [] }, tackle])
        const every = { name: 'Fast', target: 3, ship_type_ids: [587], group_ids: [] }
        expect(with_seat(seats, 0, every).map(({ name }) => name)).toEqual(['Battleship', 'Fast'])
        expect(with_seat(seats, 1, null).map(({ name }) => name)).toEqual(['Tackle'])
    })
})
