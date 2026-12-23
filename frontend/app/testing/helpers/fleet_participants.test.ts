import { describe, expect, it } from 'vitest'
import type { FleetParticipants } from '@helpers/api.minmatar.org/fleets'
import {
    hulls_flown,
    participants_span,
    ship_lane,
    span_position,
    time_ticks,
    who_flew,
} from '@helpers/fleet_participants'

type Person = FleetParticipants['roster'][number]
type Character = Person['characters'][number]

const at = (minutes: number) => new Date(Date.UTC(2026, 9, 22, 20, 0) + minutes * 60_000).toISOString()

const character = (id: number, name: string, ships: [number, string, number, number][], extra: Partial<Character> = {}): Character => ({
    character_id: id,
    character_name: name,
    joined: at(ships[0][2]),
    left: at(ships[ships.length - 1][3]),
    kills: 0,
    losses: 0,
    lost_at: [],
    ship_type_id: ships[0][0],
    ship_name: ships[0][1],
    ships: ships.map(([ship_type_id, ship_name, start, end]) => ({ ship_type_id, ship_name, start: at(start), end: at(end) })),
    ...extra,
})

const person = (characters: Character[], kills: number): Person => ({
    character_id: characters[0].character_id,
    character_name: characters[0].character_name,
    registered: true,
    joined: characters[0].joined,
    kills,
    losses: 0,
    characters,
})

const spartan = character(1, 'Mini', [
    [73794, 'Thrasher Fleet Issue', 0, 7],
    [670, 'Capsule', 7, 9],
    [73794, 'Thrasher Fleet Issue', 9, 90],
    [24700, 'Myrmidon', 90, 120],
], { ship_type_id: 73794, ship_name: 'Thrasher Fleet Issue', lost_at: [at(7)] })
const late = character(2, 'Late', [[29340, 'Osprey Navy Issue', 96, 120]], { ship_type_id: 29340, ship_name: 'Osprey Navy Issue' })

const participants = {
    in_fleet: [
        { at: at(0), count: 1 },
        { at: at(96), count: 2 },
        { at: at(121), count: 0 },
    ],
    peak: 2,
    peak_at: at(96),
    roster: [person([spartan], 3), person([late], 0)],
} as unknown as FleetParticipants

describe('fleet participants span and chart', () => {
    const span = participants_span(participants)!

    it('covers first join to last seen', () => {
        expect(span.start).toBe(new Date(at(0)).getTime())
        expect(span.end).toBe(new Date(at(121)).getTime())
        expect(span_position(span, at(0))).toBe(0)
        expect(span_position(span, at(121))).toBe(100)
        expect(span_position(span, at(500))).toBe(100)
    })

    it('has no span without anyone in fleet', () => {
        expect(participants_span({ in_fleet: [], roster: [] })).toBeNull()
    })

    it('ticks every half hour in EVE time', () => {
        expect(time_ticks(span).map(tick => tick.label)).toEqual(['20:00', '20:30', '21:00', '21:30', '22:00'])
    })
})

describe('fleet participants lanes', () => {
    const span = participants_span(participants)!

    it('lays out ships along the span, icons only where there is room', () => {
        const lane = ship_lane(spartan, span)

        expect(lane.segments.map(s => s.pod)).toEqual([false, true, false, false])
        expect(lane.segments.map(s => s.icon)).toEqual([true, false, true, true])
        expect(lane.segments[0].title).toBe('Thrasher Fleet Issue 20:00–20:07')
        expect(lane.losses).toEqual([{ left: span_position(span, at(7)), title: '20:07' }])
    })
})

describe('fleet participants hulls and pilots', () => {
    const hull = (ship_type_id: number, ship_name: string, count: number, ids: number[]) => ({
        ship_type_id, ship_name, count,
        pilots: ids.map(id => ({ character_id: id, character_name: `Pilot ${id}`, kills: 0, losses: 0 })),
    })

    it('counts a pilot once per hull across reships, with the ones not named', () => {
        const phases = [
            { start: at(0), end: at(60), characters: 4, peak: 4, hulls: [hull(73794, 'Thrasher Fleet Issue', 4, [1, 3])] },
            { start: at(60), end: at(121), characters: 4, peak: 4, hulls: [hull(24700, 'Myrmidon', 1, [1]), hull(73794, 'Thrasher Fleet Issue', 3, [3])] },
        ]
        expect(hulls_flown({ phases, roster: [] }).map(row => [row.ship_name, row.count])).toEqual([
            ['Thrasher Fleet Issue', 4], ['Myrmidon', 1],
        ])
    })

    it('puts a loss on the hull the pilot was in, not the pod or the reship', () => {
        const phases = [{ start: at(0), end: at(121), characters: 2, peak: 2, hulls: [hull(73794, 'Thrasher Fleet Issue', 1, [1]), hull(24700, 'Myrmidon', 1, [1])] }]
        const twice = { ...spartan, lost_at: [at(7), at(120)] }
        expect(hulls_flown({ phases, roster: [person([twice], 3)] }).map(row => [row.ship_name, row.lost])).toEqual([
            ['Myrmidon', 1], ['Thrasher Fleet Issue', 1],
        ])
    })

    it('lists every character, alts too, most kills first', () => {
        const flown = who_flew([person([late, { ...spartan, kills: 3 }], 3), person([{ ...late, character_id: 4, kills: null }], 0)])
        expect(flown.map(row => row.character_id)).toEqual([1, 2, 4])
    })
})
