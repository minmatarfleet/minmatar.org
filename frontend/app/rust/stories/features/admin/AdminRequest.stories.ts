import { expect, userEvent, waitFor, within } from 'storybook/test'
import AdminRequest from '@components/blocks/admin/AdminRequest.astro'
import { admin_request, admin_request_explained, admin_request_one_off } from '../../../fixtures/features/admin'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Admin/AdminRequest',
    component: AdminRequest,
    parameters: {
        docs: {
            description: {
                component: 'One request an assistant sent for a pilot: every change from and to, with a tick box for the people who decide.',
            },
        },
    },
    argTypes: {
        request: { control: false, description: 'The request, with each value now and asked for.' },
        error: { control: 'text', description: 'Why the last press did not work.' },
    },
    args: { request: admin_request },
}

export const Default = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Approve 3 changes' })).toBeEnabled()
        await expect(canvas.getByText('Was 300 when asked')).toBeInTheDocument()
        await userEvent.click(canvas.getByRole('checkbox', { name: 'Jita → Dodixie' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Approve 2 of 3' })).toBeEnabled())
    },
}

/** With the assistant's reason, once for all of them, and what it rests on. */
export const Explained = {
    args: { request: admin_request_explained },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText(/^Fuel went up 12%/)).toHaveLength(1)
        await expect(canvas.getByText('A step of 25%, more than the usual 20%')).toBeVisible()
        const [figures] = canvas.getAllByText(/^105,000 m³/)
        await expect(figures).not.toBeVisible()
        await userEvent.click(canvas.getAllByText('Figures and evidence')[0])
        await waitFor(() => expect(figures).toBeVisible())
    },
}

/** A reason of its own under each change. */
export const TwoReasons = {
    args: {
        request: {
            ...admin_request_explained,
            changes: admin_request_explained.changes.slice(0, 2).map((change, index) => ({ ...change, why: { ...change.why, reason: ['Fuel went up.', 'Nobody takes these contracts.'][index] } })),
        },
    },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Fuel went up.')).toBeVisible()
        await expect(canvas.getByText('Nobody takes these contracts.')).toBeVisible()
    },
}

/** A one-off action: both values are sentences, under the title. */
export const OneOff = {
    args: { request: admin_request_one_off },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Approve' })).toBeEnabled()
        await expect(canvas.getByText(/New miners get a ship/)).toBeVisible()
    },
}

/** The way it looks to the pilot who asked. */
export const Asker = {
    args: { request: { ...admin_request, can_answer: false, can_withdraw: true } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Waiting for approval')).toBeInTheDocument()
        await expect(canvas.getByRole('button', { name: 'Withdraw' })).toBeInTheDocument()
        await expect(canvas.queryByRole('checkbox')).toBeNull()
    },
}

export const Approved = {
    args: {
        request: {
            ...admin_request,
            state: 'approved',
            can_answer: false,
            decided_at: admin_request.created_at,
            decided_by: { name: 'Arda Vell', character_id: 90000003 },
            changes: admin_request.changes.map((change, index) => ({ ...change, now: change.asked_from, outcome: index === 2 ? 'left_out' : 'saved' })),
        },
    },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/^Approved by Arda Vell/)).toBeInTheDocument()
        await expect(canvas.getByText('Left out')).toBeInTheDocument()
        await expect(canvas.queryByRole('button')).toBeNull()
    },
}

export const Refused = {
    args: {
        error: 'Jita → Hek changed while you were looking.',
        request: { ...admin_request, changes: [admin_request.changes[0], { ...admin_request.changes[1], exists: false }] },
    },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Jita → Hek changed while you were looking.')
        await expect(canvas.getByText('No longer exists')).toBeInTheDocument()
        await expect(canvas.getByRole('checkbox', { name: 'Jita → Hek' })).toBeDisabled()
    },
}
