import { expect, userEvent, waitFor, within } from 'storybook/test'
import BuildLocations from '@components/blocks/build_planner/BuildLocations.astro'
import { build_loss, build_profit } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/BuildLocations',
    component: BuildLocations,
    parameters: {
        docs: {
            description: {
                component: 'Where to build an item, best profit first (`/industry/planner/?type_id=`). Picking a location sends `BuildHeader`\'s form; the chevron opens its structures and what it costs next to the best location.',
            },
        },
    },
    argTypes: {
        profit: { control: 'object', description: 'What `get_build_profit()` returned.' },
        location: { control: 'object', description: 'The picked location.' },
        open: { control: 'text', description: 'Key of the location whose costs are open.' },
    },
    args: { profit: build_profit, location: build_profit.locations[0] },
}

export const Locations = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('radio', { name: /Amamake/ })).toBeChecked()
        await userEvent.click(canvas.getByRole('button', { name: 'Costs in Resbroko' }))
        await waitFor(() => expect(canvas.getByRole('columnheader', { name: 'vs Amamake' })).toBeVisible())
        await expect(canvas.getByText('−44M')).toBeVisible()
    },
}

/** Opened by the partial, after picking the location whose costs were open. */
export const CostsOpen = {
    args: { location: build_profit.locations[1], open: 'resbroko' },
    play: async ({ canvasElement }: Ctx) => {
        await waitFor(() => expect(within(canvasElement).getByText('Resbroko Freeport')).toBeVisible())
    },
}

export const Loss = {
    args: { profit: build_loss, location: build_loss.locations[0] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No price, so counted as free: Gel-Matrix Biopaste.')).toBeVisible()
    },
}
