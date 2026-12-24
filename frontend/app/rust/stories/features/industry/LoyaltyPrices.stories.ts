import { expect, userEvent, waitFor, within } from 'storybook/test'
import LoyaltyPrices from '@components/blocks/loyalty/LoyaltyPrices.astro'
import { loyalty_trade_currency } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/LoyaltyPrices',
    component: LoyaltyPrices,
    parameters: {
        docs: {
            description: {
                component: 'The prices dialog behind the gear on the LP pages: what we pay per LP, what we sell it at, and what bigger orders pay. A volume discount counts for the whole order.',
            },
        },
    },
    argTypes: {
        prices: { control: 'object', description: 'The prices as saved, or as posted when saving failed.' },
        corporations: { control: 'object', description: 'Corporations buyers can send ISK to.' },
        url: { control: 'text', description: 'Where the form posts.' },
        error: { control: 'text', description: 'Why saving failed.' },
    },
    args: {
        prices: { ...loyalty_trade_currency, purchase_contract_to: 'Boreal Foundry' },
        corporations: ['Boreal Foundry', 'Quiet Harbour Holdings'],
        url: '#',
    },
}

export const Prices = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await waitFor(() => expect(canvas.getAllByRole('textbox', { name: 'LP or more' })).toHaveLength(2))
        await userEvent.click(canvas.getByRole('button', { name: 'Add a discount' }))
        await waitFor(() => expect(canvas.getAllByRole('textbox', { name: 'LP or more' })).toHaveLength(3))
        await userEvent.click(canvas.getAllByRole('button', { name: 'Remove this discount' })[2])
        await waitFor(() => expect(canvas.getAllByRole('textbox', { name: 'LP or more' })).toHaveLength(2))
    },
}

export const Refused = {
    args: { error: "We'd sell for less than we pay." },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('alert')).toBeVisible()
    },
}
