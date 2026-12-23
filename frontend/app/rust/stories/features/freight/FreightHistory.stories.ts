import { expect, within } from 'storybook/test'
import FreightHistory from '@components/blocks/freight/FreightHistory.astro'
import { freight_history, without_freight_details } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Freight/FreightHistory',
    component: FreightHistory,
    parameters: {
        docs: {
            description: {
                component: 'One page of `/market/freight/contracts/history/`: 50 finished contracts, newest delivery first, and a pager over all of them. The page\'s search box looks through every contract on the server; when none match, this says so and clears the search.',
            },
        },
    },
    argTypes: {
        contracts: { control: 'object', description: '`FreightContract[]`, this page only.' },
        total: { control: 'number', description: 'Every contract that matches.' },
        page: { control: 'number' },
        q: { control: 'text', description: 'What was searched for.' },
    },
    args: { contracts: freight_history, total: 1712, page: 2, q: '' },
}

export const LaterPage = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('51–62 of 1,712')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Previous' })).toHaveAttribute('hx-get', '/partials/freight_history_component?page=1')
        await expect(canvas.getByRole('button', { name: 'Next' })).toHaveAttribute('hx-get', '/partials/freight_history_component?page=3')
        await expect(canvas.getByRole('button', { name: 'Page 35' })).toHaveAttribute('hx-target', '#freight-history')
    },
}

export const SearchResults = {
    args: { contracts: without_freight_details(freight_history), total: 90, page: 1, q: 'auga & co' },
    play: async ({ canvasElement }: Ctx) => {
        // Paging keeps the search.
        await expect(within(canvasElement).getByRole('button', { name: 'Next' })).toHaveAttribute('hx-get', '/partials/freight_history_component?q=auga+%26+co&page=2')
    },
}

export const OnePage = {
    args: { total: freight_history.length, page: 1 },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.querySelectorAll('.freight-contract')).toHaveLength(12)
        await expect(within(canvasElement).queryByRole('button', { name: 'Next' })).toBeNull()
    },
}

export const NoMatch = {
    args: { contracts: [], total: 0, page: 1, q: '<b>nobody</b>' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/No contracts match “<b>nobody<\/b>”\./)).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Clear search' })).toBeVisible()
    },
}

export const NoHistory = {
    args: { contracts: [], total: 0, page: 1 },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No finished freight contracts')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Clear search' })).toBeNull()
    },
}
