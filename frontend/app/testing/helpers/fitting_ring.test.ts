import { existsSync, readdirSync } from 'node:fs'
import { describe, expect, test } from 'vitest'
import cutouts from '@/data/ship_cutouts.json'
import type { ShipFitting } from '@dtypes/layout_components'
import { ring_bar, ring_drones, ring_layout, ring_slots, ship_cutout, type RingRack, type RingSlot } from '@helpers/fitting_ring'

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
    test.each(SHIPS)('draws every slot of %s, each inside its own piece', (_, counts) => {
        const all = slots(counts)
        const { slots: placed, size, step } = ring_layout(all)
        expect(placed).toHaveLength(all.length)
        for (const { x, y, angle, tilt } of placed) {
            for (const [side, end] of [[-1, -1], [-1, 1], [1, -1], [1, 1]]) {
                const turn = tilt * Math.PI / 180
                const corner = {
                    x: x + (side * Math.cos(turn) - end * Math.sin(turn)) * size / 2 - 0.5,
                    y: y + (side * Math.sin(turn) + end * Math.cos(turn)) * size / 2 - 0.5,
                }
                const away = Math.atan2(corner.y, corner.x) * 180 / Math.PI - angle
                expect(Math.abs((away + 540) % 360 - 180)).toBeLessThan(step / 2)
                expect(Math.hypot(corner.x, corner.y)).toBeLessThan(0.5)
            }
        }
        // Pieces side by side: no two closer than one step, all the way round.
        const angles = placed.map(({ angle }) => angle).sort((a, b) => a - b)
        for (const [index, angle] of angles.entries()) {
            const next = angles[index + 1] ?? angles[0] + 360
            expect(next - angle).toBeGreaterThanOrEqual(Math.min(step, 360) - 0.001)
        }
    })

    test('25 slots are still 26 pixels wide on a phone', () => {
        expect(ring_layout(slots({ high: 8, mid: 7, low: 7, rigs: 3 })).size * 358).toBeGreaterThanOrEqual(26)
    })

    test('centres each rack on its side, in reading order', () => {
        const named = (rack:RingRack) => [1, 2, 3, 4].map((id) => ({ rack, module: { id, name: `${id}` } }))
        const { slots: placed } = ring_layout([...named('mid'), ...named('low'), ...named('rigs'), ...named('high')])
        const at = (rack:RingRack) => placed.filter((slot) => slot.rack === rack).sort((a, b) => a.module!.id - b.module!.id)
        for (const [rack, along, across] of [['high', 'x', 'y'], ['low', 'x', 'y'], ['mid', 'y', 'x'], ['rigs', 'y', 'x']] as const) {
            const rows = at(rack)
            expect(rows.map((slot) => slot[along])).toEqual(rows.map((slot) => slot[along]).sort((a, b) => a - b))
            expect(rows[0][along] + rows[3][along]).toBeCloseTo(1)
            expect(rows[0][across]).toBeCloseTo(rows[3][across])
        }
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
