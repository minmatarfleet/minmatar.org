import { expect, userEvent, within } from 'storybook/test'
import FittingExtras from '@components/blocks/FittingExtras.astro'
import type { PlayArgs } from './_helpers'
import { rifter_contents } from '../../../fixtures/features/ships'

const refits = [{ id: 5, name: '[FL33T] Large complexes', description: 'More tank', eft_format: '[Rifter, Large complexes]', base_fitting_id: 1, created_at: '', updated_at: '' }]

export default {
    title: 'Features/Ships/FittingExtras',
    component: FittingExtras,
    parameters: { docs: { description: { component: 'Closed rows with a count under a fit’s ring: cargo, pods and refits.' } } },
    argTypes: {
        groups: { control: 'object', description: 'Cargo and pods (`FittingGroup[]`), from `fitting_contents()`.' },
        refits: { control: 'object', description: 'The fit’s refits.' },
    },
    args: { groups: rifter_contents.groups, refits },
}

export const Closed = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect([...canvasElement.querySelectorAll('summary')].map((row) => row.textContent?.replace(/\s+/g, ' ').trim())).toEqual(['Cargo hold2', 'Minimum pod1', 'Refits1'])
        await expect(view.getByText('Hail S')).not.toBeVisible()
        await userEvent.click(view.getByText('Refits'))
        await expect(view.getByText('Large complexes')).toBeVisible()
    },
}

export const OneRow = {
    name: 'A fit with only cargo',
    args: { groups: rifter_contents.groups.slice(0, 1), refits: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(canvasElement.querySelectorAll('summary')).toHaveLength(1)
        await expect(canvasElement.querySelector('summary')).toHaveTextContent('Cargo hold')
    },
}
