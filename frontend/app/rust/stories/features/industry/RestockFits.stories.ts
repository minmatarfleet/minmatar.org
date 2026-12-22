import { expect, waitFor, within } from 'storybook/test'
import RestockFits from '@components/blocks/RestockFits.astro'
import { restock_fits, restock_fits_unsold } from '../../../fixtures/features/market'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/RestockFits',
    component: RestockFits,
    parameters: {
        docs: {
            description: {
                component: 'The fits pilots can\'t buy on contract, on the Contracts tab of Market ops (`/market/ops/contracts/`), most sold first. Each links to its fitting. MarketOpsPage owns the search and folds the fits that didn\'t sell this month.',
            },
        },
    },
    argTypes: {
        restock: { control: 'object', description: 'The answer of `/api/market/restock/contracts`.' },
    },
    args: { restock: restock_fits, restock_fits_unsold },
    // The page owns this state; the list reads it.
    decorators: [
        (Story: () => string) =>
            `<div x-data="{ matching: 3, folded: 0, expanded: false, filter_rows() {} }">${Story()}</div>`,
    ],
}

export const NoneOnContract = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText("Pilots can't buy these in Amamake. Fit one and put it on contract.")).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'AC Wolf' })).toBeVisible()
    },
}

/** Nothing sold this month: every fit shows, so the list doesn't open empty. */
export const NoneSold = {
    args: { restock: restock_fits_unsold },
    play: async ({ canvasElement }: PlayArgs) => {
        await waitFor(() => expect(within(canvasElement).getByRole('link', { name: 'Bhaalgorn' })).toBeVisible())
        await expect(canvasElement.querySelector('#restock-list')).toHaveAttribute('data-visible', '1')
    },
}
