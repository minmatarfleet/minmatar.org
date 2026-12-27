import { expect, within } from 'storybook/test'
import StructureTimerTools from '@components/blocks/structures/StructureTimerTools.astro'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Intel and combat/StructureTimerTools',
    component: StructureTimerTools,
    parameters: {
        docs: {
            description: {
                component: 'The two tools of the active timers list: show or hide duplicates, and copy every timer. The page and the list\'s partial render the same ones, always, so the partial can swap the refreshed ones in by id.',
            },
        },
    },
}

export const Duplicates = {
    args: { tool: 'duplicates', duplicated_count: 2 },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: /Show duplicated/i })).toHaveAttribute('hx-get', expect.stringContaining('duplicated=true'))
    },
}

export const DuplicatesShown = {
    args: { tool: 'duplicates', duplicated: true },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: /Hide duplicated/i })).toHaveAttribute('hx-get', expect.stringContaining('duplicated=false'))
    },
}

export const NoDuplicates = {
    args: { tool: 'duplicates' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByRole('button')).toBeNull()
        await expect(canvasElement.querySelector('#timers-duplicates')).not.toBeNull()
    },
}

export const Copy = {
    args: { tool: 'copy', timers_clipboard: '2027-01-02T18:00:00Z: Fortizar [Sebiestor Tribe] [Amamake - Home]' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: /Copy all timers/ })).toBeInTheDocument()
    },
}
