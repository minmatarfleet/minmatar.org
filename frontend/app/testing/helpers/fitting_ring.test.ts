import { existsSync, readdirSync } from 'node:fs'
import { describe, expect, test } from 'vitest'
import cutouts from '@/data/ship_cutouts.json'
import type { ShipFitting } from '@dtypes/layout_components'
import { drone_point, ring_bar, ring_drones, ring_layout, ring_slots, ship_cutout, type RingRack, type RingSlot } from '@helpers/fitting_ring'

type Counts = Partial<Record<RingRack, number>>
const slots = (counts:Counts):RingSlot[] => Object.entries(counts).flatMap(([rack, count]) =>
    Array.from({ length: count }, () => ({ rack: rack as RingRack, module: null })))
const module = (id:number, offline = false) => ({ id, name: `Module ${id}`, meta_name: 'Tech I', module_type: '', slot_name: '', ...(offline && { offline }) }) as const

const SHIPS:[string, Counts][] = [
    ['a Vexor', { high: 4, mid: 4, low: 5, rigs: 3 }],
    ['a Vindicator', { high: 8, mid: 5, low: 7, rigs: 3 }],
    ['a shield battleship', { high: 8, mid: 8, low: 4, rigs: 3 }],
    ['a Loki with its subsystems', { high: 7, mid: 5, low: 5, rigs: 3, subsystems: 4 }],
    ['an Azariel, the most of any ship', { high: 8, mid: 7, low: 7, rigs: 3 }],
    ['a structure with its services', { high: 8, mid: 8, low: 8, rigs: 3, services: 7 }],
    ['a shuttle', {}],
    ['a hull with one rack', { high: 3 }],
]

describe('the ring', () => {
    test.each(SHIPS)('draws every slot of %s and none overlap', (_, counts) => {
        const all = slots(counts)
        const { slots: placed, size } = ring_layout(all)
        expect(placed).toHaveLength(all.length)
        for (const [index, a] of placed.entries()) {
            // Squares overlap when both distances are under a side.
            for (const b of placed.slice(index + 1)) expect(Math.max(Math.abs(a.x - b.x), Math.abs(a.y - b.y))).toBeGreaterThan(size)
            for (const side of [a.x, a.y]) {
                expect(side - size / 2).toBeGreaterThanOrEqual(0)
                expect(side + size / 2).toBeLessThanOrEqual(1)
            }
        }
    })

    test('25 slots are still 27 pixels wide on a phone', () => {
        expect(ring_layout(slots({ high: 8, mid: 7, low: 7, rigs: 3 })).size * 358).toBeGreaterThanOrEqual(27)
    })

    test('has high at the top, mid on the right, low at the bottom and rigs on the left', () => {
        const { slots: placed } = ring_layout(slots({ high: 3, mid: 3, low: 3, rigs: 3 }))
        const middle = (rack:RingRack) => placed.filter((slot) => slot.rack === rack)[1]
        expect(middle('high').y).toBeLessThan(0.1)
        expect(middle('mid').x).toBeGreaterThan(0.9)
        expect(middle('low').y).toBeGreaterThan(0.9)
        expect(middle('rigs').x).toBeLessThan(0.1)
    })

    test('keeps empty slots, the ones the fit names and the ones it leaves out', () => {
        const fit = { ship_name: 'Vexor', name: 'x', capabilities: { high_slots: 4, med_slots: 1 }, high_slots: [module(1), null, module(2, true)] } as unknown as ShipFitting
        const high = ring_slots(fit).filter(({ rack }) => rack === 'high')
        expect(high.map((slot) => slot.module?.id ?? null)).toEqual([1, null, 2, null])
        expect(high[2].module?.offline).toBe(true)
        expect(ring_slots(fit).filter(({ rack }) => rack === 'mid')).toEqual([{ rack: 'mid', module: null }])
        expect(ring_slots(null)).toEqual([])
    })

    test('shows four kinds of drone, or three and how many more', () => {
        expect(ring_drones([1, 2, 3, 4])).toEqual({ shown: [1, 2, 3, 4], more: 0 })
        expect(ring_drones([1, 2, 3, 4, 5, 6, 7])).toEqual({ shown: [1, 2, 3], more: 4 })
        const [first, second] = [drone_point(0), drone_point(1)]
        expect(Math.hypot(first.x - second.x, first.y - second.y)).toBeGreaterThan(0.062)
    })
})

describe('the bars', () => {
    test('are full and over only when the fit takes more than the ship has', () => {
        expect(ring_bar(754, 875)).toMatchObject({ over: false, used: '754', total: '875' })
        expect(ring_bar(369.5, 353)).toEqual({ fill: 100, over: true, used: '369.5', total: '353' })
        // A rounding crumb is not over.
        expect(ring_bar(350.01, 350).over).toBe(false)
        expect(ring_bar(0, 0)).toMatchObject({ fill: 0, over: false })
    })

    test('count a capital’s power grid in thousands', () => {
        expect(ring_bar(2_850_000, 3_000_000)).toMatchObject({ used: '2,850k', total: '3,000k', fill: 95 })
        expect(ring_bar(17_460, 18_000).used).toBe('17,460')
    })
})

describe('the ship cut-outs', () => {
    test('the list names exactly the pictures there are', () => {
        const files = readdirSync('public/images/ships/cutouts').map((file) => Number(file.replace('.webp', '')))
        expect([...cutouts].sort((a, b) => a - b)).toEqual(files.sort((a, b) => a - b))
        expect(existsSync(`public${ship_cutout(587)}`)).toBe(true)
        expect(ship_cutout(1)).toBeNull()
    })
})
