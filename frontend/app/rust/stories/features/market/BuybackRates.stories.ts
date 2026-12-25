import { expect, userEvent, waitFor, within } from 'storybook/test'
import BuybackRates from '@components/blocks/market_settings/BuybackRates.astro'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Market/BuybackRates',
    component: BuybackRates,
    parameters: {
        docs: {
            description: {
                component: 'Buyback\'s three numbers on its settings screen, changed in place. A changed field gets a gold border, and a bar gives the old and new number, what it means in ISK, Discard and Save. On a phone the bar is at the foot of the screen.',
            },
        },
    },
    argTypes: {
        settings: { control: 'object', description: 'The three rates, as shares of one.' },
        url: { control: 'text', description: 'The partial the form posts to.' },
        saved: { control: 'boolean', description: 'Says "Saved" to a screen reader after a save.' },
        error: { control: 'text', description: 'Why a save was refused.' },
    },
    args: {
        settings: { demand_jita_buy: 0.8, surplus_jita_buy: 0.7, ore_refine: 0.8 },
        url: '/partials/buyback_settings_component/?part=rates',
    },
}

export const OneNumberChanged = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const demand = canvas.getByRole('spinbutton', { name: 'In demand' })
        await userEvent.clear(demand)
        await userEvent.type(demand, '75')
        await waitFor(() => expect(canvas.getByText('In demand: 80% → 75%')).toBeVisible())
        await expect(canvas.getByText('100M at Jita buy pays 75M, was 80M')).toBeVisible()
    },
}

export const Discarded = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const refine = canvas.getByRole('spinbutton', { name: 'Ore refining' })
        await userEvent.clear(refine)
        await userEvent.type(refine, '85')
        await waitFor(() => expect(canvas.getByText('Ore refining: 80% → 85%')).toBeVisible())
        await userEvent.click(canvas.getByRole('button', { name: 'Discard' }))
        await waitFor(() => expect(refine).toHaveValue(80))
        await waitFor(() => expect(canvas.queryByText(/Ore refining: /)).toBeNull())
    },
}

export const Refused = {
    args: { error: 'Rates are percentages from 0 to 100.' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('Rates are percentages')
    },
}
