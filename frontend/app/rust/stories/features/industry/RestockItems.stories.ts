import { expect, within } from 'storybook/test'
import RestockItems from '@components/blocks/RestockItems.astro'
import { restock_every_item, restock_low } from '../../../fixtures/features/market'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/RestockItems',
    component: RestockItems,
    parameters: {
        docs: {
            description: {
                component: 'What to bring to a market that is running low, on the Sell orders tab of Market ops (`/market/ops/`). A row opens to what it sold, what is listed and the fits that use it. MarketOpsPage owns the search, the type filter, the open row and "Copy Jita list".',
            },
        },
    },
    argTypes: {
        restock: { control: 'object', description: 'The answer of `/api/market/restock/items`.' },
        every_item: { control: 'boolean', description: 'The items that need no restock are in the list too.' },
    },
    args: { restock: restock_low },
    // The page owns this state; the rows read it.
    decorators: [
        (Story: () => string) =>
            `<div x-data="{ matching: 3, folded: 0, open_item: 0, expanded: false, copied: 0, filter_rows() {} }">${Story()}</div>`,
    ],
}

export const RunningLow = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Amamake is running low on 3 items. Bring what sells in a slow week.')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Navy Cap Booster 3200' })).toHaveAttribute('aria-expanded', 'false')
        await expect(canvas.getByText('282M ISK')).not.toBeVisible()
    },
}

export const Opened = {
    decorators: [(Story: () => string) => `<div x-data="{ open_item: 41490 }">${Story()}</div>`],
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Navy Cap Booster 3200' })).toHaveAttribute('aria-expanded', 'true')
        await expect(canvas.getByText('282M ISK')).toBeVisible()
        await expect(canvas.getByText('Archon')).toBeVisible()
    },
}

export const EveryItem = {
    args: { restock: restock_every_item, every_item: true },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Everything our fits use.')).toBeVisible()
    },
}
