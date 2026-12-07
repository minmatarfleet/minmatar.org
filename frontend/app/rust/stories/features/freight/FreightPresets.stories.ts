import { expect, within } from 'storybook/test'
import FreightPresets from '@components/blocks/freight/FreightPresets.astro'
import { freight_presets } from '../../../fixtures/features/freight'

type Ctx = { canvasElement: HTMLElement }

const AMAMAKE = 30002537
const JITA = 30000142
const JITA_44 = 60003760

export default {
    title: 'Features/Freight/FreightPresets',
    component: FreightPresets,
    parameters: {
        docs: {
            description: {
                component: [
                    'The alliance\'s usual stations under the checkout\'s From or To, as chips: the standard routes\' ends (`GET /api/freight/presets`), busiest first, only stops the calculator can price from anywhere. Picking one loads `/partials/freight_route_component?side=…`, which re-renders that end\'s row with the station picked and re-quotes.',
                    'Stations in the other end\'s system are left out, because a haul inside one system can\'t be quoted. The quote partial re-renders both rows out of band after every change. The picked station is the pressed chip.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        side: { control: 'inline-radio', options: ['from', 'to'], description: 'Which end the chips fill.' },
        presets: { control: 'object', description: '`FreightPreset[]`, busiest first.' },
        other_system_id: { control: 'number', description: 'The other end\'s system: its stations are left out.' },
        selected: { control: 'number', description: 'This end\'s picked station.' },
    },
    args: { side: 'from', presets: freight_presets, other_system_id: AMAMAKE, selected: JITA_44 },
}

export const Pickup = {
    play: async ({ canvasElement }: Ctx) => {
        const group = within(canvasElement).getByRole('group', { name: 'Usual pickup stations' })
        const chips = within(group).getAllByRole('button')
        // Amamake is the To system: not offered.
        await expect(chips.map((chip) => chip.textContent?.trim())).toEqual(['Jita 4-4', 'Huola Freeport', 'Auner Guru Forge'])
        await expect(chips[0]).toHaveAttribute('aria-pressed', 'true')
        await expect(chips[1]).toHaveAttribute('aria-pressed', 'false')
        await expect(chips[1].getAttribute('hx-get')).toContain('side=from')
        await expect(chips[1].getAttribute('hx-get')).toContain('from_location=1043447911311')
        await expect(chips[1]).toHaveAttribute('hx-target', '#freight-from-end')
        await expect(chips[1]).toHaveAttribute('title', 'Huola - Bombeldo\'s Freeport Factory')
    },
}

export const DropOff = {
    args: { side: 'to', other_system_id: JITA, selected: null },
    play: async ({ canvasElement }: Ctx) => {
        const group = within(canvasElement).getByRole('group', { name: 'Usual drop-off stations' })
        const chips = within(group).getAllByRole('button')
        await expect(chips).toHaveLength(3)
        await expect(chips[0]).toHaveTextContent('Amamake Keepstar')
        await expect(chips[0]).toHaveAttribute('hx-target', '#freight-to-end')
        await expect(chips.every((chip) => chip.getAttribute('aria-pressed') === 'false')).toBe(true)
    },
}

export const NoPresets = {
    args: { presets: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByRole('group')).toBeNull()
        await expect(canvasElement.querySelector('#freight-presets-from')).toBeInTheDocument()
    },
}
