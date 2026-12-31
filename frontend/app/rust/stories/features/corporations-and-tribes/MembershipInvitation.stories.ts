import { expect, within } from 'storybook/test'
import MembershipInvitation from '@components/blocks/MembershipInvitation.astro'
import {
    tribe_invitation_declined,
    tribe_invitation_delivered,
    tribe_invitation_undelivered,
} from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/MembershipInvitation',
    component: MembershipInvitation,
    parameters: { docs: { description: { component: "An invite opened from the Invited filter of a tribe group's membership page: whether the Discord DM arrived, when it expires, the note, and Withdraw. When the DM did not arrive it says why and copies the link to send." } } },
    argTypes: { invitation: { control: 'object' }, tribe_id: { control: 'number' }, group_id: { control: 'number' } },
    args: { invitation: tribe_invitation_delivered, tribe_id: 1, group_id: 3 },
}

export const Delivered = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Delivered')).toBeVisible()
        await expect(canvas.queryByText('Copy invite link')).toBeNull()
    },
}

export const NotDelivered = {
    name: 'Not delivered',
    args: { invitation: tribe_invitation_undelivered },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Copy invite link' })).toBeVisible()
    },
}

export const Declined = {
    args: { invitation: tribe_invitation_declined },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('button', { name: 'Withdraw' })).toBeNull()
    },
}
