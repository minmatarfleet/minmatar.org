import { expect, userEvent, waitFor, within } from 'storybook/test'
import BuybackHistoryTable from '@components/blocks/buyback/BuybackHistoryTable.astro'
import { buyback_finished, buyback_outstanding } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/BuybackHistoryTable',
    component: BuybackHistoryTable,
    parameters: {
        docs: {
            description: {
                component: 'Sales to buyback and purchases from it, in one table on the History tab at `/market/buyback/history/`. The Type column says which it is. A pending purchase carries its actions, which only its pilot and the buyback team ever receive. On a phone a row is two lines, and a tap opens the rest.',
            },
        },
    },
    argTypes: {
        rows: { control: 'object', description: '`BuybackHistoryRow[]`, newest first.' },
        label: { control: 'text', description: 'The table\'s accessible name.' },
        can_manage: { control: 'boolean', description: 'The viewer is on the buyback team: adds Complete order.' },
        linked_order: { control: 'number', description: 'The purchase a link pointed at: tinted, and open on a phone.' },
    },
    args: { rows: buyback_outstanding, label: 'Outstanding' },
}

export const Outstanding = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('table', { name: 'Outstanding' })).toBeInTheDocument()
        await expect(canvas.getAllByRole('columnheader')).toHaveLength(7)
        await expect(canvas.getByText('Not taken')).toBeInTheDocument()
        await expect(canvas.getAllByRole('button', { name: 'Actions for order #57' })).toHaveLength(1)
        await expect(canvas.queryAllByText('Complete order')).toHaveLength(0)
        await expect(canvas.getAllByText('Cancel order').length).toBeGreaterThan(0)
    },
}

export const TeamCanComplete = {
    args: { can_manage: true, linked_order: 57 },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: 'Actions for order #57' }))
        // The menu opens at the end of the page, outside the row.
        await waitFor(() => expect(within(document.body).getAllByText('Complete order').length).toBeGreaterThan(1))
        await expect(canvasElement.querySelectorAll('.buyback-row--linked')).toHaveLength(1)
    },
}

export const Finished = {
    args: { rows: buyback_finished, label: 'Finished' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('button', { name: /^Actions for/ })).toBeNull()
        await expect(canvas.getAllByText('Market order').length).toBeGreaterThan(0)
        await expect(canvas.getAllByText('Unknown pilot').length).toBeGreaterThan(0)
    },
}
