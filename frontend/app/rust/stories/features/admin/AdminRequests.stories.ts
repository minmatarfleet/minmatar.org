import { expect, within } from 'storybook/test'
import AdminRequests from '@components/blocks/admin/AdminRequests.astro'
import { admin_requests } from '../../../fixtures/features/admin'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Admin/AdminRequests',
    component: AdminRequests,
    parameters: {
        docs: {
            description: {
                component: 'What waits for a person to approve. Each row leads to the request; doctrine and fitting requests lead to their own review page.',
            },
        },
    },
    argTypes: {
        requests: { control: false, description: 'What waits, as the API lists it.' },
    },
    args: { requests: admin_requests },
}

export const Default = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: /Freight, 3 changes/ })).toHaveAttribute('href', '/admin/approve/1/')
        await expect(canvas.getByText('Ship Reimbursement amounts, Guardian')).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: /Doctrines and fittings, 2 changes/ })).toHaveAttribute('href', '/ships/doctrines/review/')
    },
}

export const Empty = {
    args: { requests: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Nothing to approve')).toBeInTheDocument()
    },
}
