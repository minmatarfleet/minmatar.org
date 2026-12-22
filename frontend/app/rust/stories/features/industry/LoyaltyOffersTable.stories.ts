import { expect, within } from 'storybook/test'
import LoyaltyOffersTable from '@components/blocks/LoyaltyOffersTable.astro'
import { loyalty_offers } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/LoyaltyOffersTable',
    component: LoyaltyOffersTable,
    parameters: {
        docs: {
            description: {
                component: [
                    'The Advanced view of the LP store page (`/industry/loyalty/offers/`): every offer with its ISK per LP, the LP Jita takes in a week, and its depth. Thin is under 500K LP a week, Deep over 5M.',
                    'A row opens to the costs and profit of the whole trades the pilot\'s LP pays for. On phones, depth and LP per week go under the name.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        offers: { control: 'object', description: 'The offers to show, sorted.' },
        ordering: { control: 'text', description: 'The active sort, for the arrow: `-conversion_buy`, `weekly_lp`.' },
        side: { control: 'radio', options: ['buy', 'sell', 'avg_7d'], description: 'The Jita price the figures use.' },
        costs: { control: 'object', description: 'Which costs are taken off.' },
        lp: { control: 'number', description: 'The pilot\'s LP, for the opened rows.' },
    },
    args: {
        offers: loyalty_offers,
        ordering: '-conversion_buy',
        side: 'buy',
        costs: { include_freight: true, include_sales_tax: true },
        lp: 100_000,
    },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Navy Cap Booster 400' })).toHaveAttribute('aria-expanded', 'false')
        await expect(canvas.getByRole('button', { name: /^ISK per LP/ }).closest('[role="columnheader"]')).toHaveAttribute('aria-sort', 'descending')
        await expect(canvas.getAllByText('Deep')).toHaveLength(3)
        await expect(canvas.getByText('Thin')).toBeVisible()
    },
}

export const SortedByWeek = {
    args: { ordering: 'weekly_lp', offers: [...loyalty_offers].reverse() },
    play: async ({ canvasElement }: Ctx) => {
        const button = within(canvasElement).getByRole('button', { name: /^LP per week/ })
        await expect(button.closest('[role="columnheader"]')).toHaveAttribute('aria-sort', 'ascending')
    },
}
