import { expect, within } from 'storybook/test'
import FittingSlots from '@components/blocks/FittingSlots.astro'
import type { PlayArgs } from './_helpers'
import { rifter_fit_groups } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingSlots',
    component: FittingSlots,
    parameters: { docs: { description: { component: 'A fit’s modules by slot, then closed rows with a count for cargo, pods and refits. Groups with no modules are skipped.' } } },
    argTypes: {
        fitting_groups: { control: 'object', description: 'The groups (`FittingGroup[]`).' },
        refits: { control: 'object', description: 'The fit’s refits.' },
    },
    args: { fitting_groups: rifter_fit_groups },
}

export const RifterFit = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        for (const name of ['High', 'Mid', 'Low']) await expect(view.getByRole('heading', { name })).toBeVisible()
        await expect(view.getAllByText('×2')[0]).toBeVisible()
        await expect((canvasElement.querySelector('details') as HTMLDetailsElement).open).toBe(false)
    },
}

export const Refits = {
    args: { refits: [{ id: 5, name: '[FL33T] Low capacitor', description: 'Relay for the damage control.', eft_format: '[Rifter, Low capacitor]' }] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Low capacitor')).toBeInTheDocument()
        await expect(canvasElement.querySelector('#fitting-refit-5')?.textContent).toContain('[Rifter, Low capacitor]')
    },
}

export const EmptyGroupsSkipped = {
    args: { fitting_groups: [{ name: 'Rig Slots', modules: [] }] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).queryByRole('heading')).toBeNull()
    },
}
