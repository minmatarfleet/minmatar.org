/**
 * The fitting ring: which modules are on it, and where. Slots sit where the
 * game has them: high at the top, mid on the right, low at the bottom, rigs
 * and subsystems on the left. Positions are fractions of the ring's width, so
 * one layout serves every size it is drawn at.
 *
 * The icons are squares on a circle, so the space between two neighbours is
 * the larger of their horizontal and vertical distance: spacing by angle
 * overlaps at 45 degrees.
 */
import type { FittingCheck } from '@dtypes/api.minmatar.org'
import type { Module, ShipFitting } from '@dtypes/layout_components'
import cutouts from '@/data/ship_cutouts.json'

export type RingRack = 'high' | 'mid' | 'low' | 'rigs' | 'subsystems' | 'services'

export interface RingSlot {
    rack:   RingRack
    /** Null for an empty slot. */
    module: Pick<Module, 'id' | 'name' | 'offline'> | null
}

export interface PlacedSlot extends RingSlot {
    /** The middle of the icon, from the ring's left and top edge. */
    x:  number
    y:  number
}

export interface RingLayout {
    slots:  PlacedSlot[]
    /** The icon's side. */
    size:   number
}

/** The middle of the band the slots sit on. */
export const RING_RADIUS = 0.432
const LARGEST = 0.107
const SMALLEST = 0.04
/** From one icon to the next, and across the gap between two racks, in icons. */
const STEP = 1.08
const RACK_GAP = 1.3

/** `count`: the slots the hull has, so one the fit leaves out is drawn empty. The game data still says five subsystems, from before 2017. */
const RACKS: { rack:RingRack, key:keyof ShipFitting, count?:keyof ShipFitting['capabilities'] }[] = [
    { rack: 'mid', key: 'med_slots', count: 'med_slots' },
    { rack: 'low', key: 'low_slots', count: 'low_slots' },
    { rack: 'subsystems', key: 'subsystem_slots' },
    { rack: 'services', key: 'service_slots', count: 'service_slots' },
    { rack: 'rigs', key: 'rig_slots', count: 'rig_slots' },
    { rack: 'high', key: 'high_slots', count: 'high_slots' },
]

/** Every slot of a parsed fit, clockwise from the right, with the ones it leaves empty. */
export function ring_slots(fit:ShipFitting | null):RingSlot[] {
    if (!fit) return []
    return RACKS.flatMap(({ rack, key, count }) => {
        const modules = (fit[key] ?? []) as (Module | null)[]
        const length = Math.max(modules.length, (count && fit.capabilities?.[count]) ?? 0)
        return Array.from({ length }, (_, index) => {
            const module = modules[index] ?? null
            return { rack, module: module && { id: module.id, name: module.name, ...(module.offline && { offline: true }) } }
        })
    })
}

/** Degrees, clockwise from the right, as the page's y axis points down. */
const point = (angle:number, radius = RING_RADIUS) => ({
    x: 0.5 + radius * Math.cos(angle * Math.PI / 180),
    y: 0.5 + radius * Math.sin(angle * Math.PI / 180),
})

const distance = (a:number, b:number) => {
    const [from, to] = [point(a), point(b)]
    return Math.max(Math.abs(from.x - to.x), Math.abs(from.y - to.y))
}

/** The smallest angle up to 90 whose `far` is at least `wanted`. */
function reach(wanted:number, far:(angle:number) => number):number {
    let [low, high] = [0, 90]
    for (let i = 0; i < 18; i++) {
        const middle = (low + high) / 2
        if (far(middle) < wanted) low = middle
        else high = middle
    }
    return high
}

/** `count` slots around `centre`, from its middle outwards, in clockwise order. */
function spread(count:number, centre:number, step:number):number[] {
    const half = count % 2 === 0 ? reach(step, (angle) => distance(centre - angle, centre + angle)) : 0
    const side = (direction:1 | -1) => {
        const angles = [centre + direction * half]
        while (angles.length < Math.ceil(count / 2)) {
            const last = angles[angles.length - 1]
            angles.push(last + direction * reach(step, (angle) => distance(last, last + direction * angle)))
        }
        return angles
    }
    const after = side(1)
    const before = side(-1).reverse()
    return count % 2 === 0 ? [...before, ...after] : [...before.slice(0, -1), ...after]
}

/** Racks on their own sides, pushed apart where they meet, or null when they don't fit at this size. */
function arrange(counts:{ count:number, centre:number }[], step:number):number[][] | null {
    const centres = counts.map(({ centre }) => centre)
    for (let round = 0; round < 80; round++) {
        const angles = counts.map(({ count }, index) => spread(count, centres[index], step))
        let settled = true
        const push = centres.map(() => 0)
        for (let index = 0; index < angles.length && angles.length > 1; index++) {
            const next = (index + 1) % angles.length
            const last = angles[index][angles[index].length - 1]
            const first = angles[next][0] + (next <= index ? 360 : 0)
            if (first > last && (first - last > 90 || distance(last, first) >= step * RACK_GAP)) continue
            settled = false
            const short = step * RACK_GAP - (first > last ? distance(last, first) : -distance(last, first))
            const by = Math.max(0.2, short / RING_RADIUS * 180 / Math.PI / 2)
            push[index] -= by
            push[next] += by
        }
        if (settled) {
            const all = angles.flat()
            return all[all.length - 1] - all[0] < 360 ? angles : null
        }
        push.forEach((by, index) => { centres[index] += by })
    }
    return null
}

const SIDES: { racks:RingRack[], centre:number }[] = [
    { racks: ['mid'], centre: 0 },
    { racks: ['low'], centre: 90 },
    { racks: ['subsystems', 'services', 'rigs'], centre: 180 },
    { racks: ['high'], centre: 270 },
]

// There are only so many shapes of ship, and the search takes tens of milliseconds.
const solved = new Map<string, { size:number, angles:number[][] }>()

/** The icon shrinks until every rack fits. */
function solve(counts:{ count:number, centre:number }[]) {
    const key = counts.map(({ count, centre }) => `${centre}:${count}`).join()
    const known = solved.get(key)
    if (known) return known
    for (let size = LARGEST; size >= SMALLEST; size -= 0.001) {
        const angles = arrange(counts, size * STEP)
        if (!angles) continue
        solved.set(key, { size, angles })
        return { size, angles }
    }
    return null
}

/** Where each slot goes. */
export function ring_layout(slots:RingSlot[]):RingLayout {
    const sides = SIDES
        .map(({ racks, centre }) => ({ centre, slots: slots.filter(({ rack }) => racks.includes(rack)) }))
        .filter((side) => side.slots.length > 0)
    const counts = sides.map(({ centre, slots: { length } }) => ({ centre, count: length }))
    const solution = solve(counts)
    if (!solution) return { size: SMALLEST, slots: [] }
    const { size, angles } = solution
    return { size, slots: sides.flatMap((side, index) => side.slots.map((slot, at) => ({ ...slot, ...point(angles[index][at]) }))) }
}

export const DRONE_SIZE = 0.062
const DRONES_SHOWN = 4

/** The drone kinds to draw: four, or three and how many more there are. */
export function ring_drones<T>(drones:T[]):{ shown:T[], more:number } {
    const shown = drones.length > DRONES_SHOWN ? drones.slice(0, DRONES_SHOWN - 1) : drones
    return { shown, more: drones.length - shown.length }
}

/** Inside the ring, down its left side. */
export const drone_point = (index:number) => point(184 - index * 12.5, 0.326)

export interface RingBar {
    /** How much of the bar is in use, 0 to 100. */
    fill:   number
    over:   boolean
    /** "754" and "875", or "2,850k" and "3,000k" on a capital. */
    used:   string
    total:  string
}

const THOUSANDS_FROM = 100_000

export function ring_bar(used:number, output:number):RingBar {
    const thousands = Math.max(used, output) >= THOUSANDS_FROM
    const text = (value:number) => thousands
        ? `${Math.round(value / 1000).toLocaleString('en')}k`
        : value.toLocaleString('en', { maximumFractionDigits: 1 })
    const over = Math.round((used - output) * 10) > 0
    return { fill: over ? 100 : output > 0 ? Math.min(100, used / output * 100) : 0, over, used: text(used), total: text(output) }
}

/** An SVG arc inside the ring, `from` and `to` in degrees, in a box of 1000. */
export function ring_arc(from:number, to:number, radius = 0.343):string {
    const [start, end] = [point(from, radius), point(to, radius)].map(({ x, y }) => `${(x * 1000).toFixed(1)} ${(y * 1000).toFixed(1)}`)
    return `M ${start} A ${radius * 1000} ${radius * 1000} 0 0 ${to > from ? 1 : 0} ${end}`
}

export const ring_point = point

/** What a module takes on this pilot's ship. */
export const module_load = (check:FittingCheck | null, type_id:number) => check?.checked ? check.modules?.find((module) => module.type_id === type_id) : undefined

const CUTOUTS = new Set<number>(cutouts)

/** The hull without its background, made once (`scripts/cutout_ships.py`), or null for one that has none yet. */
export const ship_cutout = (ship_id:number):string | null => CUTOUTS.has(ship_id) ? `/images/ships/cutouts/${ship_id}.webp` : null
