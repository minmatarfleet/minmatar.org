import { expect, within } from 'storybook/test'
import FittingPilots from '@components/blocks/FittingPilots.astro'
import type { PlayArgs } from './_helpers'
import { hull_pilots } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingPilots',
    component: FittingPilots,
    parameters: { docs: { description: { component: 'The alliance’s top five in a fit’s hull over the last 90 days, by face and name. Alliance pilots only. From `GET /api/fittings/{id}/pilots`.' } } },
    argTypes: {
        pilots: { control: 'object', description: 'The pilots (`HullPilot[]`), most kills first.' },
    },
    args: { pilots: hull_pilots },
}

export const Pilots = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getAllByRole('listitem')).toHaveLength(2)
        await expect(view.getByText('Senna Vakir')).toBeVisible()
        // No kills or losses.
        await expect(view.getByRole('list').textContent).not.toMatch(/\d/)
    },
}

export const Nobody = {
    args: { pilots: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Nobody in the last 90 days.')).toBeVisible()
    },
}
