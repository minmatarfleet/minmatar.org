import { expect, within } from 'storybook/test'
import FittingTagInputs from '@components/blocks/FittingTagInputs.astro'
import type { PlayArgs } from './_helpers'

export default {
    title: 'Features/Ships/FittingTagInputs',
    component: FittingTagInputs,
    parameters: {
        docs: {
            description: {
                component: 'The checkboxes for a fit\'s tags on the propose and edit forms, in three groups: where the fit is listed, how it is flown, and the rest. They all submit as `tags`. The scenarios show a new fit and one that already has tags.',
            },
        },
    },
    argTypes: {
        selected: { control: 'object', description: 'The tags the fit has (`FittingTagSlug[]`). None are ticked when left out.' },
    },
}

export const NewFit = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('group')).toHaveLength(3)
        await expect(canvas.queryAllByRole('checkbox', { checked: true })).toHaveLength(0)
    },
}

export const TaggedFit = {
    args: { selected: ['solo', 'pve', 'kite'] },
    play: async ({ canvasElement }: PlayArgs) => {
        const area = within(canvasElement).getByRole('group', { name: 'Where it is listed' })
        await expect(within(area).getByRole('checkbox', { name: 'PVE' })).toBeChecked()
        await expect(within(area).getByRole('checkbox', { name: 'Industry' })).not.toBeChecked()
    },
}
