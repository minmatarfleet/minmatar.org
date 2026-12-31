import { expect, userEvent, waitFor, within } from 'storybook/test'
import MembershipQueue from '@components/blocks/MembershipQueue.astro'
import { invite_rows } from '@helpers/membership_page'
import {
    membership_queue_members,
    membership_queue_requests,
    tribe_invitations,
} from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/MembershipQueue',
    component: MembershipQueue,
    parameters: {
        docs: {
            description: {
                component: [
                    "The left column of a tribe group's membership page (chiefs only): filter chips over the pilots, one row each with a Qualified / Unqualified (requests) or Active / Inactive / Unqualified (members) chip. A row loads that pilot's review beside it; J and K move through the rows the filter shows.",
                    'Scenarios show the request queue, oldest first, and the members queue with a former member under Inactive. Invited lists the invites: undelivered first, then who expires soonest, then the ones no longer waiting.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        view: { control: 'select', options: ['requests', 'members'] },
        rows: { control: 'object', description: 'MembershipQueueRow[] from the queue API.' },
        selected_id: { control: 'number' },
        filter: { control: 'text', description: 'The open chip, from the page URL; the first chip when unset.' },
    },
    args: {
        view: 'requests',
        rows: membership_queue_requests,
        selected_id: 9102,
        tribe_id: 1,
        group_id: 3,
        page_url: '/alliance/tribes/1/3/members/',
        review_url: '/partials/tribe_group_membership_review_component/',
        target: 'membership-review-requests',
    },
}

export const Requests = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Vaska Tennen')).toBeVisible()
        await expect(canvasElement.querySelectorAll('[data-queue-row]').length).toBe(3)
        await expect(canvasElement.querySelector('[aria-current="true"]')?.textContent).toContain('SLTAR · 19 days')
        await userEvent.click(canvas.getByRole('radio', { name: /Unqualified/ }))
        // The filter is Alpine: wait for it to hide the qualified rows.
        await waitFor(() => expect(canvas.getByText('Ordan Sebiestor')).not.toBeVisible())
    },
}

export const Members = {
    args: { view: 'members', rows: membership_queue_members, selected_id: 9201, target: 'membership-review-members' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Hela Brutori')).toBeVisible()
        // Former members wait under Inactive.
        await expect(canvas.getByText('Vaska Tennen')).not.toBeVisible()
        await userEvent.click(canvas.getByRole('radio', { name: /Inactive/ }))
        await waitFor(() => expect(canvas.getByText('Vaska Tennen')).toBeVisible())
    },
}

export const OpenOnAFilter = {
    // A link with ?filter=inactive opens the queue on that chip, rendered by the server.
    args: { view: 'members', rows: membership_queue_members, selected_id: null, filter: 'inactive', target: 'membership-review-members' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('radio', { name: /Inactive/ })).toBeChecked()
        await expect(canvas.getByText('Vaska Tennen')).toBeVisible()
        await expect(canvas.getByText('Hela Brutori')).not.toBeVisible()
    },
}

export const Invited = {
    args: { view: 'members', rows: [...membership_queue_members, ...invite_rows(tribe_invitations)], selected_id: -2, filter: 'invited', target: 'membership-review-members' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('radio', { name: /Invited/ })).toBeChecked()
        await expect(canvas.getByText('DM not delivered')).toBeVisible()
        await expect(canvas.getByText('No longer waiting')).toBeVisible()
        await expect(canvas.getByText('Hela Brutori')).not.toBeVisible()
    },
}
