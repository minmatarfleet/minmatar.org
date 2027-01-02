import { expect, userEvent, within } from 'storybook/test'
import FittingExtras from '@components/blocks/FittingExtras.astro'
import type { PlayArgs } from './_helpers'
import { rifter_contents } from '../../../fixtures/features/ships'

const refits = [{ id: 5, name: '[FL33T] Large complexes', description: 'More tank', eft_format: '[Rifter, Large complexes]', base_fitting_id: 1, created_at: '', updated_at: '' }]

export default {
    title: 'Features/Ships/FittingExtras',
    component: FittingExtras,
    parameters: { docs: { description: { component: 'Closed rows at the foot of a fit’s Overview: its pods and refits, each with its own Copy, because Copy fit doesn’t include them. A fit without them has none.' } } },
    argTypes: {
        pods: { control: 'object', description: 'The pods (`FittingGroup[]`), from `fitting_contents()`.' },
        refits: { control: 'object', description: 'The fit’s refits.' },
    },
    args: { pods: rifter_contents.pods, refits },
}

export const Closed = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect([...canvasElement.querySelectorAll('summary')].map((row) => row.textContent?.replace(/\s+/g, ' ').trim())).toEqual(['Minimum pod1', 'Refits1'])
        await expect(view.getByText('Large complexes')).not.toBeVisible()
        await userEvent.click(view.getByText('Refits'))
        await expect(view.getByText('Large complexes')).toBeVisible()
        await expect(view.getByRole('button', { name: 'Copy Large complexes' })).toBeVisible()
    },
}

export const Neither = {
    name: 'No pods or refits',
    args: { pods: [], refits: [] },
    parameters: { rust: { allow_empty: true } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(canvasElement.querySelector('.fitting-extras')).toBeNull()
    },
}
