import { expect, within } from 'storybook/test'
import TribeGroupInvited from '@components/blocks/TribeGroupInvited.astro'
import {
    tribe_invitation_delivered,
    tribe_invitations,
} from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/TribeGroupInvited',
    component: TribeGroupInvited,
    parameters: { docs: { description: { component: 'The pilots a tribe group waits for, above Group members on its Members tab. Only people who manage the group see it. With nobody waiting it is hidden, and sending invites fills it in place.' } } },
    argTypes: { invitations: { control: 'object' }, tribe_id: { control: 'number' }, group_id: { control: 'number' } },
    args: { invitations: tribe_invitations, tribe_id: 1, group_id: 3 },
}

export const Waiting = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Lafey Tennen')).toBeVisible()
        await expect(canvas.getByText('DM not delivered')).toBeVisible()
        // Declined invites are on the membership page only.
        await expect(canvas.queryByText('Keva Brutori')).toBeNull()
    },
}

export const OnePilot = {
    name: 'One pilot',
    args: { invitations: [tribe_invitation_delivered] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'Manage invites' })).toBeVisible()
    },
}

export const Nobody = {
    args: { invitations: [] },
    parameters: { rust: { allow_empty: true } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('link')).toBeNull()
    },
}
