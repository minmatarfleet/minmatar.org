import { describe, expect, it, vi } from 'vitest'

const ITEM_IDS: Record<string, number> = {
    'Einherji I': 40556,
    'Nanite Repair Paste': 28668,
    'Hammerhead II': 2185,
}

vi.mock('@helpers/sde/items', () => ({
    get_item_id: async (name: string) => ITEM_IDS[name] ?? 0,
    get_item_category: async (id: number) => (id === 2185 ? 'Drone' : 'Fighter'),
}))
vi.mock('@helpers/sde/modules', () => ({ get_module_props: async () => null }))
vi.mock('@helpers/sde/ships', () => ({
    get_ship_fitting_capabilities: async () => ({ subsystem_slots: 0 }),
}))

import { parse_eft_for_render } from '@helpers/fit_parser'

// Five blank lines step past the empty low, mid, high and rig sections to the drone bay.
const EFT = [
    '[Thanatos, Test carrier]',
    '',
    '',
    '',
    '',
    '',
    'Hammerhead II x5',
    'Hammerhead II x3',
    'Einherji I x6',
    'Einherji I x6',
    'Einherji I x6',
    'Einherji I x6',
    'Nanite Repair Paste x100',
].join('\n')

describe('parse_eft_for_render drones and cargo', () => {
    it('lists a type once with the total of its repeated lines', async () => {
        const fitting = await parse_eft_for_render(EFT)

        expect(fitting?.drones).toEqual([{ id: 2185, name: 'Hammerhead II', amount: 8 }])
        expect(fitting?.cargohold).toEqual([
            { id: 40556, name: 'Einherji I', amount: 24 },
            { id: 28668, name: 'Nanite Repair Paste', amount: 100 },
        ])
    })
})
