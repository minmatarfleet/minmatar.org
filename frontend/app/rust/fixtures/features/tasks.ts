// Restock tasks as pilots see them at a deployment (`/tasks/`).
import type { TaskRestock } from '@dtypes/api.minmatar.org'

const paste = 'Nanite Repair Paste'
const supply = (name: string, left: number, wanted: number) => ({ name, add: wanted - left, empty_slot: false, left, wanted })

export const restock_five_ships: TaskRestock = {
    place: 'Assah',
    read_at: '2026-12-23T19:57:00Z',
    items: [{ name: paste, units: 375 }, { name: 'Einherji I', units: 18 }],
    ships: [
        { hull: 'Eos', pilot: 'Brutor Bob', count: 1, needs: [supply(paste, 25, 250)] },
        { hull: 'Archon', pilot: 'Brutor Bob', count: 1, needs: [supply('Einherji I', 6, 24)] },
        { hull: 'Oneiros', pilot: 'Sebiestor Sue', count: 3, needs: [supply(paste, 0, 50)] },
    ],
}

/** One ship with an empty slot, and low on ammunition too. */
export const restock_empty_slot: TaskRestock = {
    place: 'Assah',
    read_at: '2026-12-23T19:57:00Z',
    items: [{ name: '50MN Cold-Gas Enduring Microwarpdrive', units: 1 }, { name: 'Republic Fleet EMP M', units: 1500 }],
    ships: [{
        hull: 'Hurricane Fleet Issue',
        pilot: 'Sebiestor Sue',
        count: 1,
        needs: [
            { name: '50MN Cold-Gas Enduring Microwarpdrive', add: 1, empty_slot: true, left: 0, wanted: 0 },
            supply('Republic Fleet EMP M', 500, 2000),
        ],
    }],
}
