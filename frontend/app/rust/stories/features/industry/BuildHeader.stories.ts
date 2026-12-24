import { expect, userEvent, waitFor, within } from 'storybook/test'
import BuildHeader from '@components/blocks/build_planner/BuildHeader.astro'
import type { BuildProfit } from '@dtypes/api.minmatar.org'
import { one_item } from '@helpers/build_profit'
import { DEFAULT_BUILD_SETTINGS } from '@helpers/build_settings'
import { build_list, build_list_choice, build_choice, build_loss, build_profit, build_reaction } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

const args_for = (profit: BuildProfit) => ({
    choice: { ...build_choice, items: profit.items.map(({ type_id, quantity }) => one_item(type_id, quantity)) },
    name: profit.items[0].name,
    profit,
    settings: DEFAULT_BUILD_SETTINGS,
})

export default {
    title: 'Features/Industry/BuildHeader',
    component: BuildHeader,
    parameters: {
        docs: {
            description: {
                component: 'The top of the build planner (`/industry/planner/?type_id=` or `?items=`): the item or the list, how many, what they earn at the picked location, where to sell and who hauls it. Its form also carries what is picked in the tabs under it; `build_profit_component` swaps both.',
            },
        },
    },
    argTypes: {
        choice: { control: 'object', description: 'What the address asks for.' },
        name: { control: 'text', description: 'The item\'s name.' },
        profit: { control: 'object', description: 'What `get_build_profit()` returned; null while it can\'t be worked out.' },
        settings: { control: 'object', description: 'The pilot\'s settings, for the plan it links to.' },
        oob: { control: 'boolean', description: 'Swapped out of band, next to the table.' },
    },
    args: args_for(build_profit),
}

export const Profit = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('267M')[0]).toBeVisible()
        await expect(canvas.getByText('3 weeks')).toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'More Amount' }))
        await waitFor(() => expect(canvas.getByLabelText('Amount')).toHaveValue('21'))
    },
}

/** Sold to the buy orders in Jita, and hauled by the pilot. */
export const ToBuyOrders = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('radio', { name: /Amamake/ })).toBeChecked()
        await userEvent.click(canvas.getByRole('radio', { name: /Jita buy/ }))
        await expect(canvas.getByRole('radio', { name: /Jita buy/ })).toBeChecked()
        await userEvent.click(canvas.getByRole('radio', { name: 'Me' }))
        await expect(canvas.getByRole('radio', { name: 'Me' })).toBeChecked()
    },
}

/** Every location loses money: the plan is no longer the main action. */
export const Loss = {
    args: args_for(build_loss),
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getAllByText('−18M')[0]).toBeVisible()
    },
}

/** A reaction sells in Jita, so there is no time to sell. */
export const Reaction = {
    args: args_for(build_reaction),
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByText('Sells in')).toBeNull()
        await expect(canvas.getByRole('radio', { name: /Jita sell/ })).toBeChecked()
        await expect(canvas.getByRole('radio', { name: /Not sold there/ })).toBeDisabled()
    },
}

/** The profit couldn't be worked out: the error stands where the table goes. */
export const WithoutProfit = {
    args: { ...args_for(build_profit), profit: null },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByText('ISK required')).toBeNull()
    },
}

/** Several items: each with its amount and its profit. One would take months to sell, so cutting comes first. */
export const TooManyToSell = {
    args: { ...args_for(build_list), choice: build_list_choice },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Sells in 8 months')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Cut to a month’s worth' })).toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'More Hurricane amount' }))
        await waitFor(() => expect(canvas.getByLabelText('Hurricane amount')).toHaveValue('11'))
    },
}
