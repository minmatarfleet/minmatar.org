/**
 * The fitting ring: which modules are on it, and where. Slots sit where the
 * game has them: high at the top, mid on the right, low at the bottom, rigs
 * and subsystems on the left. Positions are fractions of the ring's width, so
 * one layout serves every size it is drawn at.
 *
 * Each slot is a piece cut from the ring, and its icon tilts with it, so the
 * icons follow the circle. Every rack is centred on its own side and reads the
 * way pilots read: left to right, and top to bottom.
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
    /** The middle of the piece, in degrees clockwise from the right. */
    angle:  number
    /** How far the icon turns to follow the ring, in degrees. */
    tilt:   number
}

export interface RingLayout {
    slots:  PlacedSlot[]
    /** The icon's side. */
    size:   number
    /** Degrees one piece takes. */
    step:   number
}

/** The ring's inner and outer edge, as fractions of its width. */
const INNER = 0.37
const OUTER = 0.49
const MIDDLE = (INNER + OUTER) / 2
/** The most degrees one piece takes, so a ship with few slots doesn't get huge ones. */
const LARGEST_STEP = 14.5
/** At least this many degrees between two racks. */
const RACK_GAP = 4
/** Between two pieces. */
const PIECE_GAP = 0.0055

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

const radians = (degrees:number) => degrees * Math.PI / 180

/** Degrees, clockwise from the right, as the page's y axis points down. */
const point = (angle:number, radius = MIDDLE) => ({
    x: 0.5 + radius * Math.cos(radians(angle)),
    y: 0.5 + radius * Math.sin(radians(angle)),
})

/** Clockwise. `reversed`: clockwise runs right to left or upwards here, so the slots are placed from the other end. */
const SIDES: { racks:RingRack[], centre:number, reversed?:boolean }[] = [
    { racks: ['mid'], centre: 0 },
    { racks: ['low'], centre: 90, reversed: true },
    { racks: ['subsystems', 'services', 'rigs'], centre: 180, reversed: true },
    { racks: ['high'], centre: 270 },
]

/** Where each slot goes, clockwise from the right. */
export function ring_layout(slots:RingSlot[]):RingLayout {
    const sides = SIDES.map(({ racks, centre, reversed }) => {
        const on_side = slots.filter(({ rack }) => racks.includes(rack))
        return { centre, slots: reversed ? on_side.reverse() : on_side }
    })
    // Two sides next to each other share the quarter between their middles.
    const step = Math.min(LARGEST_STEP, ...sides.map(({ slots: { length } }, index) => {
        const pieces = (length + sides[(index + 1) % sides.length].slots.length) / 2
        return pieces > 0 ? (90 - RACK_GAP) / pieces : LARGEST_STEP
    }))
    // The largest square between the two straight edges of a piece, no taller than the piece.
    const slope = Math.tan(radians(step / 2))
    const size = Math.min(2 * MIDDLE * slope / (1 + slope), OUTER - INNER) - PIECE_GAP
    return {
        size,
        step,
        slots: sides.flatMap(({ centre, slots: on_side }) => on_side.map((slot, index) => {
            const tilt = (index - (on_side.length - 1) / 2) * step
            return { ...slot, ...point(centre + tilt), angle: centre + tilt, tilt }
        })),
    }
}

/** The outline of one piece, in a box of 1000. The gap to the next one is as wide at the inner edge as at the outer one. */
export function ring_piece(angle:number, step:number):string {
    const corner = (side:1 | -1, radius:number) => {
        const { x, y } = point(angle + side * (step / 2 - PIECE_GAP / 2 / radius * 180 / Math.PI), radius)
        return `${(x * 1000).toFixed(1)} ${(y * 1000).toFixed(1)}`
    }
    return `M${corner(-1, OUTER)}A${OUTER * 1000} ${OUTER * 1000} 0 0 1 ${corner(1, OUTER)}L${corner(1, INNER)}A${INNER * 1000} ${INNER * 1000} 0 0 0 ${corner(-1, INNER)}Z`
}

const DRONES_SHOWN = 4

/** The drone kinds to draw: four, or three and how many more there are. */
export function ring_drones<T>(drones:T[]):{ shown:T[], more:number } {
    const shown = drones.length > DRONES_SHOWN ? drones.slice(0, DRONES_SHOWN - 1) : drones
    return { shown, more: drones.length - shown.length }
}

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

/** What a module takes on this pilot's ship. */
export const module_load = (check:FittingCheck | null, type_id:number) => check?.checked ? check.modules?.find((module) => module.type_id === type_id) : undefined

const CUTOUTS = new Set<number>(cutouts)

/** The hull without its background, made once (`scripts/cutout_ships.py`), or null for one that has none yet. */
export const ship_cutout = (ship_id:number):string | null => CUTOUTS.has(ship_id) ? `/images/ships/cutouts/${ship_id}.webp` : null
