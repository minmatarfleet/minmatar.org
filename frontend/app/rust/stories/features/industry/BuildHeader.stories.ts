import { expect, userEvent, waitFor, within } from 'storybook/test'
import BuildHeader from '@components/blocks/build_planner/BuildHeader.astro'
import type { BuildProfit } from '@dtypes/api.minmatar.org'
import { build_loss, build_profit, build_reaction } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

const args_for = (profit: BuildProfit) => ({
    choice: { type_id: profit.type_id, quantity: profit.quantity, location: '', open: '' },
    name: profit.name,
    profit,
    location: profit.locations[0],
})

export default {
    title: 'Features/Industry/BuildHeader',
    component: BuildHeader,
    parameters: {
        docs: {
            description: {
                component: 'The top of the build planner (`/industry/planner/?type_id=`): the item, how many, and what they earn at the picked location. Its form also carries the location picked in `BuildLocations`; `build_profit_component` swaps both.',
            },
        },
    },
    argTypes: {
        choice: { control: 'object', description: 'What the address asks for.' },
        name: { control: 'text', description: 'The item\'s name.' },
        profit: { control: 'object', description: 'What `get_build_profit()` returned; null while it can\'t be worked out.' },
        location: { control: 'object', description: 'The picked location.' },
        oob: { control: 'boolean', description: 'Swapped out of band, next to the table.' },
    },
    args: args_for(build_profit),
}

export const Profit = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('267M')).toBeVisible()
        await expect(canvas.getByText('3 weeks')).toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'More Amount' }))
        await waitFor(() => expect(canvas.getByLabelText('Amount')).toHaveValue('21'))
    },
}

/** Every location loses money: the plan is no longer the main action. */
export const Loss = {
    args: args_for(build_loss),
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('−18M')).toBeVisible()
    },
}

/** A reaction sells in Jita, so there is no time to sell. */
export const Reaction = {
    args: args_for(build_reaction),
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Sell in')).toBeVisible()
    },
}

/** The profit couldn't be worked out: the error stands where the table goes. */
export const WithoutProfit = {
    args: { ...args_for(build_profit), profit: null, location: undefined },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByText('ISK required')).toBeNull()
    },
}
