import { expect, within } from 'storybook/test'
import FittingOver from '@components/blocks/FittingOver.astro'
import type { PlayArgs } from './_helpers'
import { fit_check_over } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingOver',
    component: FittingOver,
    parameters: { docs: { description: { component: 'The red line under a fit’s ring when it is over for the pilot. “See swaps” opens the Skill plan tab at the swaps (`see_swaps()` of FittingDetails). Nothing when it fits.' } } },
    argTypes: { check: { control: 'object', description: 'The answer (`FittingCheck`).' } },
    args: { check: fit_check_over },
}

export const Over = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('16.5 CPU over for Bear')).toBeVisible()
        await expect(view.getByRole('button', { name: 'See swaps' })).toBeVisible()
    },
}

export const BothOver = {
    name: 'Over on both, signed out, no swaps',
    args: { check: { ...fit_check_over, character_id: null, characters: [], power_used: 1250, swaps: [] } },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('16.5 CPU and 150 PG over with every skill at V')).toBeVisible()
        await expect(view.queryByRole('button')).toBeNull()
    },
}
